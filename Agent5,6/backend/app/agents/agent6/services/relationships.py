"""Agent 6 — Module 01: Related-entity relationship network & exposure network (Wave 2A).

Concepts are independently rebuilt (REBUILD) on Agent 6's existing FastAPI/SQLAlchemy/JSON stack,
inspired by the OpenCTI CE entity-relationship / knowledge-graph traversal concepts reviewed in
``docs/agent6/open_source_research``. No OpenCTI code or dependency is copied.

Design rules:
- relationships are Agent 6 recorded rows (``a6_entity_relationships``), enterprise-scoped at the
  query boundary: a graph request only returns relationships connected to the requested enterprise;
- relationship association is not causation and does not imply risk transfer;
- confirmed and inferred relationship bases are stored and shown separately;
- exposure values come only from recorded Agent 6 facilities/risk snapshots; missing data is
  reported as unavailable, never invented;
- graph traversal is bounded (depth 1..4, max_nodes 1..100) and deterministic (sorted adjacency,
  breadth-first, shortest path).
"""
from __future__ import annotations

import logging
import uuid
from datetime import date, datetime, timezone
from typing import Any

from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.agents.agent6.models import A6CreditFacility, A6EntityRelationship
from app.agents.agent6.services import core

logger = logging.getLogger(__name__)

METHODOLOGY_RELATIONSHIP_GRAPH = "AGENT6_RELATIONSHIP_GRAPH_V1"
ACTIVE_RELATIONSHIP_INDEX_NAME = "uq_a6_entity_relationships_active"
ACTIVE_RELATIONSHIP_INDEX_SQL = (
    "CREATE UNIQUE INDEX IF NOT EXISTS uq_a6_entity_relationships_active "
    "ON a6_entity_relationships (source_entity_id, target_entity_id, relationship_type) "
    "WHERE status = 'ACTIVE'"
)

RELATIONSHIP_TYPES = [
    "PARENT_SUBSIDIARY",
    "SHAREHOLDER_INVESTEE",
    "DIRECTOR_COMPANY",
    "SUPPLIER_BUYER",
    "CUSTOMER_COMPANY",
    "GUARANTOR_BORROWER",
    "RELATED_PARTY",
    "BUSINESS_PARTNER",
    "CUSTOM",
]
DIRECTIONS = ["OUTBOUND", "BIDIRECTIONAL"]
RELATION_BASES = ["CONFIRMED", "INFERRED"]
CONFIDENCES = ["HIGH", "MEDIUM", "LOW", "UNKNOWN"]
STATUSES = ["ACTIVE", "INACTIVE"]

CONFIDENCE_WEIGHTS = {"HIGH": 1.0, "MEDIUM": 0.75, "LOW": 0.5, "UNKNOWN": 0.25}
CONFIDENCE_RANK = {"HIGH": 3, "MEDIUM": 2, "LOW": 1, "UNKNOWN": 0}
BASIS_WEIGHTS = {"CONFIRMED": 1.0, "INFERRED": 0.5}

MAX_DEPTH = 4
DEFAULT_DEPTH = 2
MAX_NODES = 100
DEFAULT_MAX_NODES = 50
MAX_EVIDENCE_REFS = 50

CAUSATION_NOTE = (
    "Relationship association is not causation. A recorded or inferred relationship between enterprises does not prove "
    "that risk has transferred or will transfer; no probability of transmission is modelled. Exposure and risk values "
    "are separate recorded/read-only facts and are never combined into a causal claim."
)


def _today() -> date:
    return datetime.now(timezone.utc).date()


def _clean_entity_id(value: Any, name: str = "entity_id") -> str:
    s = str(value or "").strip()
    if not s:
        raise ValueError(f"{name} is required")
    if len(s) > 120:
        raise ValueError(f"{name} must be at most 120 characters")
    return s


def _choice(value: Any, name: str, allowed: list[str]) -> str:
    s = str(value or "").strip().upper()
    if s not in allowed:
        raise ValueError(f"{name} must be one of {allowed}")
    return s


def _clean_refs(value: Any) -> list[str]:
    if value is None:
        return []
    if not isinstance(value, (list, tuple)):
        raise ValueError("evidence_refs must be a list of strings")
    out: list[str] = []
    seen: set[str] = set()
    for item in value:
        if item is None:
            continue
        s = str(item).strip()
        if not s:
            continue
        if len(s) > 200:
            raise ValueError("evidence_refs entries must be at most 200 characters")
        if s not in seen:
            seen.add(s)
            out.append(s)
    if len(out) > MAX_EVIDENCE_REFS:
        raise ValueError(f"evidence_refs must contain at most {MAX_EVIDENCE_REFS} entries")
    return out


def _parse_optional_date(value: Any, name: str) -> date | None:
    if value is None or value == "":
        return None
    try:
        return core.parse_date(value)
    except ValueError as exc:
        raise ValueError(f"{name}: {exc}") from exc


def effective_status(row: A6EntityRelationship, as_of: date | None = None) -> str:
    """Status of a relationship on ``as_of`` (default: today UTC)."""
    day = as_of or _today()
    if (row.status or "ACTIVE").upper() != "ACTIVE":
        return "INACTIVE"
    if row.valid_from is not None and day < row.valid_from:
        return "NOT_YET_VALID"
    if row.valid_until is not None and day > row.valid_until:
        return "EXPIRED"
    return "ACTIVE"


def relationship_dict(row: A6EntityRelationship, as_of: date | None = None) -> dict:
    conf = (row.confidence or "UNKNOWN").upper()
    basis = (row.relation_basis or "CONFIRMED").upper()
    return {
        "relationship_id": row.relationship_id,
        "source_entity_id": row.source_entity_id,
        "target_entity_id": row.target_entity_id,
        "relationship_type": row.relationship_type,
        "direction": row.direction,
        "relation_basis": row.relation_basis,
        "confidence": row.confidence,
        "confidence_weight": CONFIDENCE_WEIGHTS.get(conf, CONFIDENCE_WEIGHTS["UNKNOWN"]),
        "basis_weight": BASIS_WEIGHTS.get(basis, BASIS_WEIGHTS["CONFIRMED"]),
        "source_reference": row.source_reference,
        "evidence_refs": list(row.evidence_refs or []),
        "valid_from": core.iso(row.valid_from),
        "valid_until": core.iso(row.valid_until),
        "status": row.status,
        "effective_status": effective_status(row, as_of),
        "notes": row.notes,
        "data_nature": row.data_nature,
        "created_by": row.created_by,
        "created_at": core.iso(row.created_at),
        "updated_at": core.iso(row.updated_at),
    }


def _validate_payload(payload: dict, *, partial: bool = False, existing: A6EntityRelationship | None = None) -> dict:
    out: dict[str, Any] = {}
    if not partial or "relationship_type" in payload:
        out["relationship_type"] = _choice(payload.get("relationship_type"), "relationship_type", RELATIONSHIP_TYPES)
    if "direction" in payload or not partial:
        out["direction"] = _choice(payload.get("direction") or "OUTBOUND", "direction", DIRECTIONS)
    if "confidence" in payload or not partial:
        out["confidence"] = _choice(payload.get("confidence") or "UNKNOWN", "confidence", CONFIDENCES)
    if "status" in payload or not partial:
        out["status"] = _choice(payload.get("status") or "ACTIVE", "status", STATUSES)
    if "source_reference" in payload or not partial:
        ref = payload.get("source_reference")
        ref = str(ref).strip() if ref is not None and str(ref).strip() else None
        if ref and len(ref) > 4000:
            raise ValueError("source_reference must be at most 4000 characters")
        out["source_reference"] = ref
    if "evidence_refs" in payload or not partial:
        out["evidence_refs"] = _clean_refs(payload.get("evidence_refs"))
    if "notes" in payload or not partial:
        notes = payload.get("notes")
        notes = str(notes).strip() if notes is not None and str(notes).strip() else None
        if notes and len(notes) > 4000:
            raise ValueError("notes must be at most 4000 characters")
        out["notes"] = notes
    if "valid_from" in payload or not partial:
        out["valid_from"] = _parse_optional_date(payload.get("valid_from"), "valid_from")
    if "valid_until" in payload or not partial:
        out["valid_until"] = _parse_optional_date(payload.get("valid_until"), "valid_until")
    if "relation_basis" in payload or not partial:
        raw_basis = payload.get("relation_basis")
        if raw_basis:
            out["relation_basis"] = _choice(raw_basis, "relation_basis", RELATION_BASES)
        elif partial and existing is not None:
            out["relation_basis"] = existing.relation_basis
        else:
            ref = out.get("source_reference")
            refs = out.get("evidence_refs") or []
            out["relation_basis"] = "CONFIRMED" if (ref or refs) else "INFERRED"
    vf = out.get("valid_from") if "valid_from" in out else (existing.valid_from if existing else None)
    vu = out.get("valid_until") if "valid_until" in out else (existing.valid_until if existing else None)
    if vf is not None and vu is not None and vf > vu:
        raise ValueError("valid_from must not be after valid_until")
    if (out.get("relation_basis") == "CONFIRMED" or (existing and existing.relation_basis == "CONFIRMED" and "relation_basis" not in out)):
        # A confirmed relationship requires an explicit source/evidence reference; otherwise it is only inferred/unverified.
        ref = out.get("source_reference") if "source_reference" in out else (existing.source_reference if existing else None)
        refs = out.get("evidence_refs") if "evidence_refs" in out else (list(existing.evidence_refs or []) if existing else [])
        if not ref and not refs:
            raise ValueError("CONFIRMED relationships require source_reference or evidence_refs; use relation_basis=INFERRED when there is no source evidence")
    return out


def _ensure_not_duplicate(db: Session, source_entity_id: str, target_entity_id: str, relationship_type: str,
                          exclude_id: str | None = None) -> None:
    q = db.query(A6EntityRelationship).filter(
        A6EntityRelationship.source_entity_id == source_entity_id,
        A6EntityRelationship.target_entity_id == target_entity_id,
        A6EntityRelationship.relationship_type == relationship_type,
        A6EntityRelationship.status == "ACTIVE",
    )
    if exclude_id:
        q = q.filter(A6EntityRelationship.relationship_id != exclude_id)
    existing = q.first()
    if existing is not None:
        raise RuntimeError(f"relationship already exists: {existing.relationship_id} ({source_entity_id} -> {target_entity_id} {relationship_type})")


def ensure_relationship_active_unique_index(db: Session) -> dict:
    """Incremental, idempotent migration for existing SQLite deployments (Wave 2D-03 / SV-06).

    ``Base.metadata.create_all`` creates the partial unique index for NEW databases but does not add
    indexes/constraints to an existing ``a6_entity_relationships`` table. This helper is safe to call
    on every Module 01 relationship operation: it detects whether the index exists and, if missing,
    (1) deactivates newer duplicate ACTIVE rows deterministically (keeps the lowest id = oldest ACTIVE
    row per source/target/type; rows are preserved as INACTIVE with an explanatory note, never
    deleted; historical INACTIVE rows and reverse/BIDIRECTIONAL semantics are untouched), then
    (2) creates the SQLite partial unique index ``WHERE status = 'ACTIVE'``.

    The DDL is SQLite-specific (the project's database). New tables created from the ORM model get
    the same index via SQLAlchemy ``Index(..., sqlite_where=text("status = 'ACTIVE'"))``.
    """
    bind = db.get_bind()
    if bind.dialect.name != "sqlite":
        return {"applied": False, "deactivated_duplicates": 0, "index": ACTIVE_RELATIONSHIP_INDEX_NAME, "dialect": bind.dialect.name}
    inspector = inspect(bind)
    if not inspector.has_table("a6_entity_relationships"):
        return {"applied": False, "deactivated_duplicates": 0, "index": ACTIVE_RELATIONSHIP_INDEX_NAME}
    index_names = {ix.get("name") for ix in inspector.get_indexes("a6_entity_relationships")}
    if ACTIVE_RELATIONSHIP_INDEX_NAME in index_names:
        return {"applied": False, "deactivated_duplicates": 0, "index": ACTIVE_RELATIONSHIP_INDEX_NAME}
    dups = db.execute(text(
        "SELECT source_entity_id, target_entity_id, relationship_type, COUNT(*) AS n, MIN(id) AS keep_id "
        "FROM a6_entity_relationships WHERE status = 'ACTIVE' "
        "GROUP BY source_entity_id, target_entity_id, relationship_type HAVING COUNT(*) > 1"
    )).mappings().all()
    deactivated = 0
    now_iso = core.iso(core.now_utc())
    for dup in dups:
        note = (
            f"Deactivated as duplicate ACTIVE relationship during Wave 2D-03 unique-index migration; "
            f"canonical ACTIVE row kept: {dup['keep_id']} (id={dup['keep_id']})"
        )
        res = db.execute(text(
            "UPDATE a6_entity_relationships SET status = 'INACTIVE', "
            "notes = CASE WHEN notes IS NULL OR notes = '' THEN :note ELSE notes || ' | ' || :note END, "
            "updated_at = :now WHERE source_entity_id = :s AND target_entity_id = :t "
            "AND relationship_type = :ty AND status = 'ACTIVE' AND id != :keep"
        ), {"note": note, "now": now_iso, "s": dup["source_entity_id"], "t": dup["target_entity_id"],
            "ty": dup["relationship_type"], "keep": dup["keep_id"]})
        deactivated += int(res.rowcount or 0)
    if deactivated:
        db.commit()
        logger.warning("relationship active-unique migration deactivated %s duplicate ACTIVE relationship row(s)", deactivated)
    db.execute(text(ACTIVE_RELATIONSHIP_INDEX_SQL))
    db.commit()
    # Refresh any previously loaded identity-map rows so callers see migrated statuses.
    db.expire_all()
    logger.info("created missing partial unique index %s on a6_entity_relationships", ACTIVE_RELATIONSHIP_INDEX_NAME)
    return {"applied": True, "deactivated_duplicates": deactivated, "index": ACTIVE_RELATIONSHIP_INDEX_NAME}


def create_relationship(db: Session, entity_id: str, payload: dict, actor: str | None = None) -> dict:
    source = _clean_entity_id(entity_id)
    target = _clean_entity_id(payload.get("target_entity_id"), "target_entity_id")
    if target == source:
        raise ValueError("source and target entity must be different")
    fields = _validate_payload(payload or {}, partial=False)
    ensure_relationship_active_unique_index(db)
    _ensure_not_duplicate(db, source, target, fields["relationship_type"])
    nature = "HYPOTHETICAL" if "HYPOTHETICAL" in (core.data_nature(source), core.data_nature(target)) else "RECORDED"
    now = core.now_utc()
    row = A6EntityRelationship(
        relationship_id="a6rel-" + uuid.uuid4().hex[:10],
        source_entity_id=source,
        target_entity_id=target,
        relationship_type=fields["relationship_type"],
        direction=fields["direction"],
        relation_basis=fields["relation_basis"],
        confidence=fields["confidence"],
        source_reference=fields["source_reference"],
        evidence_refs=fields["evidence_refs"],
        valid_from=fields["valid_from"],
        valid_until=fields["valid_until"],
        status=fields["status"],
        notes=fields["notes"],
        data_nature=nature,
        created_by=(str(actor).strip() if actor is not None and str(actor).strip() else None),
        created_at=now,
        updated_at=now,
    )
    try:
        db.add(row)
        db.commit()
        db.refresh(row)
    except IntegrityError as exc:
        db.rollback()
        # DB-level partial unique index race (or duplicate relationship_id): safe 409 via RuntimeError.
        raise RuntimeError(f"relationship already exists: active {fields['relationship_type']} relationship {source} -> {target} conflicts with an existing record") from exc
    return relationship_dict(row)


def get_relationship_row(db: Session, relationship_id: str) -> A6EntityRelationship:
    row = db.query(A6EntityRelationship).filter(A6EntityRelationship.relationship_id == relationship_id).first()
    if row is None:
        raise LookupError(f"entity relationship not found: {relationship_id}")
    return row


def update_relationship(db: Session, relationship_id: str, payload: dict) -> dict:
    ensure_relationship_active_unique_index(db)
    row = get_relationship_row(db, relationship_id)
    data = payload or {}
    target = row.target_entity_id
    if "target_entity_id" in data and data["target_entity_id"] is not None:
        target = _clean_entity_id(data["target_entity_id"], "target_entity_id")
        if target == row.source_entity_id:
            raise ValueError("source and target entity must be different")
    fields = _validate_payload(data, partial=True, existing=row)
    rel_type = fields.get("relationship_type", row.relationship_type)
    if target != row.target_entity_id or rel_type != row.relationship_type:
        _ensure_not_duplicate(db, row.source_entity_id, target, rel_type, exclude_id=row.relationship_id)
    row.target_entity_id = target
    for key, value in fields.items():
        setattr(row, key, value)
    row.updated_at = core.now_utc()
    source_id = row.source_entity_id
    try:
        db.commit()
        db.refresh(row)
    except IntegrityError as exc:
        db.rollback()
        raise RuntimeError(f"relationship update conflicts with an existing active relationship ({source_id} -> {target} {rel_type})") from exc
    return relationship_dict(row)


def delete_relationship(db: Session, relationship_id: str) -> bool:
    row = db.query(A6EntityRelationship).filter(A6EntityRelationship.relationship_id == relationship_id).first()
    if row is None:
        return False
    db.delete(row)
    db.commit()
    return True


def list_relationships(db: Session, entity_id: str, as_of: date | None = None) -> dict:
    eid = _clean_entity_id(entity_id)
    ensure_relationship_active_unique_index(db)
    rows = (
        db.query(A6EntityRelationship)
        .filter((A6EntityRelationship.source_entity_id == eid) | (A6EntityRelationship.target_entity_id == eid))
        .order_by(A6EntityRelationship.id.desc()).all()
    )
    items = []
    for r in rows:
        d = relationship_dict(r, as_of)
        d["counterparty_entity_id"] = r.target_entity_id if r.source_entity_id == eid else r.source_entity_id
        d["connection_direction"] = "OUTBOUND" if r.source_entity_id == eid else "INBOUND"
        items.append(d)
    return {
        "entity_id": eid,
        "items": items,
        "total": len(items),
        "relationship_types": RELATIONSHIP_TYPES,
        "directions": DIRECTIONS,
        "relation_bases": RELATION_BASES,
        "confidences": CONFIDENCES,
        "statuses": STATUSES,
        "confidence_weights": CONFIDENCE_WEIGHTS,
        "basis_weights": BASIS_WEIGHTS,
        "as_of": core.iso(as_of or _today()),
        "basis": "Agent 6 recorded enterprise relationships where the requested enterprise is source or target; other enterprises' unrelated relationships are not returned.",
    }


def _parse_filters(types: Any, bases: Any, min_confidence: Any) -> tuple[set[str] | None, set[str] | None, str | None]:
    type_set: set[str] | None = None
    if types:
        if isinstance(types, str):
            raw = [x.strip() for x in types.split(",") if x.strip()]
        elif isinstance(types, (list, tuple)):
            raw = [str(x).strip() for x in types if str(x).strip()]
        else:
            raise ValueError("types must be a comma-separated string or list")
        type_set = {_choice(x, "relationship_type", RELATIONSHIP_TYPES) for x in raw}
    basis_set: set[str] | None = None
    if bases:
        if isinstance(bases, str):
            raw_b = [x.strip() for x in bases.split(",") if x.strip()]
        elif isinstance(bases, (list, tuple)):
            raw_b = [str(x).strip() for x in bases if str(x).strip()]
        else:
            raise ValueError("basis must be a comma-separated string or list")
        basis_set = {_choice(x, "relation_basis", RELATION_BASES) for x in raw_b}
    min_conf = _choice(min_confidence, "min_confidence", CONFIDENCES) if min_confidence else None
    return type_set, basis_set, min_conf


def _filter_edges(db: Session, as_of: date, type_set: set[str] | None, basis_set: set[str] | None,
                  min_conf: str | None) -> list[A6EntityRelationship]:
    q = db.query(A6EntityRelationship).order_by(A6EntityRelationship.id.asc())
    rows = q.all()
    out: list[A6EntityRelationship] = []
    for r in rows:
        if effective_status(r, as_of) != "ACTIVE":
            continue
        if type_set and r.relationship_type not in type_set:
            continue
        if basis_set and r.relation_basis not in basis_set:
            continue
        if min_conf and CONFIDENCE_RANK.get(r.confidence, 0) < CONFIDENCE_RANK[min_conf]:
            continue
        out.append(r)
    return out


def entity_exposure_summary(db: Session, entity_id: str) -> dict:
    """Recorded exposure summary from active Agent 6 credit facilities (never invented)."""
    facilities = (
        db.query(A6CreditFacility)
        .filter(A6CreditFacility.entity_id == entity_id)
        .order_by(A6CreditFacility.id.asc()).all()
    )
    active = [f for f in facilities if (f.status or "ACTIVE").upper() == "ACTIVE"]
    currencies = sorted({(f.currency or "USD").upper() for f in active})
    by_currency: dict[str, dict] = {}
    for cur in currencies:
        fs = [f for f in active if (f.currency or "USD").upper() == cur]
        outs = [float(f.outstanding_amount) for f in fs if f.outstanding_amount is not None]
        lims = [float(f.limit_amount) for f in fs if f.limit_amount is not None]
        undrawns = [float(f.limit_amount) - float(f.outstanding_amount) for f in fs
                    if f.limit_amount is not None and f.outstanding_amount is not None]
        by_currency[cur] = {
            "currency": cur,
            "facilities": len(fs),
            "outstanding": round(sum(outs), 2) if outs else None,
            "credit_limit": round(sum(lims), 2) if lims else None,
            "undrawn": round(sum(undrawns), 2) if undrawns else None,
            "outstanding_partial": any(f.outstanding_amount is None for f in fs),
            "credit_limit_partial": any(f.limit_amount is None for f in fs),
        }
    multi = len(currencies) > 1
    single = by_currency[currencies[0]] if len(currencies) == 1 else None

    def top(field: str):
        return None if multi or single is None else single[field]

    missing: list[str] = []
    if not active:
        missing.append("No active credit facility is recorded — recorded exposure is unavailable.")
    elif any(f.outstanding_amount is None for f in active):
        missing.append("Some active facilities have no recorded outstanding amount — exposure sums are partial.")
    if multi:
        missing.append(f"Facilities are recorded in multiple currencies ({', '.join(currencies)}); amounts are not summed without FX rates.")
    return {
        "basis": "RECORDED_FACILITY_DATA" if active else "NOT_RECORDED",
        "currencies": currencies,
        "multi_currency": multi,
        "actual_outstanding_exposure": top("outstanding"),
        "total_credit_limit": top("credit_limit"),
        "total_undrawn": top("undrawn"),
        "by_currency": by_currency,
        "outstanding_partial": any(v["outstanding_partial"] for v in by_currency.values()) if by_currency else False,
        "has_recorded_exposure": any((v["outstanding"] or 0) > 0 for v in by_currency.values()),
        "missing": missing,
    }


def entity_risk_summary(db: Session, entity_id: str) -> dict:
    """Read-only latest Agent 5 risk snapshot for a node (never recalculated)."""
    snap = core.latest_snapshot(db, entity_id)
    if snap is None:
        return {
            "available": False, "snapshot_id": None, "risk_score": None, "risk_level": None,
            "dimension_scores": {}, "created_at": None,
            "note": "No Agent 5 assessment snapshot exists for this enterprise.",
        }
    return {
        "available": True,
        "snapshot_id": snap.snapshot_id,
        "risk_score": snap.risk_score,
        "risk_level": snap.risk_level,
        "dimension_scores": dict(snap.dimension_scores_snapshot or {}),
        "created_at": core.iso(snap.created_at),
        "note": "Agent 5 assessment snapshot — read-only authoritative corporate risk result.",
    }


def _parse_graph_options(depth: Any, max_nodes: Any, as_of: Any, types: Any, bases: Any, min_confidence: Any) -> dict:
    if isinstance(depth, bool) or not isinstance(depth, int) or depth < 1 or depth > MAX_DEPTH:
        raise ValueError(f"depth must be an integer between 1 and {MAX_DEPTH}")
    if isinstance(max_nodes, bool) or not isinstance(max_nodes, int) or max_nodes < 1 or max_nodes > MAX_NODES:
        raise ValueError(f"max_nodes must be an integer between 1 and {MAX_NODES}")
    as_of_date = _parse_optional_date(as_of, "as_of") or _today()
    type_set, basis_set, min_conf = _parse_filters(types, bases, min_confidence)
    return {"depth": depth, "max_nodes": max_nodes, "as_of": as_of_date, "type_set": type_set,
            "basis_set": basis_set, "min_conf": min_conf}


def build_relationship_graph(db: Session, entity_id: str, *, depth: int = DEFAULT_DEPTH, types: Any = None,
                             bases: Any = None, min_confidence: str | None = None, as_of: Any = None,
                             max_nodes: int = DEFAULT_MAX_NODES) -> dict:
    """Bounded deterministic relationship graph rooted at ``entity_id``.

    Traversal follows recorded relationships in either direction (the stored direction is semantic and
    reported per edge as traversal_direction). Only relationships connected to the requested enterprise
    within ``depth`` hops are returned; other enterprises' unrelated edges are never included.
    """
    origin = _clean_entity_id(entity_id)
    opts = _parse_graph_options(depth, max_nodes, as_of, types, bases, min_confidence)
    as_of_date: date = opts["as_of"]
    depth = opts["depth"]
    max_nodes = opts["max_nodes"]
    edges = _filter_edges(db, as_of_date, opts["type_set"], opts["basis_set"], opts["min_conf"])

    adj: dict[str, list[tuple[A6EntityRelationship, str, str]]] = {}
    for e in edges:
        adj.setdefault(e.source_entity_id, []).append((e, "FORWARD", e.target_entity_id))
        adj.setdefault(e.target_entity_id, []).append((e, "REVERSE", e.source_entity_id))

    # Deterministic BFS (adjacency order follows relationship id ascending from _filter_edges).
    node_depth: dict[str, int] = {origin: 0}
    parent: dict[str, tuple[str, A6EntityRelationship, str] | None] = {origin: None}
    tree_edge_ids: set[str] = set()
    queue: list[str] = [origin]
    truncated = False
    while queue:
        cur = queue.pop(0)
        cur_depth = node_depth[cur]
        if cur_depth >= depth:
            continue
        for edge, direction_used, other in adj.get(cur, []):
            if other in node_depth:
                continue
            if len(node_depth) >= max_nodes:
                truncated = True
                continue
            node_depth[other] = cur_depth + 1
            parent_other = (cur, edge, direction_used)
            parent[other] = parent_other
            tree_edge_ids.add(edge.relationship_id)
            queue.append(other)
    if truncated:
        # Deterministic truncation: keep the first max_nodes nodes discovered in BFS order.
        pass

    node_ids = set(node_depth.keys())
    included_edges = [e for e in edges if e.source_entity_id in node_ids and e.target_entity_id in node_ids]

    def path_for(eid: str) -> dict:
        chain: list[tuple[A6EntityRelationship, str, str]] = []
        cur = eid
        while parent.get(cur) is not None:
            prev, edge, direction_used = parent[cur]  # type: ignore[misc]
            chain.append((edge, direction_used, cur))
            cur = prev
        chain.reverse()
        confs = [e.confidence for e, _, _ in chain]
        bases = [e.relation_basis for e, _, _ in chain]
        min_conf = min(confs, key=lambda c: CONFIDENCE_WEIGHTS.get(c, 0.25)) if confs else None
        min_basis = "INFERRED" if "INFERRED" in bases else ("CONFIRMED" if bases else None)
        path_weight = (CONFIDENCE_WEIGHTS.get(min_conf, 0.25) * BASIS_WEIGHTS.get(min_basis, 1.0)) if (min_conf and min_basis) else (1.0 if eid == origin else None)
        return {
            "entity_ids": [origin] + [n for _, _, n in chain],
            "edge_ids": [e.relationship_id for e, _, _ in chain],
            "steps": [
                {
                    "from_entity_id": origin if idx == 0 else chain[idx - 1][2],
                    "to_entity_id": n,
                    "relationship_id": e.relationship_id,
                    "relationship_type": e.relationship_type,
                    "relation_basis": e.relation_basis,
                    "confidence": e.confidence,
                    "direction": e.direction,
                    "traversal_direction": direction_used,
                }
                for idx, (e, direction_used, n) in enumerate(chain)
            ],
            "relationship_types": [e.relationship_type for e, _, _ in chain],
            "relation_bases": bases,
            "confidences": confs,
            "min_confidence": min_conf,
            "min_relation_basis": min_basis,
            "path_weight": round(path_weight, 4) if path_weight is not None else None,
        }

    nodes: list[dict] = []
    label_cache: dict[str, str] = {}
    for eid in sorted(node_ids, key=lambda x: (node_depth[x], x)):
        label_cache[eid] = core.entity_label(db, eid)
        d = node_depth[eid]
        nodes.append({
            "entity_id": eid,
            "entity_label": label_cache[eid],
            "depth": d,
            "role": "ORIGIN" if d == 0 else "DIRECT" if d == 1 else "INDIRECT",
            "data_nature": core.data_nature(eid),
            "recorded_exposure": entity_exposure_summary(db, eid),
            "agent5_risk": entity_risk_summary(db, eid),
            "path": path_for(eid),
        })

    edge_items: list[dict] = []
    for e in included_edges:
        s_depth = node_depth.get(e.source_entity_id, 0)
        t_depth = node_depth.get(e.target_entity_id, 0)
        edge_items.append({
            "edge_id": e.relationship_id,
            "relationship_id": e.relationship_id,
            "source_entity_id": e.source_entity_id,
            "target_entity_id": e.target_entity_id,
            "relationship_type": e.relationship_type,
            "direction": e.direction,
            "relation_basis": e.relation_basis,
            "confidence": e.confidence,
            "confidence_weight": CONFIDENCE_WEIGHTS.get(e.confidence, CONFIDENCE_WEIGHTS["UNKNOWN"]),
            "basis_weight": BASIS_WEIGHTS.get(e.relation_basis, BASIS_WEIGHTS["CONFIRMED"]),
            "source_reference": e.source_reference,
            "evidence_refs": list(e.evidence_refs or []),
            "valid_from": core.iso(e.valid_from),
            "valid_until": core.iso(e.valid_until),
            "status": e.status,
            "effective_status": effective_status(e, as_of_date),
            "depth": max(s_depth, t_depth),
            "in_bfs_tree": e.relationship_id in tree_edge_ids,
            "traversal_direction": "BIDIRECTIONAL" if e.direction == "BIDIRECTIONAL" else (
                "FORWARD" if s_depth <= t_depth else "REVERSE"
            ),
            "notes": e.notes,
        })

    return {
        "entity_id": origin,
        "as_of": core.iso(as_of_date),
        "methodology_version": METHODOLOGY_RELATIONSHIP_GRAPH,
        "depth": depth,
        "max_nodes": max_nodes,
        "truncated": truncated,
        "node_count": len(nodes),
        "edge_count": len(edge_items),
        "nodes": nodes,
        "edges": edge_items,
        "filters": {
            "depth": depth,
            "max_nodes": max_nodes,
            "types": sorted(opts["type_set"]) if opts["type_set"] else [],
            "bases": sorted(opts["basis_set"]) if opts["basis_set"] else [],
            "min_confidence": opts["min_conf"],
            "as_of": core.iso(as_of_date),
        },
        "relationship_types": RELATIONSHIP_TYPES,
        "directions": DIRECTIONS,
        "relation_bases": RELATION_BASES,
        "confidences": CONFIDENCES,
        "confidence_weights": CONFIDENCE_WEIGHTS,
        "basis_weights": BASIS_WEIGHTS,
        "causation_note": CAUSATION_NOTE,
        "basis": "Graph nodes are the requested enterprise and enterprises reachable through Agent 6 recorded relationships within the selected depth/type/basis/confidence/as_of filters; edges come only from persisted a6_entity_relationships rows connected to this network. Traversal follows recorded relationships in both directions (stored direction is semantic and reported per edge). No relationship is inferred by this graph query; CONFIRMED vs INFERRED reflects the recorded relation_basis. Relationship association is not causation, and recorded/read-only risk values are not propagated along edges.",
    }


def build_exposure_network(db: Session, entity_id: str, *, depth: int = DEFAULT_DEPTH, types: Any = None,
                           bases: Any = None, min_confidence: str | None = None, as_of: Any = None,
                           max_nodes: int = DEFAULT_MAX_NODES) -> dict:
    """Exposure network layered on the Module 01 relationship graph.

    Direct exposure objects = depth-1 enterprises; indirect = depth >= 2. Exposure values are recorded
    facility data only; risk values are read-only Agent 5 snapshot values; no value is propagated or summed
    across currencies without FX rates, and no causal transmission is modelled.
    """
    graph = build_relationship_graph(db, entity_id, depth=depth, types=types, bases=bases,
                                     min_confidence=min_confidence, as_of=as_of, max_nodes=max_nodes)
    nodes = graph["nodes"]
    edges = graph["edges"]
    origin_node = next(n for n in nodes if n["depth"] == 0)

    def exposure_row(n: dict) -> dict:
        exp = n["recorded_exposure"]
        risk = n["agent5_risk"]
        path = n["path"]
        return {
            "entity_id": n["entity_id"],
            "entity_label": n["entity_label"],
            "depth": n["depth"],
            "role": n["role"],
            "data_nature": n["data_nature"],
            "path": path,
            "relationship_types_on_path": path["relationship_types"],
            "relation_bases_on_path": path["relation_bases"],
            "confidences_on_path": path["confidences"],
            "min_confidence_on_path": path["min_confidence"],
            "min_relation_basis_on_path": path["min_relation_basis"],
            "path_weight": path["path_weight"],
            "exposure_source": exp["basis"],
            "exposures_by_currency": [
                {
                    "currency": cur,
                    "outstanding": slot["outstanding"],
                    "credit_limit": slot["credit_limit"],
                    "undrawn": slot["undrawn"],
                    "outstanding_partial": slot["outstanding_partial"],
                    "credit_limit_partial": slot["credit_limit_partial"],
                }
                for cur, slot in exp["by_currency"].items()
            ],
            "currencies": exp["currencies"],
            "multi_currency": exp["multi_currency"],
            "actual_outstanding_exposure": exp["actual_outstanding_exposure"],
            "total_credit_limit": exp["total_credit_limit"],
            "total_undrawn": exp["total_undrawn"],
            "confidence_note": "Recorded relationship confidence and relation basis are annotations, not probabilities; path_weight is DERIVED as minimum confidence weight × minimum basis weight along the path (CONFIRMED 1.0 / INFERRED 0.5).",
            "agent5_risk_available": risk["available"],
            "agent5_snapshot_id": risk["snapshot_id"],
            "agent5_risk_score": risk["risk_score"],
            "agent5_risk_level": risk["risk_level"],
            "agent5_risk_created_at": risk["created_at"],
            "missing": exp["missing"] + ([] if risk["available"] else [risk["note"]]),
        }

    direct = [exposure_row(n) for n in nodes if n["depth"] == 1]
    indirect = [exposure_row(n) for n in nodes if n["depth"] >= 2]
    all_rows = [exposure_row(origin_node)] + direct + indirect

    # Concentration by currency across the network's recorded outstanding exposure (origin + related nodes).
    currencies: set[str] = set()
    for n in nodes:
        currencies.update((n["recorded_exposure"].get("currencies") or []))
    concentration: list[dict] = []
    direct_indirect: list[dict] = []
    for cur in sorted(currencies):
        per_node = []
        for n in nodes:
            slot = (n["recorded_exposure"].get("by_currency") or {}).get(cur)
            if slot is not None and slot.get("outstanding") is not None:
                per_node.append((n["entity_id"], float(slot["outstanding"]), n["depth"]))
        total = round(sum(v for _, v, _ in per_node), 2)
        if total > 0:
            shares = sorted([(eid, v, d) for eid, v, d in per_node], key=lambda x: (-x[1], x[0]))
            concentration.append({
                "currency": cur,
                "total_recorded_outstanding": total,
                "nodes_with_recorded_outstanding": len(per_node),
                "nodes_missing_outstanding": sum(
                    1 for n in nodes
                    if (n["recorded_exposure"].get("by_currency") or {}).get(cur, {}).get("outstanding") is None
                ),
                "top_nodes": [
                    {"entity_id": eid, "outstanding": round(v, 2), "share": round(v / total, 4), "depth": d}
                    for eid, v, d in shares[:10]
                ],
                "hhi": round(sum((v / total) ** 2 for _, v, _ in shares), 4),
                "basis": "DERIVED: share of recorded active-facility outstanding_amount per network node for this currency; HHI = Σ share² (0–1). Missing outstanding values are excluded and counted, never replaced by zero.",
            })
        direct_out = [v for eid, v, d in per_node if d == 1]
        indirect_out = [v for eid, v, d in per_node if d >= 2]
        related_total = sum(direct_out) + sum(indirect_out)
        direct_indirect.append({
            "currency": cur,
            "direct_recorded_outstanding": round(sum(direct_out), 2) if direct_out else None,
            "indirect_recorded_outstanding": round(sum(indirect_out), 2) if indirect_out else None,
            "direct_share": round(sum(direct_out) / related_total, 4) if related_total > 0 and direct_out else None,
            "indirect_share": round(sum(indirect_out) / related_total, 4) if related_total > 0 and indirect_out else None,
            "direct_nodes": len(direct_out),
            "indirect_nodes": len(indirect_out),
            "basis": "DERIVED from recorded active-facility outstanding_amount of direct (depth 1) and indirect (depth >= 2) network nodes in this currency; origin excluded from the direct/indirect split and shares are of related recorded outstanding exposure. Missing data excluded, not zero-filled.",
        })

    risk_nodes = [
        {
            "entity_id": r["entity_id"], "entity_label": r["entity_label"], "depth": r["depth"],
            "role": r["role"], "agent5_risk_score": r["agent5_risk_score"], "agent5_risk_level": r["agent5_risk_level"],
            "agent5_snapshot_id": r["agent5_snapshot_id"], "agent5_risk_created_at": r["agent5_risk_created_at"],
            "path_entity_ids": r["path"]["entity_ids"], "relationship_types_on_path": r["relationship_types_on_path"],
            "relation_bases_on_path": r["relation_bases_on_path"],
        }
        for r in all_rows if r["agent5_risk_available"]
    ]
    risk_nodes.sort(key=lambda x: (-(float(x["agent5_risk_score"]) if x["agent5_risk_score"] is not None else -1.0), x["entity_id"]))

    confirmed_edges = sum(1 for e in edges if e["relation_basis"] == "CONFIRMED")
    inferred_edges = sum(1 for e in edges if e["relation_basis"] == "INFERRED")
    gaps: list[str] = []
    if not direct and not indirect:
        gaps.append("No recorded relationships connect this enterprise to another enterprise within the selected filters/depth; the exposure network contains only the origin enterprise.")
    if any(not r["agent5_risk_available"] for r in all_rows):
        gaps.append("Some network enterprises have no Agent 5 assessment snapshot — their risk values are reported as unavailable.")
    if any(r["exposure_source"] == "NOT_RECORDED" for r in all_rows):
        gaps.append("Some network enterprises have no active recorded credit facility — their recorded exposure is unavailable.")

    return {
        "entity_id": graph["entity_id"],
        "entity_label": origin_node["entity_label"],
        "as_of": graph["as_of"],
        "methodology_version": METHODOLOGY_RELATIONSHIP_GRAPH,
        "filters": graph["filters"],
        "depth": graph["depth"],
        "max_nodes": graph["max_nodes"],
        "truncated": graph["truncated"],
        "node_count": graph["node_count"],
        "edge_count": graph["edge_count"],
        "origin": exposure_row(origin_node),
        "direct_exposure": direct,
        "indirect_exposure": indirect,
        "nodes": all_rows,
        "exposure_paths": [
            {
                "entity_id": r["entity_id"], "depth": r["depth"], "role": r["role"],
                "path_entity_ids": r["path"]["entity_ids"], "edge_ids": r["path"]["edge_ids"],
                "steps": r["path"]["steps"], "relationship_types": r["relationship_types_on_path"],
                "relation_bases": r["relation_bases_on_path"], "confidences": r["confidences_on_path"],
                "min_confidence": r["min_confidence_on_path"], "min_relation_basis": r["min_relation_basis_on_path"],
                "path_weight": r["path_weight"],
            }
            for r in all_rows
        ],
        "risk_nodes": risk_nodes,
        "concentration": concentration,
        "direct_indirect": direct_indirect,
        "confirmed_edge_count": confirmed_edges,
        "inferred_edge_count": inferred_edges,
        "edges": edges,
        "gaps": gaps,
        "causation_note": CAUSATION_NOTE,
        "basis": "Exposure network = Module 01 relationship graph + recorded active-facility exposure (Agent 6) + read-only Agent 5 risk snapshots. Direct exposure objects are depth-1 enterprises; indirect are depth >= 2. No exposure or risk value is propagated along relationships, no FX conversion is performed, and relationship association is not causation.",
    }
