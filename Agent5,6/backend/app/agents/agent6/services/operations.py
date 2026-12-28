"""Agent 6 — Alert Operations Intelligence (Module 7, A6-01).

Derived operational metrics and time-bucketed analytics computed from stored Agent 6 records
(read-only Agent 5 ``CorporateRiskEvent.event_time`` is used for MTTD).  The operational metric
concepts (MTTD / MTTR / false-positive proxy / escalation rate / rolling alert count / time buckets)
are independently adapted from the DFIR-IRIS ``named_aggregations.py`` / ``query_engine.py`` research
documented in ``docs/agent6/open_source_research``.  No external source code is copied and no new
dependency is used.

Design rules:
- everything is computed on read; the dashboard remains an aggregation/observation layer;
- missing or invalid observations are excluded and never converted to zero;
- every KPI returns its unit, status, counts, coverage, period, calculation timestamp, basis and source;
- time is handled in UTC; future-dated alerts are excluded from operational analytics.
"""
from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from typing import Any, Callable

from sqlalchemy.orm import Session

from app.agents.agent5.models.corporate_entities import CorporateRiskEvent
from app.agents.agent6.models import A6Alert
from app.agents.agent6.services import alerts as alerts_mod
from app.agents.agent6.services import core

RANGE_OPTIONS = ("24h", "7d", "30d", "90d", "all", "custom")
RANGE_HOURS = {"24h": 24, "7d": 168, "30d": 720, "90d": 2160}
DEFAULT_RANGE = "30d"
MAX_DAILY_BUCKETS = 366
MAX_CUSTOM_RANGE_DAYS = 366

DURATION_BUCKET_EDGES = [
    (0.0, 1.0, "0-1h"),
    (1.0, 4.0, "1-4h"),
    (4.0, 12.0, "4-12h"),
    (12.0, 24.0, "12-24h"),
    (24.0, 72.0, "24-72h"),
    (72.0, None, "72h+"),
]

# Thresholds used by the deterministic insight rules (documented in METRIC_DEFINITIONS.md).
MATERIAL_RELATIVE_CHANGE_PCT = 25.0
MATERIAL_RATE_CHANGE_PP = 10.0
MIN_OBSERVATIONS_PER_PERIOD = 2
LOW_COVERAGE_PCT = 80.0

# Metric status codes.
STATUS_OK = "OK"
STATUS_INSUFFICIENT_DATA = "INSUFFICIENT_DATA"
STATUS_NOT_AVAILABLE = "NOT_AVAILABLE"


def _aware(dt: datetime | None) -> datetime | None:
    return alerts_mod.aware(dt)


def _round(v: float | None, nd: int = 2) -> float | None:
    return round(v, nd) if v is not None else None


def _mean(vals: list[float]) -> float | None:
    return _round(sum(vals) / len(vals), 2) if vals else None


class Period:
    """UTC analysis period.  ``start_dt`` is inclusive; ``end_dt`` is inclusive (<= end)."""

    def __init__(self, key: str, start_dt: datetime | None, end_dt: datetime,
                 comp_start_dt: datetime | None = None, comp_end_dt: datetime | None = None,
                 hours: int | None = None):
        self.key = key
        self.start_dt = start_dt
        self.end_dt = end_dt
        self.comp_start_dt = comp_start_dt
        self.comp_end_dt = comp_end_dt
        self.hours = hours

    @property
    def comparison(self) -> bool:
        return self.comp_start_dt is not None and self.comp_end_dt is not None

    def contains(self, dt: datetime | None) -> bool:
        d = _aware(dt)
        if d is None:
            return False
        if d > self.end_dt:
            return False
        if self.start_dt is not None and d < self.start_dt:
            return False
        return True

    def previous_contains(self, dt: datetime | None) -> bool:
        d = _aware(dt)
        if d is None or self.comp_start_dt is None or self.comp_end_dt is None:
            return False
        # Previous period is half-open [comp_start_dt, comp_end_dt) to avoid overlap.
        return self.comp_start_dt <= d < self.comp_end_dt

    def to_dict(self) -> dict:
        comp = None
        if self.comp_start_dt is not None and self.comp_end_dt is not None:
            comp = {
                "start": core.iso(self.comp_start_dt),
                "end": core.iso(self.comp_end_dt),
                "start_date": self.comp_start_dt.date().isoformat(),
                "end_date": self.comp_end_dt.date().isoformat(),
                "policy": "immediately preceding period of equal length; upper bound exclusive",
            }
        return {
            "key": self.key,
            "start": core.iso(self.start_dt),
            "end": core.iso(self.end_dt),
            "start_date": self.start_dt.date().isoformat() if self.start_dt is not None else None,
            "end_date": self.end_dt.date().isoformat(),
            "timezone": "UTC",
            "hours": self.hours,
            "rolling": self.key in RANGE_HOURS,
            "comparison": comp,
        }


def parse_range(range_key: str | None, start_date: str | None, end_date: str | None, now: datetime) -> Period:
    """Resolve the request's time range into a UTC Period (raises ValueError on invalid input)."""
    now_utc = _aware(now or core.now_utc())
    key = (range_key or DEFAULT_RANGE).strip().lower()
    if key not in RANGE_OPTIONS:
        raise ValueError(f"range must be one of {list(RANGE_OPTIONS)}")
    if key == "custom":
        if not start_date or not end_date:
            raise ValueError("start_date and end_date are required when range=custom (YYYY-MM-DD)")
        try:
            sd = date.fromisoformat(str(start_date).strip())
            ed = date.fromisoformat(str(end_date).strip())
        except Exception as exc:
            raise ValueError("start_date and end_date must be valid dates in YYYY-MM-DD format") from exc
        if ed < sd:
            raise ValueError("end_date must not be earlier than start_date")
        if (ed - sd).days + 1 > MAX_CUSTOM_RANGE_DAYS:
            raise ValueError(f"custom range must not exceed {MAX_CUSTOM_RANGE_DAYS} days")
        start_dt = datetime.combine(sd, time.min, tzinfo=timezone.utc)
        end_dt = datetime.combine(ed, time.max, tzinfo=timezone.utc)
        span = end_dt - start_dt
        return Period("custom", start_dt, end_dt, start_dt - span, start_dt, None)
    if start_date or end_date:
        raise ValueError("start_date/end_date are only supported together with range=custom")
    if key == "all":
        return Period("all", None, now_utc, None, None, None)
    hours = RANGE_HOURS[key]
    start_dt = now_utc - timedelta(hours=hours)
    return Period(key, start_dt, now_utc, start_dt - timedelta(hours=hours), start_dt, hours)


# ---------------------------------------------------------------------------------------------
# Observation helpers
# ---------------------------------------------------------------------------------------------
def _durations(rows: list[A6Alert], start_attr: str, end_attr: str) -> tuple[list[float], int, int, dict[str, float | None]]:
    """Return (valid_hours, invalid_count, missing_count, per_alert_hours) for end − start."""
    valid: list[float] = []
    invalid = 0
    missing = 0
    per: dict[str, float | None] = {}
    for a in rows:
        start = _aware(getattr(a, start_attr, None))
        end = _aware(getattr(a, end_attr, None))
        if start is None or end is None:
            missing += 1
            per[a.alert_id] = None
            continue
        delta = (end - start).total_seconds() / 3600.0
        if delta < 0:
            invalid += 1
            per[a.alert_id] = None
            continue
        d = round(delta, 2)
        valid.append(d)
        per[a.alert_id] = d
    return valid, invalid, missing, per


def _alert_entity(a: A6Alert) -> str | None:
    """Normalised alert enterprise id, or None when missing. Alerts without an enterprise never resolve events."""
    value = getattr(a, "entity_id", None)
    if value is None:
        return None
    s = str(value).strip()
    return s or None


def load_linked_event_times(db: Session, rows: list[A6Alert]) -> dict[tuple[str, str], datetime | None]:
    """Read-only lookup of Agent 5 ``CorporateRiskEvent.event_time`` for linked event ids.

    Enterprise isolation (INT-04): only events whose ``entity_id`` equals the linked alert's
    ``entity_id`` are returned. The query itself filters by the requested event ids and entity ids, and
    the result is keyed by ``(entity_id, event_id)`` so a link to another enterprise's event can never
    resolve for an alert of a different enterprise. Alerts with a missing/blank enterprise resolve nothing.
    """
    pairs: set[tuple[str, str]] = set()
    for a in rows:
        entity_id = _alert_entity(a)
        if entity_id is None:
            continue
        for eid in (a.linked_event_ids or []):
            if eid:
                pairs.add((entity_id, str(eid)))
    out: dict[tuple[str, str], datetime | None] = {}
    if pairs:
        ids = sorted({eid for _, eid in pairs})
        entity_ids = sorted({ent for ent, _ in pairs})
        events = (
            db.query(CorporateRiskEvent)
            .filter(
                CorporateRiskEvent.event_id.in_(ids),
                CorporateRiskEvent.entity_id.in_(entity_ids),
            )
            .all()
        )
        for ev in events:
            key = (str(ev.entity_id).strip(), str(ev.event_id))
            if key in pairs:
                out[key] = _aware(ev.event_time) if ev.event_time is not None else None
    return out


def count_cross_enterprise_event_references(db: Session, rows: list[A6Alert]) -> int:
    """Count alert→event references whose event row exists but belongs to a different enterprise.

    Diagnostic only: these references are excluded from MTTD and follow the existing missing rule (the
    alert has no valid same-enterprise linked event). Nonexistent events or alerts without an enterprise
    are not counted here (they remain plain missing observations).
    """
    refs: set[tuple[str, str, str]] = set()
    for idx, a in enumerate(rows):
        entity_id = _alert_entity(a)
        if entity_id is None:
            continue
        aid = str(getattr(a, "alert_id", None) or f"#{idx}")
        for eid in (a.linked_event_ids or []):
            if eid:
                refs.add((aid, entity_id, str(eid)))
    if not refs:
        return 0
    ids = sorted({eid for _, _, eid in refs})
    events = (
        db.query(CorporateRiskEvent.event_id, CorporateRiskEvent.entity_id)
        .filter(CorporateRiskEvent.event_id.in_(ids))
        .all()
    )
    owners = {str(eid): (str(ent).strip() if ent is not None else "") for eid, ent in events}
    return sum(1 for _aid, ent, eid in refs if eid in owners and owners[eid] != ent)


def _linked_event_time(alert: A6Alert, eid: str, event_times: dict) -> datetime | None:
    """Resolve one linked event time for an alert, gated by the alert's enterprise.

    Enterprise-keyed maps ``{(entity_id, event_id): time}`` produced by ``load_linked_event_times`` are the
    normal path. A plain ``{event_id: time}`` map (legacy pure-helper callers/tests) is honoured only when
    the alert has an enterprise id, so an alert without an enterprise can never bypass isolation.
    """
    entity_id = _alert_entity(alert)
    if entity_id is None:
        return None
    if (entity_id, eid) in event_times:
        return event_times[(entity_id, eid)]
    if eid in event_times:
        return event_times[eid]
    return None


def compute_mttd(rows: list[A6Alert], event_times: dict) -> tuple[list[float], int, int, dict[str, float | None]]:
    """MTTD per alert = alert.created_at − earliest linked same-enterprise Agent 5 source event_time.

    Deterministic selection: the earliest valid ``event_time`` among the alert's linked Agent 5 events
    belonging to the alert's own enterprise is used as the source event time. Linked ids without a
    matching same-enterprise event / timestamp (including cross-enterprise references and alerts without
    an enterprise) are treated as missing. Negative durations are invalid and excluded.
    """
    valid: list[float] = []
    invalid = 0
    missing = 0
    per: dict[str, float | None] = {}
    for a in rows:
        linked = [str(eid) for eid in (a.linked_event_ids or []) if eid]
        times = []
        for eid in linked:
            t = _linked_event_time(a, str(eid), event_times)
            if t is not None:
                times.append(t)
        if not times:
            missing += 1
            per[a.alert_id] = None
            continue
        source_time = min(times)
        created = _aware(a.created_at)
        if created is None:
            missing += 1
            per[a.alert_id] = None
            continue
        delta = (created - source_time).total_seconds() / 3600.0
        if delta < 0:
            invalid += 1
            per[a.alert_id] = None
            continue
        d = round(delta, 2)
        valid.append(d)
        per[a.alert_id] = d
    return valid, invalid, missing, per


def _base_metric(key: str, unit: str, period: Period, now: datetime, basis: str, data_source: str, **extra: Any) -> dict:
    m = {
        "key": key,
        "value": None,
        "unit": unit,
        "status": STATUS_NOT_AVAILABLE,
        "numerator": None,
        "denominator": None,
        "valid_count": 0,
        "invalid_count": 0,
        "missing_count": 0,
        "eligible_count": 0,
        "coverage_pct": None,
        "period": period.to_dict(),
        "calculated_at": core.iso(now),
        "basis": basis,
        "data_source": data_source,
    }
    m.update(extra)
    return m


def _average_metric(key: str, unit: str, valid: list[float], invalid: int, missing: int, eligible: int,
                    period: Period, now: datetime, basis: str, data_source: str, **extra: Any) -> dict:
    m = _base_metric(key, unit, period, now, basis, data_source, **extra)
    m["valid_count"] = len(valid)
    m["invalid_count"] = invalid
    m["missing_count"] = missing
    m["eligible_count"] = eligible
    m["coverage_pct"] = round(len(valid) / eligible * 100.0, 2) if eligible > 0 else None
    if valid:
        m["value"] = _mean(valid)
        m["status"] = STATUS_OK
    elif eligible > 0:
        m["status"] = STATUS_INSUFFICIENT_DATA
    else:
        m["status"] = STATUS_NOT_AVAILABLE
    return m


def _rate_metric(key: str, numerator: int | None, denominator: int | None, valid_count: int, invalid_count: int,
                 missing_count: int, eligible_count: int, period: Period, now: datetime, basis: str,
                 data_source: str, **extra: Any) -> dict:
    m = _base_metric(key, "percent", period, now, basis, data_source, **extra)
    m["numerator"] = numerator
    m["denominator"] = denominator
    m["valid_count"] = valid_count
    m["invalid_count"] = invalid_count
    m["missing_count"] = missing_count
    m["eligible_count"] = eligible_count
    m["coverage_pct"] = round(valid_count / eligible_count * 100.0, 2) if eligible_count > 0 else None
    if denominator:
        m["value"] = round((numerator or 0) / denominator * 100.0, 2)
        m["status"] = STATUS_OK
    elif eligible_count > 0:
        m["status"] = STATUS_INSUFFICIENT_DATA
    else:
        m["status"] = STATUS_NOT_AVAILABLE
    return m


# ---------------------------------------------------------------------------------------------
# Individual metrics
# ---------------------------------------------------------------------------------------------
def _mttd_metric(db: Session, period_alerts: list[A6Alert], event_times: dict,
                 period: Period, now: datetime) -> tuple[dict, dict[str, float | None]]:
    valid, invalid, missing, per = compute_mttd(period_alerts, event_times)
    cross_enterprise_refs = count_cross_enterprise_event_references(db, period_alerts)
    metric = _average_metric(
        "mttd_hours", "hours", valid, invalid, missing, len(period_alerts), period, now,
        "MTTD = alert.created_at − source event time (earliest linked Agent 5 CorporateRiskEvent.event_time belonging to the alert's own enterprise, read-only). "
        "UTC hours; mean over valid observations; alerts without a linked same-enterprise event/timestamp are missing; negative durations are invalid; "
        "null when no valid observations exist. Cross-enterprise linked event references are excluded (they are not used as missing-event timestamps and are reported separately).",
        "a6_alerts.linked_event_ids, a6_alerts.entity_id, a6_alerts.created_at, corporate_risk_events.event_time, corporate_risk_events.entity_id (Agent 5, read-only)",
        source_event_selection="earliest linked event_time among linked Agent 5 events of the alert's own enterprise",
        source_event_field="CorporateRiskEvent.event_time",
        cross_enterprise_event_reference_count=cross_enterprise_refs,
    )
    return metric, per


def _mttr_metric(period_alerts: list[A6Alert], period: Period, now: datetime) -> tuple[dict, list[float], int, int, dict[str, float | None]]:
    valid, invalid, missing, per = _durations(period_alerts, "created_at", "resolved_at")
    metric = _average_metric(
        "mttr_hours", "hours", valid, invalid, missing, len(period_alerts), period, now,
        "MTTR = alert.resolved_at − alert.created_at for alerts in the selected period that have a recorded resolution timestamp. "
        "Unresolved alerts are missing; negative durations are invalid; mean over valid observations; null when none are valid. "
        "The legacy all-time fields alerts.avg_resolution_hours / resolved_count are preserved unchanged.",
        "a6_alerts.created_at, a6_alerts.resolved_at",
        legacy_field="alerts.avg_resolution_hours",
    )
    return metric, valid, invalid, missing, per


def _ack_metric(period_alerts: list[A6Alert], period: Period, now: datetime) -> tuple[dict, list[float], int, int, dict[str, float | None]]:
    valid, invalid, missing, per = _durations(period_alerts, "created_at", "acknowledged_at")
    metric = _average_metric(
        "avg_acknowledgement_hours", "hours", valid, invalid, missing, len(period_alerts), period, now,
        "Average acknowledgement time = alert.acknowledged_at − alert.created_at for alerts in the selected period. "
        "Alerts never acknowledged are missing; negative durations are invalid; null when no valid observations exist. "
        "The legacy all-time fields alerts.avg_acknowledgement_hours / acknowledged_count are preserved unchanged.",
        "a6_alerts.created_at, a6_alerts.acknowledged_at",
        legacy_field="alerts.avg_acknowledgement_hours",
    )
    return metric, valid, invalid, missing, per


def compute_false_positive_proxy(period_alerts: list[A6Alert]) -> dict:
    """False Positive Rate (Proxy) = resolved alerts with NO_MATERIAL_IMPACT / resolved alerts with valid outcomes."""
    resolved = [a for a in period_alerts if a.resolved_at is not None or a.status in ("RESOLVED", "CLOSED")]
    valid = [a for a in resolved if a.resolution_outcome in alerts_mod.RESOLUTION_OUTCOMES]
    invalid = [a for a in resolved if a.resolution_outcome not in (None, "") and a.resolution_outcome not in alerts_mod.RESOLUTION_OUTCOMES]
    missing = [a for a in resolved if a.resolution_outcome in (None, "")]
    numerator = sum(1 for a in valid if a.resolution_outcome == "NO_MATERIAL_IMPACT")
    return {"resolved": len(resolved), "valid": len(valid), "invalid": len(invalid), "missing": len(missing),
            "numerator": numerator, "denominator": len(valid)}


def _fpr_metric(period_alerts: list[A6Alert], period: Period, now: datetime) -> tuple[dict, dict]:
    fp = compute_false_positive_proxy(period_alerts)
    metric = _rate_metric(
        "false_positive_rate_proxy", fp["numerator"], fp["denominator"], fp["valid"], fp["invalid"], fp["missing"],
        fp["resolved"], period, now,
        "False Positive Rate (Proxy) = resolved alerts in the selected period with resolution_outcome NO_MATERIAL_IMPACT ÷ "
        "resolved alerts in the period with a valid resolution_outcome. Open/pending alerts excluded. "
        "NO_MATERIAL_IMPACT is a proxy indicator, not a verified ground-truth false-positive label. "
        "Null when the denominator is zero; 0.00% is an actual zero when the denominator is positive.",
        "a6_alerts.status, a6_alerts.resolved_at, a6_alerts.resolution_outcome",
        proxy=True,
        proxy_outcome="NO_MATERIAL_IMPACT",
        resolved_alerts=fp["resolved"],
    )
    return metric, fp


def compute_escalation(period_alerts: list[A6Alert]) -> dict:
    distinct = {a.alert_id: a for a in period_alerts}
    valid = [a for a in distinct.values() if a.escalation_level is not None]
    missing = len(distinct) - len(valid)
    numerator = sum(1 for a in valid if int(a.escalation_level or 0) > 0)
    return {"eligible": len(distinct), "valid": len(valid), "missing": missing, "numerator": numerator, "denominator": len(valid)}


def _escalation_metric(period_alerts: list[A6Alert], period: Period, now: datetime) -> tuple[dict, dict]:
    esc = compute_escalation(period_alerts)
    metric = _rate_metric(
        "escalation_rate", esc["numerator"], esc["denominator"], esc["valid"], 0, esc["missing"], esc["eligible"],
        period, now,
        "Escalation Rate = distinct alerts in the selected period with escalation_level > 0 ÷ distinct alerts in the period. "
        "Deduplicated by alert_id. Null when there are no eligible alerts; 0.00% is an actual zero when alerts exist. "
        "Alert lifecycle statuses are not changed by this metric.",
        "a6_alerts.alert_id, a6_alerts.escalation_level",
    )
    return metric, esc


def compute_last_24h(scope_alerts: list[A6Alert], alerts_in_scope_all: int, now: datetime, period: Period) -> dict:
    window_start = now - timedelta(hours=24)
    count = 0
    for a in scope_alerts:
        created = _aware(a.created_at)
        if created is None:
            continue
        if window_start <= created <= now:
            count += 1
    return {
        "count": count,
        "window_start": core.iso(window_start),
        "window_end": core.iso(now),
        "alerts_in_scope": alerts_in_scope_all,
        "metric": _base_metric(
            "alerts_last_24h", "count", period, now,
            "Rolling count of alerts created in (calculation_time − 24h, calculation_time]; future-dated alerts excluded; "
            "independent of the selected analysis period; filters by the selected entity scope only.",
            "a6_alerts.created_at",
            value=count, status=STATUS_OK, numerator=count, denominator=None,
            valid_count=alerts_in_scope_all, invalid_count=0, missing_count=0, eligible_count=alerts_in_scope_all,
            coverage_pct=100.0 if alerts_in_scope_all > 0 else None,
            window_start=core.iso(window_start), window_end=core.iso(now), rolling_window_hours=24,
        ),
    }


# ---------------------------------------------------------------------------------------------
# Aggregations
# ---------------------------------------------------------------------------------------------
def _lifecycle(period_alerts: list[A6Alert]) -> dict:
    by_status = {s: 0 for s in alerts_mod.STATUSES}
    for a in period_alerts:
        by_status[a.status] = by_status.get(a.status, 0) + 1
    total = len(period_alerts)
    percentages = {s: (round(n / total * 100.0, 2) if total > 0 else None) for s, n in by_status.items()}
    open_count = sum(1 for a in period_alerts if a.status in alerts_mod.OPEN_STATUSES)
    return {
        "by_status": by_status,
        "percentages": percentages,
        "total": total,
        "open": open_count,
        "statuses": list(alerts_mod.STATUSES),
        "basis": "Current lifecycle status of alerts created within the selected period (existing Agent 6 statuses only).",
    }


def _trigger_rule(a: A6Alert) -> str:
    rules = a.trigger_rules or []
    if isinstance(rules, list) and rules and isinstance(rules[0], dict):
        rt = rules[0].get("rule_type")
        if rt:
            return str(rt)
    return "UNKNOWN"


def _trigger_distribution(period_alerts: list[A6Alert]) -> dict:
    counts: dict[str, int] = {}
    for a in period_alerts:
        key = _trigger_rule(a)
        counts[key] = counts.get(key, 0) + 1
    total = len(period_alerts)
    rows = [{"rule_type": k, "count": v, "share_pct": round(v / total * 100.0, 2) if total > 0 else None}
            for k, v in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))]
    return {
        "items": rows,
        "total": total,
        "basis": "Alerts counted once by the trigger rule type of their primary trigger rule (trigger_rules[0].rule_type); "
                 "UNKNOWN when no trigger rule is recorded.",
    }


def _group_performance(period_alerts: list[A6Alert], group_fn: Callable[[A6Alert], str],
                       mttd_per: dict[str, float | None], ack_per: dict[str, float | None],
                       res_per: dict[str, float | None], fixed_keys: list[str] | None = None) -> list[dict]:
    groups: dict[str, list[A6Alert]] = {}
    for a in period_alerts:
        groups.setdefault(group_fn(a), []).append(a)
    for key in (fixed_keys or []):
        groups.setdefault(key, [])
    out: list[dict] = []
    for key in sorted(groups.keys(), key=lambda k: (str(k))):
        items = groups[key]

        def _avg(per: dict[str, float | None]) -> tuple[float | None, int]:
            vals = [per.get(x.alert_id) for x in items if per.get(x.alert_id) is not None]
            return (_mean(vals), len(vals))

        mttd_v, mttd_n = _avg(mttd_per)
        ack_v, ack_n = _avg(ack_per)
        res_v, res_n = _avg(res_per)
        out.append({
            "key": key,
            "alerts": len(items),
            "mttd_hours": mttd_v, "mttd_valid_count": mttd_n,
            "acknowledgement_hours": ack_v, "acknowledgement_valid_count": ack_n,
            "resolution_hours": res_v, "resolution_valid_count": res_n,
        })
    out.sort(key=lambda x: (-x["alerts"], str(x["key"])))
    return out


def _distribution(values: list[float]) -> dict:
    buckets = [{"key": label, "min_hours": lo, "max_hours": hi, "count": 0} for lo, hi, label in DURATION_BUCKET_EDGES]
    for v in values:
        for b in buckets:
            if v >= b["min_hours"] and (b["max_hours"] is None or v < b["max_hours"]):
                b["count"] += 1
                break
    return {
        "buckets": buckets,
        "total_valid": len(values),
        "unit": "hours",
        "bucket_basis": "Half-open intervals [min_hours, max_hours) over valid durations in hours; the last bucket is open-ended.",
    }


def _daily_volume(period: Period, period_alerts: list[A6Alert], scope_alerts: list[A6Alert]) -> dict:
    end_date = period.end_dt.date()
    if period.start_dt is not None:
        start_date = period.start_dt.date()
    else:
        if not scope_alerts:
            return {"buckets": [], "total": 0, "start_date": None, "end_date": end_date.isoformat(),
                    "timezone": "UTC", "truncated": False, "days": 0,
                    "basis": "Daily alert counts by alert.created_at (UTC) for alerts created within the selected period; "
                             "empty days are zero-filled; no alerts exist in scope for an 'all' range."}
        start_date = min(_aware(a.created_at).date() for a in scope_alerts if _aware(a.created_at) is not None)
        if start_date > end_date:
            start_date = end_date
    truncated = False
    if (end_date - start_date).days + 1 > MAX_DAILY_BUCKETS:
        start_date = end_date - timedelta(days=MAX_DAILY_BUCKETS - 1)
        truncated = True
    days: list[date] = []
    cur = start_date
    while cur <= end_date:
        days.append(cur)
        cur += timedelta(days=1)
    index = {d: i for i, d in enumerate(days)}
    buckets = [{"date": d.isoformat(), "total": 0, "by_severity": {s: 0 for s in alerts_mod.SEVERITIES}} for d in days]
    for a in period_alerts:
        dt = _aware(a.created_at)
        if dt is None:
            continue
        idx = index.get(dt.date())
        if idx is None:
            continue
        b = buckets[idx]
        b["total"] += 1
        sev = a.severity if a.severity in b["by_severity"] else None
        if sev is not None:
            b["by_severity"][sev] += 1
        else:
            b["by_severity"][a.severity] = b["by_severity"].get(a.severity, 0) + 1
    return {
        "buckets": buckets,
        "total": sum(b["total"] for b in buckets),
        "start_date": start_date.isoformat(),
        "end_date": end_date.isoformat(),
        "timezone": "UTC",
        "truncated": truncated,
        "days": len(buckets),
        "max_buckets": MAX_DAILY_BUCKETS,
        "basis": "Chronological daily buckets (UTC calendar dates) covering the selected period; alert counted by alert.created_at (UTC) "
                 "if inside the period; empty days are zero-filled; future-dated alerts excluded; buckets capped at "
                 f"{MAX_DAILY_BUCKETS} days (truncated=true when older alerts fall outside).",
    }


def _heatmap(period_alerts: list[A6Alert], period: Period) -> dict:
    matrix = [[0] * 24 for _ in range(7)]
    for a in period_alerts:
        dt = _aware(a.created_at)
        if dt is None:
            continue
        matrix[dt.weekday()][dt.hour] += 1
    total = sum(sum(row) for row in matrix)
    max_count = max((max(row) for row in matrix), default=0)
    return {
        "matrix": matrix,
        "weekday_order": ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],
        "hours": list(range(24)),
        "max_count": max_count,
        "total": total,
        "timezone": "UTC",
        "sufficient_data": total > 0,
        "period": period.to_dict(),
        "basis": "Alert counts by UTC weekday (Mon=0) and UTC hour (0–23) of alert.created_at for alerts created within the selected period; "
                 "zero counts are actual zeros; empty state when no alerts exist in the period.",
    }


# ---------------------------------------------------------------------------------------------
# Operational insights (deterministic statistical observations only)
# ---------------------------------------------------------------------------------------------
def _insight(code: str, kind: str, params: dict, basis: str) -> dict:
    return {"code": code, "kind": kind, "source": "STATISTICAL_RULE", "ai_generated": False, "params": params, "basis": basis}


def _direction(cur: float, prev: float) -> str:
    if cur > prev:
        return "increased"
    if cur < prev:
        return "decreased"
    return "unchanged"


def _metric_values_for_period(rows: list[A6Alert], event_times: dict[str, datetime | None]) -> dict:
    mttd_valid, _, _, _ = compute_mttd(rows, event_times)
    res_valid, _, _, _ = _durations(rows, "created_at", "resolved_at")
    ack_valid, _, _, _ = _durations(rows, "created_at", "acknowledged_at")
    fp = compute_false_positive_proxy(rows)
    esc = compute_escalation(rows)
    return {
        "alerts": len(rows),
        "mttd": (_mean(mttd_valid), len(mttd_valid)),
        "resolved_hours": (_mean(res_valid), len(res_valid)),
        "ack_hours": (_mean(ack_valid), len(ack_valid)),
        "fpr": (round(fp["numerator"] / fp["denominator"] * 100.0, 2) if fp["denominator"] else None, fp["denominator"]),
        "fpr_numerator": fp["numerator"],
        "escalation_rate": (round(esc["numerator"] / esc["denominator"] * 100.0, 2) if esc["denominator"] else None, esc["denominator"]),
        "escalation_numerator": esc["numerator"],
    }


def _build_insights(period: Period, cur_alerts: list[A6Alert], prev_alerts: list[A6Alert],
                    event_times: dict[str, datetime | None], metrics: dict[str, dict],
                    heatmap: dict, period_has_more_data: bool = False) -> tuple[list[dict], dict]:
    insights: list[dict] = []
    thresholds = {
        "material_relative_change_pct": MATERIAL_RELATIVE_CHANGE_PCT,
        "min_observations_per_period": MIN_OBSERVATIONS_PER_PERIOD,
        "material_rate_change_pp": MATERIAL_RATE_CHANGE_PP,
        "low_coverage_pct": LOW_COVERAGE_PCT,
    }
    cur = _metric_values_for_period(cur_alerts, event_times)
    if period.comparison:
        prev = _metric_values_for_period(prev_alerts, event_times)
        if prev["alerts"] > 0:
            change = round((cur["alerts"] - prev["alerts"]) / prev["alerts"] * 100.0, 2)
            insights.append(_insight(
                "VOLUME_CHANGE", "OBSERVATION",
                {"current": cur["alerts"], "previous": prev["alerts"], "change_pct": change, "direction": _direction(cur["alerts"], prev["alerts"])},
                "Alert count created in the selected period compared with the immediately preceding period of equal length; "
                "percentage change = (current − previous) ÷ previous × 100.",
            ))
        elif cur["alerts"] > 0:
            insights.append(_insight(
                "VOLUME_NO_BASELINE", "OBSERVATION",
                {"current": cur["alerts"], "previous": 0},
                "Alerts exist in the selected period but none in the preceding comparison period; no percentage change is computed.",
            ))

        not_compared: list[str] = []

        def _compare_mean(code: str, metric_label: str, cur_pair: tuple[float | None, int], prev_pair: tuple[float | None, int]) -> None:
            c_val, c_n = cur_pair
            p_val, p_n = prev_pair
            if c_val is None or p_val is None or c_n < MIN_OBSERVATIONS_PER_PERIOD or p_n < MIN_OBSERVATIONS_PER_PERIOD:
                not_compared.append(metric_label)
                return
            if p_val == 0:
                if c_val > 0:
                    insights.append(_insight(code, "OBSERVATION", {"current": c_val, "previous": p_val, "change_pct": None,
                                                                    "direction": "increased", "current_samples": c_n, "previous_samples": p_n},
                                              "Previous period mean is 0; percentage change is undefined; absolute value shown."))
                return
            change = round((c_val - p_val) / p_val * 100.0, 2)
            if abs(change) >= MATERIAL_RELATIVE_CHANGE_PCT:
                insights.append(_insight(code, "OBSERVATION", {
                    "current": c_val, "previous": p_val, "change_pct": change,
                    "direction": _direction(c_val, p_val), "current_samples": c_n, "previous_samples": p_n,
                    "threshold_pct": MATERIAL_RELATIVE_CHANGE_PCT,
                }, f"Mean {metric_label} in the selected period vs the immediately preceding period of equal length; reported when "
                   f"both periods have at least {MIN_OBSERVATIONS_PER_PERIOD} valid observations and the change is at least "
                   f"{MATERIAL_RELATIVE_CHANGE_PCT:.0f}%."))

        _compare_mean("MTTD_CHANGE", "mttd", cur["mttd"], prev["mttd"])
        _compare_mean("MTTR_CHANGE", "mttr", cur["resolved_hours"], prev["resolved_hours"])
        _compare_mean("ACK_TIME_CHANGE", "ack", cur["ack_hours"], prev["ack_hours"])

        def _compare_rate(code: str, metric_label: str, cur_pair: tuple[float | None, int], prev_pair: tuple[float | None, int]) -> None:
            c_val, c_n = cur_pair
            p_val, p_n = prev_pair
            if c_val is None or p_val is None or c_n < MIN_OBSERVATIONS_PER_PERIOD or p_n < MIN_OBSERVATIONS_PER_PERIOD:
                not_compared.append(metric_label)
                return
            diff = round(c_val - p_val, 2)
            if abs(diff) >= MATERIAL_RATE_CHANGE_PP:
                insights.append(_insight(code, "OBSERVATION", {
                    "current_pct": c_val, "previous_pct": p_val, "change_pp": diff,
                    "direction": _direction(c_val, p_val), "current_samples": c_n, "previous_samples": p_n,
                    "threshold_pp": MATERIAL_RATE_CHANGE_PP,
                }, f"{metric_label} in the selected period vs the immediately preceding period of equal length; reported when both "
                   f"periods have at least {MIN_OBSERVATIONS_PER_PERIOD} observations and the absolute change is at least "
                   f"{MATERIAL_RATE_CHANGE_PP:.0f} percentage points."))

        _compare_rate("ESCALATION_RATE_CHANGE", "escalation_rate", cur["escalation_rate"], prev["escalation_rate"])
        _compare_rate("FALSE_POSITIVE_RATE_CHANGE", "false_positive_rate_proxy", cur["fpr"], prev["fpr"])
        if not_compared:
            insights.append(_insight("INSUFFICIENT_COMPARISON_DATA", "DATA_QUALITY", {"metrics": sorted(set(not_compared)),
                                                                                       "min_observations_per_period": MIN_OBSERVATIONS_PER_PERIOD},
                                     "Comparison observations are omitted when either period has fewer than the minimum valid observations."))
    else:
        # 'all' range has no preceding comparison period
        pass

    # Time concentration (peak weekday and hour from the heatmap)
    if heatmap["total"] > 0:
        matrix = heatmap["matrix"]
        weekday_totals = [sum(matrix[d]) for d in range(7)]
        hour_totals = [sum(matrix[d][h] for d in range(7)) for h in range(24)]
        top_day = max(range(7), key=lambda d: (weekday_totals[d], -d))
        top_hour = max(range(24), key=lambda h: (hour_totals[h], -h))
        total = heatmap["total"]
        insights.append(_insight("TIME_CONCENTRATION", "OBSERVATION", {
            "top_weekday": top_day, "top_weekday_count": weekday_totals[top_day],
            "top_weekday_share_pct": round(weekday_totals[top_day] / total * 100.0, 2),
            "top_hour": top_hour, "top_hour_count": hour_totals[top_hour],
            "top_hour_share_pct": round(hour_totals[top_hour] / total * 100.0, 2),
            "total": total,
        }, "Most frequent UTC weekday and UTC hour of alert.created_at among alerts created in the selected period; "
           "ties resolved deterministically (earliest weekday / earliest hour)."))

    # Data coverage / availability observations
    metric_list = list(metrics.values())
    low = [{"key": m["key"], "coverage_pct": m["coverage_pct"], "valid_count": m["valid_count"], "eligible_count": m["eligible_count"]}
           for m in metric_list if m.get("coverage_pct") is not None and m["coverage_pct"] < LOW_COVERAGE_PCT and m["eligible_count"] > 0]
    if low:
        insights.append(_insight("LOW_COVERAGE_METRICS", "DATA_QUALITY", {"metrics": low, "threshold_pct": LOW_COVERAGE_PCT},
                                 f"Metrics with valid-sample coverage below {LOW_COVERAGE_PCT:.0f}% of their eligible population."))
    unavailable = [{"key": m["key"], "status": m["status"], "eligible_count": m["eligible_count"]}
                   for m in metric_list if m["status"] != STATUS_OK]
    if unavailable:
        insights.append(_insight("METRICS_NOT_AVAILABLE", "DATA_QUALITY", {"metrics": unavailable},
                                 "Metrics that are null because there are no eligible observations (NOT_AVAILABLE) or no valid "
                                 "observations among eligible records (INSUFFICIENT_DATA)."))
    if period_has_more_data:
        pass

    meta = {
        "source": "STATISTICAL_RULE",
        "ai_generated": False,
        "llm_used": False,
        "note": "Deterministic statistical observations computed from stored Agent 6 records; no LLM generated, altered or fabricated "
                "any metric or insight. Thresholds are fixed, documented rules.",
        "thresholds": thresholds,
    }
    return insights, meta


# ---------------------------------------------------------------------------------------------
# Public builder
# ---------------------------------------------------------------------------------------------
def build_operations(db: Session, alerts: list[A6Alert], now: datetime | None = None,
                     range_key: str | None = DEFAULT_RANGE, start_date: str | None = None,
                     end_date: str | None = None) -> dict:
    """Build the Module 7 operational intelligence block from the scope's stored alerts.

    ``alerts`` is the full scope alert list (already filtered by entity scope, if any); it is not
    modified.  All computations use UTC and the single ``now`` reference.
    """
    now_utc = _aware(now or core.now_utc())
    period = parse_range(range_key, start_date, end_date, now_utc)

    # Distinct alerts with a valid, non-future created_at for operational analytics.
    by_id: dict[str, A6Alert] = {}
    duplicates = 0
    future_excluded = 0
    invalid_created = 0
    for a in alerts:
        aid = getattr(a, "alert_id", None)
        if not aid:
            continue
        if aid in by_id:
            duplicates += 1
            continue
        created = _aware(getattr(a, "created_at", None))
        if created is None:
            invalid_created += 1
            continue
        if created > now_utc:
            future_excluded += 1
            continue
        by_id[aid] = a
    scope_alerts = list(by_id.values())
    period_alerts = [a for a in scope_alerts if period.contains(a.created_at)]
    prev_alerts = [a for a in scope_alerts if period.previous_contains(a.created_at)]

    event_times = load_linked_event_times(db, period_alerts + prev_alerts)

    mttd_metric, mttd_per = _mttd_metric(db, period_alerts, event_times, period, now_utc)
    mttr_metric, res_valid, res_invalid, res_missing, res_per = _mttr_metric(period_alerts, period, now_utc)
    ack_metric, ack_valid, ack_invalid, ack_missing, ack_per = _ack_metric(period_alerts, period, now_utc)
    fpr_metric, _fp = _fpr_metric(period_alerts, period, now_utc)
    esc_metric, _esc = _escalation_metric(period_alerts, period, now_utc)
    last24 = compute_last_24h(scope_alerts, len(scope_alerts), now_utc, period)
    metrics = {
        "mttd_hours": mttd_metric,
        "mttr_hours": mttr_metric,
        "avg_acknowledgement_hours": ack_metric,
        "false_positive_rate_proxy": fpr_metric,
        "escalation_rate": esc_metric,
        "alerts_last_24h": last24["metric"],
    }

    daily = _daily_volume(period, period_alerts, scope_alerts)
    lifecycle = _lifecycle(period_alerts)
    trigger_dist = _trigger_distribution(period_alerts)
    by_severity = _group_performance(period_alerts, lambda a: a.severity or "UNKNOWN", mttd_per, ack_per, res_per, fixed_keys=alerts_mod.SEVERITIES)
    by_rule = _group_performance(period_alerts, _trigger_rule, mttd_per, ack_per, res_per)
    heatmap = _heatmap(period_alerts, period)
    insights, insights_meta = _build_insights(period, period_alerts, prev_alerts, event_times, metrics, heatmap)

    data_quality = {
        "metrics": [{
            "key": m["key"], "status": m["status"], "unit": m["unit"],
            "valid_count": m["valid_count"], "invalid_count": m["invalid_count"], "missing_count": m["missing_count"],
            "eligible_count": m["eligible_count"], "coverage_pct": m["coverage_pct"],
            "numerator": m["numerator"], "denominator": m["denominator"],
        } for m in metrics.values()],
        "low_coverage_threshold_pct": LOW_COVERAGE_PCT,
        "notes": [
            "Missing, invalid or future-dated observations are excluded and never converted to zero; null means unavailable (NOT_AVAILABLE) or insufficient valid observations (INSUFFICIENT_DATA).",
            "False Positive Rate (Proxy) uses resolution_outcome NO_MATERIAL_IMPACT and is a proxy indicator, not a verified ground-truth false-positive label.",
            "MTTD requires Agent 5 source event timestamps (CorporateRiskEvent.event_time, read-only); only events belonging to the alert's own enterprise are used, and alerts without a linked same-enterprise event timestamp are reported as missing samples. Cross-enterprise linked event references are excluded and counted in mttd_hours.cross_enterprise_event_reference_count.",
            "All timestamps and daily/hourly buckets use UTC.",
        ],
        "timezone": "UTC",
    }

    return {
        "period": period.to_dict(),
        "calculated_at": core.iso(now_utc),
        "alerts_in_period": len(period_alerts),
        "alerts_in_scope": len(scope_alerts),
        "alerts_in_previous_period": len(prev_alerts) if period.comparison else None,
        "excluded": {
            "future_dated": future_excluded,
            "invalid_created_at": invalid_created,
            "duplicate_alert_ids": duplicates,
        },
        "empty": len(period_alerts) == 0,
        "metrics": metrics,
        "alerts_last_24h": {
            "count": last24["count"], "window_start": last24["window_start"], "window_end": last24["window_end"],
        },
        "lifecycle": lifecycle,
        "trigger_rule_distribution": trigger_dist,
        "daily_volume": daily,
        "performance": {
            "acknowledgement_distribution": _distribution(ack_valid),
            "resolution_distribution": _distribution(res_valid),
            "by_severity": by_severity,
            "by_trigger_rule": by_rule,
            "basis": "Durations are (acknowledged_at − created_at) and (resolved_at − created_at) in UTC hours for valid observations in the selected period; "
                     "invalid/negative durations and missing timestamps are excluded; averages are null when no valid observation exists in the group.",
        },
        "heatmap": heatmap,
        "insights": insights,
        "insights_meta": insights_meta,
        "data_quality": data_quality,
        "basis": "Operational metrics are computed on read from stored Agent 6 alert records for the selected UTC period (and read-only Agent 5 event times for MTTD). "
                 "This dashboard is an aggregation/observation layer only; it does not modify alerts, cases, impact assessments or Agent 5 data.",
    }
