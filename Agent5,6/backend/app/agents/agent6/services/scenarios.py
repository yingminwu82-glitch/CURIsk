"""Agent 6 — Exposure & Scenario Analysis (Module 3).

Deterministic scenario rules ``AGENT6_EXPOSURE_SCENARIO_RULES_V1``. Clearly separates:
- actual outstanding exposure  -> recorded Agent 6 facility data (OBSERVED/RECORDED),
- potentially affected exposure -> DERIVED from the Agent 5 dimension scores and recorded facilities,
- estimated loss               -> only when a user-supplied ``loss_rate`` is given (explicit ASSUMPTION);
                                  never inferred by Agent 6.
"""
from __future__ import annotations

import uuid

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.agents.agent6.models import A6ExposureScenario, A6ScenarioRun
from app.agents.agent6.services import core

SCENARIO_TYPES = ["BASE", "DOWNSIDE", "SEVERE", "CUSTOM", "HYPOTHETICAL"]
DEFAULT_THRESHOLD = 40.0


def _norm_type(t: str | None) -> str:
    return str(t or "OTHER").strip().upper().replace(" ", "_")


def mapped_dimensions(facility_type: str | None) -> list[str]:
    return core.FACILITY_DIMENSION_MAP.get(_norm_type(facility_type), core.DEFAULT_MAPPED_DIMENSIONS)


def _effective_dims(dims: dict, shock: float | None) -> dict:
    out = {}
    for k, v in (dims or {}).items():
        if isinstance(v, (int, float)):
            out[k] = min(100.0, max(0.0, float(v) + float(shock))) if shock is not None else float(v)
        else:
            out[k] = v
    return out


def _map_facility(f, dims_effective: dict, threshold: float, fraction: float) -> dict:
    mapped = mapped_dimensions(f.facility_type)
    scores = {d: float(dims_effective[d]) for d in mapped if isinstance(dims_effective.get(d), (int, float))}
    max_score = max(scores.values()) if scores else None
    outstanding = float(f.outstanding_amount) if f.outstanding_amount is not None else None
    if max_score is None:
        affected = None
        reason = "No mapped Agent 5 dimension score is available for this facility."
    elif outstanding is None:
        affected = None
        reason = "Outstanding amount is not recorded for this facility."
    else:
        affected = max_score >= threshold
        reason = f"max mapped dimension score {round(max_score, 2)} {'≥' if max_score >= threshold else '<'} threshold {threshold}"
    affected_exposure = None
    if affected is not None:
        affected_exposure = round(outstanding * fraction, 2) if affected else 0.0
    return {
        "facility_id": f.facility_id, "facility_type": f.facility_type, "currency": f.currency,
        "status": f.status, "outstanding_amount": outstanding,
        "limit_amount": f.limit_amount, "collateral_value": f.collateral_value, "guarantee_value": f.guarantee_value,
        "mapped_dimensions": mapped, "dimension_scores": scores, "max_dimension_score": round(max_score, 2) if max_score is not None else None,
        "affected": affected, "affected_exposure": affected_exposure,
        "basis": reason, "tier": "DERIVED",
    }


def _aggregate(rows: list[dict], active_currencies: list[str]) -> tuple[float | None, float | None, bool, list[str]]:
    multi = len(active_currencies) > 1
    gaps: list[str] = []
    outstanding_vals = [r["outstanding_amount"] for r in rows if r["outstanding_amount"] is not None]
    actual = None
    if multi:
        gaps.append(f"Active facilities are recorded in multiple currencies ({', '.join(active_currencies)}); amounts are reported per currency and not summed (no FX rates are recorded).")
    elif outstanding_vals and len(outstanding_vals) == len(rows):
        actual = round(sum(outstanding_vals), 2)
    elif outstanding_vals:
        gaps.append("Some active facilities have no recorded outstanding amount — actual outstanding exposure is partial.")
        actual = round(sum(outstanding_vals), 2)
    affected_vals = [r["affected_exposure"] for r in rows if r["affected_exposure"] is not None]
    partial = any(r["affected_exposure"] is None for r in rows)
    potentially = None
    if affected_vals:
        potentially = round(sum(affected_vals), 2)
        if partial:
            gaps.append("Potentially affected exposure is partial: some active facilities have no mapped dimension score or no recorded outstanding amount.")
    elif rows:
        gaps.append("Potentially affected exposure cannot be derived: no active facility has both a mapped Agent 5 dimension score and a recorded outstanding amount.")
    if multi:
        potentially = None
    return actual, potentially, partial, gaps


def _by_currency(rows: list[dict]) -> dict:
    out: dict[str, dict] = {}
    for r in rows:
        cur = (r.get("currency") or "USD").upper()
        slot = out.setdefault(cur, {"currency": cur, "facilities": 0, "actual_outstanding_exposure": 0.0, "has_outstanding": False,
                                    "potentially_affected_exposure": 0.0, "has_affected": False})
        slot["facilities"] += 1
        if r["outstanding_amount"] is not None:
            slot["actual_outstanding_exposure"] += r["outstanding_amount"]; slot["has_outstanding"] = True
        if r["affected_exposure"] is not None:
            slot["potentially_affected_exposure"] += r["affected_exposure"]; slot["has_affected"] = True
    for slot in out.values():
        slot["actual_outstanding_exposure"] = round(slot["actual_outstanding_exposure"], 2) if slot["has_outstanding"] else None
        slot["potentially_affected_exposure"] = round(slot["potentially_affected_exposure"], 2) if slot["has_affected"] else None
        slot.pop("has_outstanding"); slot.pop("has_affected")
    return out


def _compute(db: Session, entity_id: str, p: dict) -> dict:
    threshold = float(p.get("dimension_threshold", DEFAULT_THRESHOLD))
    if not (0 <= threshold <= 100):
        raise ValueError("dimension_threshold must be between 0 and 100")
    fraction = float(p.get("affected_fraction", 1.0))
    if not (0 <= fraction <= 1):
        raise ValueError("affected_fraction must be between 0 and 1")
    loss_rate = p.get("loss_rate")
    if loss_rate is not None and loss_rate != "":
        loss_rate = float(loss_rate)
        if not (0 <= loss_rate <= 1):
            raise ValueError("loss_rate must be between 0 and 1")
    else:
        loss_rate = None
    shock = p.get("score_shock")
    if shock is not None and shock != "":
        shock = float(shock)
        if not (-100 <= shock <= 100):
            raise ValueError("score_shock must be between -100 and 100")
    else:
        shock = None
    scenario_type = str(p.get("scenario_type") or "CUSTOM").upper()
    if scenario_type not in SCENARIO_TYPES:
        raise ValueError(f"scenario_type must be one of {SCENARIO_TYPES}")

    snapshot = core.latest_snapshot(db, entity_id)
    gaps: list[str] = []
    dims: dict = {}
    snapshot_id = None
    if snapshot is None:
        gaps.append("No Agent 5 assessment snapshot exists for this entity — exposure mapping against dimension scores cannot be derived; only recorded exposure is shown.")
    else:
        snapshot_id = snapshot.snapshot_id
        dims = snapshot.dimension_scores_snapshot or {}
    dims_eff = _effective_dims(dims, shock)
    if shock is not None:
        gaps.append(f"Score shock {shock:+} applied to Agent 5 dimension scores in this scenario only (HYPOTHETICAL sensitivity assumption; the Agent 5 snapshot is not modified).")

    facilities = db.query(core.A6CreditFacility).filter(core.A6CreditFacility.entity_id == entity_id).order_by(core.A6CreditFacility.id).all()
    active = [f for f in facilities if (f.status or "ACTIVE").upper() == "ACTIVE"]
    currencies = sorted({(f.currency or "USD").upper() for f in active})
    rows = [_map_facility(f, dims_eff, threshold, fraction) for f in active]
    actual, potentially, partial, agg_gaps = _aggregate(rows, currencies)
    gaps.extend(agg_gaps)
    if not active:
        gaps.append("No active credit facility is recorded for this entity — actual and potentially affected exposure are unavailable.")

    estimated_loss = None
    if loss_rate is not None and potentially is not None:
        estimated_loss = round(potentially * loss_rate, 2)
        loss_basis = f"ASSUMPTION: potentially_affected_exposure × user-supplied loss_rate {loss_rate}. Loss rate is an explicit scenario input, not an Agent 6 estimate."
    elif loss_rate is not None and potentially is None:
        loss_basis = "NOT CALCULATED: potentially affected exposure is unavailable."
    else:
        loss_basis = "NOT CALCULATED: no loss_rate supplied — Agent 6 does not infer loss rates or unsupported financial losses."

    def threshold_sensitivity(t: float) -> dict:
        a_rows = [_map_facility(f, dims_eff, t, fraction) for f in active]
        a_vals = [r["affected_exposure"] for r in a_rows if r["affected_exposure"] is not None]
        aff = round(sum(a_vals), 2) if a_vals else None
        loss = round(aff * loss_rate, 2) if (loss_rate is not None and aff is not None) else None
        return {
            "dimension_threshold": t,
            "affected_facilities": sum(1 for r in a_rows if r["affected"] is True),
            "potentially_affected_exposure": aff,
            "estimated_loss": loss,
            "partial": any(r["affected_exposure"] is None for r in a_rows),
        }

    raw_thresholds = p.get("thresholds") if isinstance(p.get("thresholds"), list) and p.get("thresholds") else [threshold - 20, threshold - 10, threshold, threshold + 10, threshold + 20]
    thresholds: list[float] = []
    for x in raw_thresholds:
        try:
            tx = float(x)
        except (TypeError, ValueError):
            continue
        tx = max(0.0, min(100.0, tx))
        if tx not in thresholds:
            thresholds.append(tx)
    thresholds.sort()
    sensitivity = [threshold_sensitivity(t) for t in thresholds]

    shock_comparison = None
    if shock is not None:
        base_dims = _effective_dims(dims, None)
        base_rows = [_map_facility(f, base_dims, threshold, fraction) for f in active]
        base_vals = [r["affected_exposure"] for r in base_rows if r["affected_exposure"] is not None]
        base_aff = round(sum(base_vals), 2) if base_vals else None
        shock_comparison = {
            "score_shock": shock, "dimension_threshold": threshold,
            "potentially_affected_exposure_with_shock": potentially,
            "potentially_affected_exposure_without_shock": base_aff,
            "delta": round(potentially - base_aff, 2) if (potentially is not None and base_aff is not None) else None,
            "tier": "HYPOTHETICAL_SENSITIVITY_ASSUMPTION",
            "note": "The Agent 5 snapshot is not modified; the score shock exists only in this scenario.",
        }

    affected_rows = [r for r in rows if (r["affected_exposure"] or 0) > 0]
    concentration = None
    if affected_rows and potentially and potentially > 0:
        shares = sorted([(r["facility_id"], r["affected_exposure"] / potentially) for r in affected_rows], key=lambda x: x[1], reverse=True)
        concentration = {
            "top_facility_id": shares[0][0], "top_facility_share": round(shares[0][1], 4),
            "hhi": round(sum(s * s for _, s in shares), 4),
            "facilities_with_affected_exposure": len(shares),
            "basis": "DERIVED: share of potentially affected exposure per facility; HHI = Σ share² (concentration index, 0–1).",
        }

    type_agg: dict[str, dict] = {}
    for r in rows:
        slot = type_agg.setdefault(r["facility_type"], {"facility_type": r["facility_type"], "facilities": 0, "actual_outstanding_exposure": 0.0, "has_actual": False, "potentially_affected_exposure": 0.0, "has_affected": False})
        slot["facilities"] += 1
        if r["outstanding_amount"] is not None:
            slot["actual_outstanding_exposure"] += r["outstanding_amount"]; slot["has_actual"] = True
        if r["affected_exposure"] is not None:
            slot["potentially_affected_exposure"] += r["affected_exposure"]; slot["has_affected"] = True
    by_type = []
    for slot in type_agg.values():
        by_type.append({
            "facility_type": slot["facility_type"], "facilities": slot["facilities"],
            "actual_outstanding_exposure": round(slot["actual_outstanding_exposure"], 2) if slot["has_actual"] else None,
            "potentially_affected_exposure": round(slot["potentially_affected_exposure"], 2) if slot["has_affected"] else None,
        })

    currency = currencies[0] if len(currencies) == 1 else None
    return {
        "entity_id": entity_id, "entity_label": core.entity_label(db, entity_id), "data_nature": core.data_nature(entity_id),
        "snapshot_id": snapshot_id,
        "methodology_version": core.METHODOLOGY_SCENARIO,
        "scenario_type": scenario_type,
        "parameters": {"dimension_threshold": threshold, "affected_fraction": fraction, "loss_rate": loss_rate, "score_shock": shock, "thresholds_used": thresholds},
        "dimension_scores_used": dims_eff,
        "dimension_score_shock": shock,
        "currency": currency, "currencies": currencies, "multi_currency": len(currencies) > 1,
        "exposure_mapping": rows,
        "actual_outstanding_exposure": actual,
        "actual_outstanding_basis": "RECORDED: sum of active facility outstanding_amount (Agent 6 recorded banking data)." if actual is not None else "NOT AVAILABLE: no recorded outstanding amount on active facilities.",
        "potentially_affected_exposure": potentially,
        "potentially_affected_partial": partial,
        "potentially_affected_basis": "DERIVED: sum of active facility outstanding_amount × affected_fraction where the maximum mapped Agent 5 dimension score ≥ dimension_threshold. Not a probability-weighted expected loss.",
        "estimated_loss": estimated_loss,
        "estimated_loss_calculated": estimated_loss is not None,
        "estimated_loss_basis": loss_basis,
        "loss_rate_supplied": loss_rate,
        "by_currency": _by_currency(rows),
        "by_facility_type": by_type,
        "concentration": concentration,
        "sensitivity": sensitivity,
        "score_shock_comparison": shock_comparison,
        "data_gaps": gaps,
        "labels": {
            "actual_outstanding_exposure": "RECORDED",
            "potentially_affected_exposure": "DERIVED",
            "estimated_loss": "ASSUMPTION_BASED" if estimated_loss is not None else "NOT_CALCULATED",
        },
    }


def scenario_dict(row: A6ExposureScenario) -> dict:
    res = dict(row.result or {})
    res.update({
        "scenario_id": row.scenario_id, "entity_id": row.entity_id, "impact_id": row.impact_id,
        "name": row.name, "description": row.description, "scenario_type": row.scenario_type,
        "parameters": row.parameters or res.get("parameters") or {},
        "data_nature": row.data_nature, "created_by": row.created_by, "created_at": core.iso(row.created_at),
    })
    return res


def new_run_row(scenario_id: str, entity_id: str, scenario_row_parameters: dict | None, result: dict,
                actor: str | None, run_number: int):
    """Build an A6ScenarioRun row for a stored scenario run (history is additive; the scenario row keeps its latest result)."""
    return A6ScenarioRun(
        run_id="scenrun-" + uuid.uuid4().hex[:10], scenario_id=scenario_id, entity_id=entity_id,
        run_number=int(run_number), parameters=dict(result.get("parameters") or scenario_row_parameters or {}),
        result=dict(result), data_nature=result.get("data_nature") or core.data_nature(entity_id),
        methodology_version=str(result.get("methodology_version") or core.METHODOLOGY_SCENARIO)[:64],
        created_by=actor or result.get("created_by") or "agent6",
    )


def next_run_number(db: Session, scenario_id: str) -> int:
    mx = db.query(func.max(A6ScenarioRun.run_number)).filter(A6ScenarioRun.scenario_id == scenario_id).scalar()
    return int(mx or 0) + 1


def run_dict(row: A6ScenarioRun) -> dict:
    return {
        "run_id": row.run_id, "scenario_id": row.scenario_id, "entity_id": row.entity_id,
        "run_number": row.run_number, "parameters": dict(row.parameters or {}),
        "result": dict(row.result or {}), "data_nature": row.data_nature,
        "methodology_version": row.methodology_version, "created_by": row.created_by,
        "created_at": core.iso(row.created_at),
    }


def create_scenario(db: Session, entity_id: str, payload: dict, actor: str | None = None) -> dict:
    name = str(payload.get("name") or "").strip()
    if not name:
        raise ValueError("name is required")
    impact_id = payload.get("impact_id") or None
    if impact_id:
        from app.agents.agent6.models import A6ImpactAssessment
        imp = db.query(A6ImpactAssessment).filter(A6ImpactAssessment.impact_id == impact_id).first()
        if imp is None:
            raise LookupError(f"impact assessment not found: {impact_id}")
        if imp.entity_id != entity_id:
            raise ValueError("impact_id does not belong to this entity")
    from app.agents.agent6.services import scenario_network
    result = scenario_network.compute_full_scenario(db, entity_id, payload)
    row = A6ExposureScenario(
        scenario_id="scen-" + uuid.uuid4().hex[:10], entity_id=entity_id, impact_id=impact_id,
        name=name[:200], description=payload.get("description"), scenario_type=result["scenario_type"],
        parameters=result["parameters"], result=result, data_nature=result["data_nature"],
        created_by=actor or payload.get("created_by") or "agent6",
    )
    db.add(row)
    db.flush()
    db.add(new_run_row(row.scenario_id, entity_id, result["parameters"], result, row.created_by, 1))
    db.commit()
    db.refresh(row)
    return scenario_dict(row)


def sensitivity_preview(db: Session, entity_id: str, payload: dict) -> dict:
    """Stateless sensitivity computation (not persisted)."""
    result = _compute(db, entity_id, payload)
    return {
        "entity_id": entity_id, "entity_label": result["entity_label"], "snapshot_id": result["snapshot_id"],
        "parameters": result["parameters"], "sensitivity": result["sensitivity"],
        "score_shock_comparison": result["score_shock_comparison"],
        "actual_outstanding_exposure": result["actual_outstanding_exposure"],
        "currency": result["currency"], "data_gaps": result["data_gaps"],
        "labels": result["labels"], "methodology_version": result["methodology_version"],
    }


def list_scenarios(db: Session, entity_id: str, limit: int = 100) -> dict:
    rows = (
        db.query(A6ExposureScenario).filter(A6ExposureScenario.entity_id == entity_id)
        .order_by(A6ExposureScenario.id.desc()).limit(limit).all()
    )
    items = [scenario_dict(r) for r in rows]
    return {
        "entity_id": entity_id, "items": items, "total": len(items),
        "comparison": [
            {
                "scenario_id": x.get("scenario_id"), "name": x.get("name"), "scenario_type": x.get("scenario_type"),
                "dimension_threshold": (x.get("parameters") or {}).get("dimension_threshold"),
                "affected_fraction": (x.get("parameters") or {}).get("affected_fraction"),
                "loss_rate": (x.get("parameters") or {}).get("loss_rate"),
                "currency": x.get("currency"),
                "actual_outstanding_exposure": x.get("actual_outstanding_exposure"),
                "potentially_affected_exposure": x.get("potentially_affected_exposure"),
                "estimated_loss": x.get("estimated_loss"),
                "estimated_loss_calculated": x.get("estimated_loss_calculated"),
                "created_at": x.get("created_at"),
            }
            for x in items
        ],
        "note": "BASE actual outstanding exposure is recorded banking data; potentially affected exposure is DERIVED; estimated loss is only calculated when a loss_rate scenario input is supplied (ASSUMPTION).",
    }


def get_scenario(db: Session, scenario_id: str) -> dict:
    row = db.query(A6ExposureScenario).filter(A6ExposureScenario.scenario_id == scenario_id).first()
    if row is None:
        raise LookupError(f"scenario not found: {scenario_id}")
    return scenario_dict(row)


def delete_scenario(db: Session, scenario_id: str) -> bool:
    row = db.query(A6ExposureScenario).filter(A6ExposureScenario.scenario_id == scenario_id).first()
    if row is None:
        return False
    db.query(A6ScenarioRun).filter(A6ScenarioRun.scenario_id == scenario_id).delete(synchronize_session=False)
    db.delete(row)
    db.commit()
    return True
