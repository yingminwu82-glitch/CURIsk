"""Agent 6 — Wave 2A Module 01 tests: related-entity relationship network & exposure network."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from app.agents.agent5.services.dimensions import DIMENSION_KEYS

W_EQUAL = {k: 1 / 6 for k in DIMENSION_KEYS}


def dims(**kw):
    out = {k: None for k in DIMENSION_KEYS}
    out.update(kw)
    return out


def _event(client, event_id, entity_id, event_type="lawsuit", dimension_id=None, event_time="2026-12-10T09:00:00Z"):
    body = {"event_id": event_id, "entity_id": entity_id, "event_type": event_type, "event_time": event_time,
            "description": f"[TEST] {event_type} for {entity_id}", "evidence_ids": []}
    if dimension_id:
        body["dimension_id"] = dimension_id
    r = client.post("/api/corporate/events", json=[body])
    assert r.status_code == 200, r.text


def _evidence(client, evidence_id, event_id):
    body = {"evidence_id": evidence_id, "event_id": event_id, "source_url": f"https://hypothetical.example/{evidence_id}",
            "verification_status": "verified", "source_reliability": 0.8, "published_at": "2026-12-10T10:00:00Z",
            "verified_at": "2026-12-10T12:00:00Z", "verification_notes": "source=Wire A; independent_sources=Wire A,Wire B; reprint=False"}
    r = client.post("/api/corporate/evidence", json=[body])
    assert r.status_code == 200, r.text


def _assess(client, entity_id, d):
    r = client.post(f"/api/corporate/entities/{entity_id}/assess", json={"weights": W_EQUAL, "dimension_scores": d})
    assert r.status_code == 200, r.text
    return r.json()


def _facility(client, entity_id, **kw):
    body = {"facility_type": "TERM_LOAN", "status": "ACTIVE", "currency": "USD", "limit_amount": 1500.0,
            "outstanding_amount": 1000.0, "maturity_date": (datetime.now(timezone.utc).date() + timedelta(days=90)).isoformat()}
    body.update(kw)
    r = client.post(f"/api/agent6/entities/{entity_id}/facilities", json=body)
    assert r.status_code == 201, r.text
    return r.json()


def _setup_entities(client):
    for eid, fin, legal in (("E-NET-ROOT", 80.0, 60.0), ("E-NET-CHILD", 55.0, 35.0),
                            ("E-NET-GRAND", 45.0, 25.0), ("E-NET-OTHER", 30.0, 20.0)):
        _event(client, f"ev-{eid}", eid, "lawsuit", "legal_regulatory_risk")
        _evidence(client, f"evd-{eid}", f"ev-{eid}")
        _assess(client, eid, dims(financial_risk=fin, legal_regulatory_risk=legal, reputation_risk=40.0))
    _facility(client, "E-NET-ROOT", outstanding_amount=1000.0, limit_amount=1500.0)
    _facility(client, "E-NET-CHILD", outstanding_amount=500.0, limit_amount=700.0)
    _facility(client, "E-NET-GRAND", outstanding_amount=200.0, limit_amount=300.0)
    _facility(client, "E-NET-OTHER", outstanding_amount=900.0, limit_amount=1000.0)


def _rel(client, entity_id, **kw):
    body = {"target_entity_id": "E-NET-CHILD", "relationship_type": "PARENT_SUBSIDIARY", "confidence": "HIGH",
            "source_reference": "Registry filing 2025-001", "valid_from": "2025-01-01", **kw}
    return client.post(f"/api/agent6/entities/{entity_id}/relationships", json=body)


def _setup_network(client):
    _setup_entities(client)
    r1 = _rel(client, "E-NET-ROOT", target_entity_id="E-NET-CHILD", relationship_type="PARENT_SUBSIDIARY",
              direction="OUTBOUND", relation_basis="CONFIRMED", confidence="HIGH", source_reference="Registry filing 2025-001",
              evidence_refs=["evd-E-NET-ROOT"], valid_from="2025-01-01")
    assert r1.status_code == 201, r1.text
    r2 = _rel(client, "E-NET-CHILD", target_entity_id="E-NET-GRAND", relationship_type="SUPPLIER_BUYER",
              direction="BIDIRECTIONAL", relation_basis="INFERRED", confidence="MEDIUM", source_reference=None,
              evidence_refs=["evd-E-NET-CHILD"], valid_from="2025-01-01")
    assert r2.status_code == 201, r2.text
    r3 = _rel(client, "E-NET-OTHER", target_entity_id="E-NET-OTHER-X", relationship_type="RELATED_PARTY",
              relation_basis="CONFIRMED", confidence="HIGH", source_reference="Other filing")
    assert r3.status_code == 201, r3.text
    return r1.json(), r2.json(), r3.json()


def test_relationship_crud_validation_and_defaults(client):
    _setup_entities(client)
    # No relation_basis and no evidence -> defaults to INFERRED (never treat unverified as confirmed).
    inferred = _rel(client, "E-NET-ROOT", relation_basis=None, source_reference=None, evidence_refs=[])
    assert inferred.status_code == 201, inferred.text
    row = inferred.json()
    assert row["relation_basis"] == "INFERRED" and row["effective_status"] == "ACTIVE"
    assert row["source_entity_id"] == "E-NET-ROOT" and row["target_entity_id"] == "E-NET-CHILD"
    assert row["confidence"] == "HIGH" and row["confidence_weight"] == 1.0 and row["basis_weight"] == 0.5
    # Duplicate active relationship -> 409.
    dup = _rel(client, "E-NET-ROOT", relation_basis="INFERRED", source_reference=None, evidence_refs=[])
    assert dup.status_code == 409
    # Explicit CONFIRMED without any source reference/evidence -> 422.
    bad_confirmed = _rel(client, "E-NET-ROOT", target_entity_id="E-NET-GRAND", relation_basis="CONFIRMED",
                         source_reference=None, evidence_refs=[])
    assert bad_confirmed.status_code == 422
    # Validation errors.
    assert _rel(client, "E-NET-ROOT", target_entity_id="E-NET-ROOT").status_code == 422
    assert _rel(client, "E-NET-ROOT", relationship_type="BOGUS").status_code == 422
    assert _rel(client, "E-NET-ROOT", confidence="BOGUS").status_code == 422
    assert _rel(client, "E-NET-ROOT", valid_from="2025-05-01", valid_until="2025-01-01").status_code == 422
    # Patch: switch to CONFIRMED requires source reference; with reference succeeds.
    rid = row["relationship_id"]
    assert client.patch(f"/api/agent6/relationships/{rid}", json={"relation_basis": "CONFIRMED"}).status_code == 422
    patched = client.patch(f"/api/agent6/relationships/{rid}",
                           json={"relation_basis": "CONFIRMED", "source_reference": "Audited annual report",
                                 "confidence": "MEDIUM", "valid_until": "2030-12-31"})
    assert patched.status_code == 200, patched.text
    pj = patched.json()
    assert pj["relation_basis"] == "CONFIRMED" and pj["confidence"] == "MEDIUM" and pj["valid_until"] == "2030-12-31"
    # List + delete.
    listed = client.get("/api/agent6/entities/E-NET-ROOT/relationships")
    assert listed.status_code == 200 and listed.json()["total"] == 1
    assert listed.json()["items"][0]["counterparty_entity_id"] == "E-NET-CHILD"
    assert client.delete(f"/api/agent6/relationships/{rid}").status_code == 200
    assert client.delete(f"/api/agent6/relationships/{rid}").status_code == 404
    assert client.patch("/api/agent6/relationships/nope", json={"confidence": "LOW"}).status_code == 404


def test_relationship_graph_depth_filters_isolation_and_history(client):
    r1, r2, _ = _setup_network(client)
    # Depth 1: root -> child only.
    g1 = client.get("/api/agent6/entities/E-NET-ROOT/relationship-graph", params={"depth": 1}).json()
    assert {n["entity_id"] for n in g1["nodes"]} == {"E-NET-ROOT", "E-NET-CHILD"}
    nodes1 = {n["entity_id"]: n for n in g1["nodes"]}
    assert nodes1["E-NET-ROOT"]["role"] == "ORIGIN" and nodes1["E-NET-CHILD"]["role"] == "DIRECT"
    assert nodes1["E-NET-ROOT"]["depth"] == 0 and nodes1["E-NET-CHILD"]["depth"] == 1
    assert g1["edge_count"] == 1 and g1["edges"][0]["relationship_id"] == r1["relationship_id"]
    assert g1["edges"][0]["relation_basis"] == "CONFIRMED" and g1["edges"][0]["in_bfs_tree"] is True

    # Depth 2: root -> child -> grand; unrelated network and other-other edge absent (enterprise isolation).
    g2 = client.get("/api/agent6/entities/E-NET-ROOT/relationship-graph", params={"depth": 2}).json()
    by_id = {n["entity_id"]: n for n in g2["nodes"]}
    assert set(by_id) == {"E-NET-ROOT", "E-NET-CHILD", "E-NET-GRAND"}
    assert by_id["E-NET-GRAND"]["role"] == "INDIRECT" and by_id["E-NET-GRAND"]["depth"] == 2
    assert by_id["E-NET-GRAND"]["path"]["entity_ids"] == ["E-NET-ROOT", "E-NET-CHILD", "E-NET-GRAND"]
    assert by_id["E-NET-GRAND"]["path"]["edge_ids"] == [r1["relationship_id"], r2["relationship_id"]]
    assert by_id["E-NET-GRAND"]["path"]["relation_bases"] == ["CONFIRMED", "INFERRED"]
    assert by_id["E-NET-GRAND"]["path"]["min_confidence"] == "MEDIUM"
    assert by_id["E-NET-GRAND"]["path"]["path_weight"] == 0.375  # 0.75 × 0.5
    assert by_id["E-NET-OTHER"] if False else True
    assert "E-NET-OTHER" not in by_id and "E-NET-OTHER-X" not in by_id
    edge_ids = {e["relationship_id"] for e in g2["edges"]}
    assert edge_ids == {r1["relationship_id"], r2["relationship_id"]}
    assert all(e["effective_status"] == "ACTIVE" for e in g2["edges"])
    assert g2["causation_note"] and "not causation" in g2["causation_note"].lower()

    # Filters: type, basis, min_confidence.
    by_type = client.get("/api/agent6/entities/E-NET-ROOT/relationship-graph",
                         params={"depth": 2, "types": "PARENT_SUBSIDIARY"}).json()
    assert {n["entity_id"] for n in by_type["nodes"]} == {"E-NET-ROOT", "E-NET-CHILD"}
    by_basis = client.get("/api/agent6/entities/E-NET-ROOT/relationship-graph",
                          params={"depth": 2, "basis": "INFERRED"}).json()
    # Root has no inferred edge -> isolated origin only.
    assert {n["entity_id"] for n in by_basis["nodes"]} == {"E-NET-ROOT"}
    by_conf = client.get("/api/agent6/entities/E-NET-ROOT/relationship-graph",
                         params={"depth": 2, "min_confidence": "HIGH"}).json()
    assert {n["entity_id"] for n in by_conf["nodes"]} == {"E-NET-ROOT", "E-NET-CHILD"}

    # Explore from a related enterprise: traversal follows recorded edges in both directions.
    from_child = client.get("/api/agent6/entities/E-NET-CHILD/relationship-graph", params={"depth": 1}).json()
    assert {n["entity_id"] for n in from_child["nodes"]} == {"E-NET-CHILD", "E-NET-ROOT", "E-NET-GRAND"}
    assert all(n["role"] in ("ORIGIN", "DIRECT") for n in from_child["nodes"])
    # The unrelated enterprise's graph contains only its own edge.
    other = client.get("/api/agent6/entities/E-NET-OTHER/relationship-graph", params={"depth": 2}).json()
    assert {n["entity_id"] for n in other["nodes"]} == {"E-NET-OTHER", "E-NET-OTHER-X"}
    assert not ({"E-NET-ROOT", "E-NET-CHILD", "E-NET-GRAND"} & {n["entity_id"] for n in other["nodes"]})

    # Bounded traversal.
    trunc = client.get("/api/agent6/entities/E-NET-ROOT/relationship-graph", params={"depth": 2, "max_nodes": 1}).json()
    assert trunc["node_count"] == 1 and trunc["truncated"] is True and {n["entity_id"] for n in trunc["nodes"]} == {"E-NET-ROOT"}
    assert client.get("/api/agent6/entities/E-NET-ROOT/relationship-graph", params={"depth": 0}).status_code == 422
    assert client.get("/api/agent6/entities/E-NET-ROOT/relationship-graph", params={"depth": 5}).status_code == 422
    assert client.get("/api/agent6/entities/E-NET-ROOT/relationship-graph", params={"types": "BOGUS"}).status_code == 422
    assert client.get("/api/agent6/entities/E-NET-ROOT/relationship-graph", params={"max_nodes": 0}).status_code == 422

    # Historical relationship status: expired edge is hidden by default, visible with as_of in its validity range.
    old = _rel(client, "E-NET-ROOT", target_entity_id="E-NET-GRAND", relationship_type="BUSINESS_PARTNER",
               relation_basis="CONFIRMED", confidence="LOW", source_reference="Old agreement",
               valid_from="2025-01-01", valid_until="2025-12-31")
    assert old.status_code == 201, old.text
    old_id = old.json()["relationship_id"]
    assert old.json()["effective_status"] == "EXPIRED"  # current date is after 2025-12-31
    current = client.get("/api/agent6/entities/E-NET-ROOT/relationship-graph", params={"depth": 2}).json()
    assert old_id not in {e["relationship_id"] for e in current["edges"]}
    historical = client.get("/api/agent6/entities/E-NET-ROOT/relationship-graph",
                            params={"depth": 2, "as_of": "2025-06-15"}).json()
    hist_edges = {e["relationship_id"]: e for e in historical["edges"]}
    assert old_id in hist_edges and hist_edges[old_id]["effective_status"] == "ACTIVE"
    # Direct list from grand shows all incident relationships including expired ones with effective status.
    listed = client.get("/api/agent6/entities/E-NET-GRAND/relationships").json()
    statuses = {i["relationship_id"]: i["effective_status"] for i in listed["items"]}
    assert statuses[r2["relationship_id"]] == "ACTIVE" and statuses[old_id] == "EXPIRED"


def test_exposure_network_direct_indirect_paths_risk_and_concentration(client):
    r1, r2, _ = _setup_network(client)
    en = client.get("/api/agent6/entities/E-NET-ROOT/exposure-network", params={"depth": 2})
    assert en.status_code == 200, en.text
    data = en.json()
    assert data["origin"]["entity_id"] == "E-NET-ROOT" and data["origin"]["actual_outstanding_exposure"] == 1000.0
    assert data["origin"]["exposure_source"] == "RECORDED_FACILITY_DATA"
    assert [d["entity_id"] for d in data["direct_exposure"]] == ["E-NET-CHILD"]
    assert [d["entity_id"] for d in data["indirect_exposure"]] == ["E-NET-GRAND"]
    assert data["direct_exposure"][0]["actual_outstanding_exposure"] == 500.0
    assert data["indirect_exposure"][0]["actual_outstanding_exposure"] == 200.0
    # Paths + exposure source + basis/confidence.
    paths = {p["entity_id"]: p for p in data["exposure_paths"]}
    assert paths["E-NET-GRAND"]["path_entity_ids"] == ["E-NET-ROOT", "E-NET-CHILD", "E-NET-GRAND"]
    assert paths["E-NET-GRAND"]["edge_ids"] == [r1["relationship_id"], r2["relationship_id"]]
    assert paths["E-NET-GRAND"]["relationship_types"] == ["PARENT_SUBSIDIARY", "SUPPLIER_BUYER"]
    assert paths["E-NET-GRAND"]["relation_bases"] == ["CONFIRMED", "INFERRED"]
    assert paths["E-NET-GRAND"]["path_weight"] == 0.375
    # Confirmed vs inferred edge counts.
    assert data["confirmed_edge_count"] == 1 and data["inferred_edge_count"] == 1
    # Risk-associated objects (read-only Agent 5 snapshots).
    risk_ids = {r["entity_id"] for r in data["risk_nodes"]}
    assert {"E-NET-ROOT", "E-NET-CHILD", "E-NET-GRAND"} <= risk_ids
    assert all(r["agent5_risk_score"] is not None for r in data["risk_nodes"])
    assert "E-NET-OTHER" not in {n["entity_id"] for n in data["nodes"]}  # isolation
    # Concentration: origin 1000, direct 500, indirect 200 => total 1700.
    conc = {c["currency"]: c for c in data["concentration"]}
    assert conc["USD"]["total_recorded_outstanding"] == 1700.0
    assert conc["USD"]["nodes_with_recorded_outstanding"] == 3
    assert conc["USD"]["top_nodes"][0]["entity_id"] == "E-NET-ROOT" and conc["USD"]["top_nodes"][0]["share"] == round(1000 / 1700, 4)
    assert conc["USD"]["hhi"] == round((1000 / 1700) ** 2 + (500 / 1700) ** 2 + (200 / 1700) ** 2, 4)
    di = {d["currency"]: d for d in data["direct_indirect"]}["USD"]
    assert di["direct_recorded_outstanding"] == 500.0 and di["indirect_recorded_outstanding"] == 200.0
    assert di["direct_share"] == round(500 / 700, 4) and di["indirect_share"] == round(200 / 700, 4)
    assert data["causation_note"] and "not causation" in data["causation_note"].lower()
    assert data["gaps"] == [] and data["truncated"] is False

    # Missing exposure is reported as unavailable, never invented: a related enterprise without facilities.
    r_missing = _rel(client, "E-NET-GRAND", target_entity_id="E-NET-NOFAC", relationship_type="CUSTOM",
                     relation_basis="INFERRED", confidence="LOW", source_reference=None, evidence_refs=[])
    assert r_missing.status_code == 201, r_missing.text
    en2 = client.get("/api/agent6/entities/E-NET-ROOT/exposure-network", params={"depth": 3}).json()
    nofac = next(n for n in en2["nodes"] if n["entity_id"] == "E-NET-NOFAC")
    assert nofac["depth"] == 3 and nofac["exposure_source"] == "NOT_RECORDED"
    assert nofac["actual_outstanding_exposure"] is None and nofac["exposures_by_currency"] == []
    assert any("NOT" in m or "No active credit facility" in m for m in nofac["missing"])
    assert any("no active recorded credit facility" in g.lower() for g in en2["gaps"])
    # The missing facility enterprise does not change the USD recorded exposure totals.
    assert {c["currency"]: c for c in en2["concentration"]}["USD"]["total_recorded_outstanding"] == 1700.0
    # Delete an edge -> indirect exposure disappears from the network.
    assert client.delete(f"/api/agent6/relationships/{r2['relationship_id']}").status_code == 200
    en3 = client.get("/api/agent6/entities/E-NET-ROOT/exposure-network", params={"depth": 2}).json()
    assert [d["entity_id"] for d in en3["direct_exposure"]] == ["E-NET-CHILD"] and en3["indirect_exposure"] == []


# ============================================================================
# Wave 2D-03 (SV-06) — active-duplicate DB constraint, concurrency & migration
# ============================================================================
import threading  # noqa: E402

from sqlalchemy import create_engine, inspect, text  # noqa: E402
from sqlalchemy.exc import IntegrityError  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.agents.agent6.models import A6EntityRelationship  # noqa: E402
from app.agents.agent6.services import relationships as relationships_mod  # noqa: E402
from app.shared.core.database import Base, SessionLocal, engine as test_engine  # noqa: E402

ACTIVE_INDEX = "uq_a6_entity_relationships_active"


def test_relationship_active_duplicate_api_concurrency_and_semantics(client):
    _setup_entities(client)
    body = {"target_entity_id": "E-NET-CHILD", "relationship_type": "PARENT_SUBSIDIARY", "confidence": "HIGH",
            "relation_basis": "CONFIRMED", "source_reference": "Registry filing 2025-001", "valid_from": "2025-01-01"}
    results: list[tuple[int, dict]] = []
    lock = threading.Lock()
    barrier = threading.Barrier(2)

    def call():
        barrier.wait()
        resp = client.post("/api/agent6/entities/E-NET-ROOT/relationships", json=body)
        with lock:
            try:
                payload = resp.json()
            except Exception:
                payload = {}
            results.append((resp.status_code, payload))

    threads = [threading.Thread(target=call) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=30)
    codes = sorted(code for code, _ in results)
    assert codes == [201, 409], results  # never 500 on concurrent duplicate
    active_id = next(p["relationship_id"] for code, p in results if code == 201)
    conflict = next(p for code, p in results if code == 409)
    assert "already exists" in conflict["detail"].lower() and "SELECT" not in conflict["detail"].upper()

    db = SessionLocal()
    try:
        rows = db.query(A6EntityRelationship).filter(
            A6EntityRelationship.source_entity_id == "E-NET-ROOT",
            A6EntityRelationship.target_entity_id == "E-NET-CHILD",
            A6EntityRelationship.relationship_type == "PARENT_SUBSIDIARY",
            A6EntityRelationship.status == "ACTIVE",
        ).all()
        assert len(rows) == 1 and rows[0].relationship_id == active_id
    finally:
        db.close()

    # Sequential duplicate -> 409.
    assert client.post("/api/agent6/entities/E-NET-ROOT/relationships", json=body).status_code == 409

    # Different relationship type for same pair -> allowed.
    other_type = client.post("/api/agent6/entities/E-NET-ROOT/relationships",
                             json={**body, "relationship_type": "SUPPLIER_BUYER", "direction": "BIDIRECTIONAL"})
    assert other_type.status_code == 201, other_type.text
    # Reverse direction (different source/target tuple) -> allowed; reverse/BIDIRECTIONAL semantics preserved.
    reverse = client.post("/api/agent6/entities/E-NET-CHILD/relationships",
                          json={**body, "target_entity_id": "E-NET-ROOT", "direction": "BIDIRECTIONAL"})
    assert reverse.status_code == 201, reverse.text
    # Same target, different source -> allowed.
    other_source = client.post("/api/agent6/entities/E-NET-GRAND/relationships",
                               json={**body, "target_entity_id": "E-NET-CHILD"})
    assert other_source.status_code == 201, other_source.text

    # Historical INACTIVE rows are not constrained: multiple INACTIVE rows allowed, then an ACTIVE row is allowed,
    # and a second ACTIVE row is rejected by the partial unique index.
    inactive_body = {**body, "status": "INACTIVE", "target_entity_id": "E-NET-GRAND", "relationship_type": "BUSINESS_PARTNER"}
    in1 = client.post("/api/agent6/entities/E-NET-ROOT/relationships", json=inactive_body)
    in2 = client.post("/api/agent6/entities/E-NET-ROOT/relationships", json=inactive_body)
    assert in1.status_code == 201 and in2.status_code == 201, (in1.text, in2.text)
    act1 = client.post("/api/agent6/entities/E-NET-ROOT/relationships", json={**inactive_body, "status": "ACTIVE"})
    assert act1.status_code == 201, act1.text
    dup_act = client.post("/api/agent6/entities/E-NET-ROOT/relationships", json={**inactive_body, "status": "ACTIVE"})
    assert dup_act.status_code == 409, dup_act.text
    # Reactivating an old INACTIVE row while another ACTIVE row exists hits the DB unique index -> 409 (not 500).
    reactivate = client.patch(f"/api/agent6/relationships/{in1.json()['relationship_id']}", json={"status": "ACTIVE"})
    assert reactivate.status_code == 409, reactivate.text
    assert "conflict" in reactivate.json()["detail"].lower()
    # PATCH to INACTIVE then create a fresh ACTIVE row works; old INACTIVE remains historical.
    deact = client.patch(f"/api/agent6/relationships/{act1.json()['relationship_id']}", json={"status": "INACTIVE"})
    assert deact.status_code == 200, deact.text
    act2 = client.post("/api/agent6/entities/E-NET-ROOT/relationships", json={**inactive_body, "status": "ACTIVE"})
    assert act2.status_code == 201, act2.text
    listed = client.get("/api/agent6/entities/E-NET-ROOT/relationships").json()
    statuses = [i["status"] for i in listed["items"] if i["relationship_type"] == "BUSINESS_PARTNER"]
    assert statuses.count("ACTIVE") == 1 and statuses.count("INACTIVE") == 3


def test_relationship_active_unique_index_db_level_constraint(client):
    # New test DB created by Base.metadata.create_all must already contain the partial unique index.
    insp = inspect(test_engine)
    indexes = {ix["name"]: ix for ix in insp.get_indexes("a6_entity_relationships")}
    assert ACTIVE_INDEX in indexes and bool(indexes[ACTIVE_INDEX]["unique"]) is True
    db = SessionLocal()
    try:
        sql = db.execute(text("SELECT sql FROM sqlite_master WHERE type='index' AND name = :n"), {"n": ACTIVE_INDEX}).scalar()
        assert sql and "WHERE status = 'ACTIVE'" in sql.replace('"', "'")
        now = datetime.now(timezone.utc)
        base = dict(source_entity_id="DB-A", target_entity_id="DB-B", relationship_type="PARENT_SUBSIDIARY",
                    direction="OUTBOUND", relation_basis="CONFIRMED", confidence="HIGH", evidence_refs=[],
                    data_nature="RECORDED", created_at=now, updated_at=now)
        db.add(A6EntityRelationship(relationship_id="a6rel-db-1", status="ACTIVE", **base))
        db.commit()
        # Multiple INACTIVE rows for the same triple are allowed by the partial index.
        db.add(A6EntityRelationship(relationship_id="a6rel-db-2", status="INACTIVE", **base))
        db.add(A6EntityRelationship(relationship_id="a6rel-db-3", status="INACTIVE", **base))
        # Reverse direction ACTIVE row is a distinct tuple and allowed.
        db.add(A6EntityRelationship(relationship_id="a6rel-db-4", status="ACTIVE", **{**base, "source_entity_id": "DB-B", "target_entity_id": "DB-A"}))
        # Different relationship_type ACTIVE row is allowed.
        db.add(A6EntityRelationship(relationship_id="a6rel-db-5", status="ACTIVE", **{**base, "relationship_type": "SUPPLIER_BUYER"}))
        db.commit()
        # Duplicate ACTIVE insert is rejected at the database level (IntegrityError).
        db.add(A6EntityRelationship(relationship_id="a6rel-db-6", status="ACTIVE", **base))
        try:
            db.commit()
            raise AssertionError("duplicate ACTIVE relationship should violate the partial unique index")
        except IntegrityError:
            db.rollback()
    finally:
        db.close()


def test_relationship_integrity_error_route_maps_to_safe_409(client, monkeypatch):
    def boom(*_args, **_kwargs):
        raise IntegrityError("INSERT INTO a6_entity_relationships VALUES (secret-param)", {}, Exception("UNIQUE constraint failed"))

    monkeypatch.setattr(relationships_mod, "create_relationship", boom)
    resp = client.post("/api/agent6/entities/E-NET-ROOT/relationships",
                       json={"target_entity_id": "E-NET-CHILD", "relationship_type": "CUSTOM"})
    assert resp.status_code == 409, resp.text
    detail = resp.json()["detail"]
    assert "conflict" in detail.lower()
    # Raw SQL / bound parameters / driver error text must never leak.
    assert "a6_entity_relationships" not in detail and "secret-param" not in detail and "UNIQUE" not in detail


def _legacy_relationship_table_sql() -> list[str]:
    return [
        """CREATE TABLE a6_entity_relationships (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            relationship_id VARCHAR(80) NOT NULL UNIQUE,
            source_entity_id VARCHAR(120) NOT NULL,
            target_entity_id VARCHAR(120) NOT NULL,
            relationship_type VARCHAR(60) NOT NULL,
            direction VARCHAR(20) NOT NULL DEFAULT 'OUTBOUND',
            relation_basis VARCHAR(20) NOT NULL DEFAULT 'CONFIRMED',
            confidence VARCHAR(16) NOT NULL DEFAULT 'UNKNOWN',
            source_reference TEXT,
            evidence_refs JSON,
            valid_from DATE,
            valid_until DATE,
            status VARCHAR(16) NOT NULL DEFAULT 'ACTIVE',
            notes TEXT,
            data_nature VARCHAR(24) NOT NULL DEFAULT 'RECORDED',
            created_by VARCHAR(120),
            created_at DATETIME,
            updated_at DATETIME
        )""",
    ]


def _insert_legacy_row(conn, rid, source, target, rtype, status, notes=None, direction="OUTBOUND"):
    conn.execute(text(
        "INSERT INTO a6_entity_relationships (relationship_id, source_entity_id, target_entity_id, relationship_type, "
        "direction, relation_basis, confidence, evidence_refs, status, notes, data_nature, created_at, updated_at) "
        "VALUES (:rid, :s, :t, :ty, :d, 'CONFIRMED', 'HIGH', '[]', :st, :notes, 'RECORDED', '2025-01-01 00:00:00', '2025-01-01 00:00:00')"
    ), {"rid": rid, "s": source, "t": target, "ty": rtype, "d": direction, "st": status, "notes": notes})


def test_relationship_active_unique_index_migration_on_legacy_sqlite_db(tmp_path):
    db_path = tmp_path / "legacy_relationships.db"
    temp_engine = create_engine(f"sqlite:///{db_path.as_posix()}", connect_args={"check_same_thread": False})
    try:
        with temp_engine.begin() as conn:
            for stmt in _legacy_relationship_table_sql():
                conn.execute(text(stmt))
            # Legacy duplicates: three ACTIVE rows for A->B PARENT_SUBSIDIARY, plus historical INACTIVE rows.
            _insert_legacy_row(conn, "legacy-1", "A", "B", "PARENT_SUBSIDIARY", "ACTIVE", notes="original canonical")
            _insert_legacy_row(conn, "legacy-2", "A", "B", "PARENT_SUBSIDIARY", "ACTIVE", notes="duplicate newer")
            _insert_legacy_row(conn, "legacy-3", "A", "B", "PARENT_SUBSIDIARY", "ACTIVE")
            _insert_legacy_row(conn, "legacy-4", "A", "B", "PARENT_SUBSIDIARY", "INACTIVE", notes="historical")
            _insert_legacy_row(conn, "legacy-5", "B", "A", "PARENT_SUBSIDIARY", "ACTIVE")  # reverse kept
            _insert_legacy_row(conn, "legacy-6", "A", "B", "SUPPLIER_BUYER", "ACTIVE")  # different type kept
        assert ACTIVE_INDEX not in {ix["name"] for ix in inspect(temp_engine).get_indexes("a6_entity_relationships")}

        # 1) Migration creates the partial unique index and deactivates newer duplicates, keeping lowest id (oldest).
        with Session(temp_engine) as db:
            res = relationships_mod.ensure_relationship_active_unique_index(db)
            assert res["applied"] is True and res["deactivated_duplicates"] == 2 and res["index"] == ACTIVE_INDEX
        assert ACTIVE_INDEX in {ix["name"] for ix in inspect(temp_engine).get_indexes("a6_entity_relationships")}
        with temp_engine.connect() as conn:
            rows = {r["relationship_id"]: r for r in conn.execute(text(
                "SELECT relationship_id, status, notes FROM a6_entity_relationships ORDER BY id")).mappings()}
        assert rows["legacy-1"]["status"] == "ACTIVE"
        assert rows["legacy-2"]["status"] == "INACTIVE" and "Wave 2D-03" in (rows["legacy-2"]["notes"] or "")
        assert "kept: 1" in rows["legacy-2"]["notes"] and "duplicate newer" in rows["legacy-2"]["notes"]
        assert rows["legacy-3"]["status"] == "INACTIVE" and "Wave 2D-03" in (rows["legacy-3"]["notes"] or "")
        assert rows["legacy-4"]["status"] == "INACTIVE" and rows["legacy-4"]["notes"] == "historical"  # untouched
        assert rows["legacy-5"]["status"] == "ACTIVE" and rows["legacy-6"]["status"] == "ACTIVE"
        # No rows were deleted (historical/duplicate rows preserved).
        assert len(rows) == 6

        # 2) Idempotent: second call is a no-op.
        with Session(temp_engine) as db:
            res2 = relationships_mod.ensure_relationship_active_unique_index(db)
            assert res2["applied"] is False and res2["deactivated_duplicates"] == 0

        # 3) DB-level enforcement after migration: duplicate ACTIVE rejected; INACTIVE/reverse allowed.
        with temp_engine.connect() as conn:
            try:
                _insert_legacy_row(conn, "legacy-7", "A", "B", "PARENT_SUBSIDIARY", "ACTIVE")
                conn.commit()
                raise AssertionError("duplicate ACTIVE insert should fail after migration")
            except IntegrityError:
                conn.rollback()
            conn.execute(text("INSERT INTO a6_entity_relationships (relationship_id, source_entity_id, target_entity_id, relationship_type, direction, relation_basis, confidence, evidence_refs, status, data_nature, created_at, updated_at) VALUES ('legacy-8','A','B','PARENT_SUBSIDIARY','OUTBOUND','CONFIRMED','HIGH','[]','INACTIVE','RECORDED','2025-01-01 00:00:00','2025-01-01 00:00:00')"))
            conn.execute(text("INSERT INTO a6_entity_relationships (relationship_id, source_entity_id, target_entity_id, relationship_type, direction, relation_basis, confidence, evidence_refs, status, data_nature, created_at, updated_at) VALUES ('legacy-9','B','C','PARENT_SUBSIDIARY','BIDIRECTIONAL','CONFIRMED','HIGH','[]','ACTIVE','RECORDED','2025-01-01 00:00:00','2025-01-01 00:00:00')"))
            conn.commit()

        # 4) Service write path on migrated DB: app-level duplicate check yields friendly RuntimeError (-> 409).
        with Session(temp_engine) as db:
            try:
                relationships_mod.create_relationship(db, "A", {"target_entity_id": "B", "relationship_type": "PARENT_SUBSIDIARY",
                                                                 "relation_basis": "CONFIRMED", "confidence": "HIGH",
                                                                 "source_reference": "Ref"}, actor="tester")
                raise AssertionError("duplicate active relationship should be rejected")
            except RuntimeError as exc:
                assert "already exists" in str(exc).lower()
    finally:
        temp_engine.dispose()

    # 5) Fresh DB created from ORM metadata (create_all) also gets the partial unique index.
    fresh = create_engine(f"sqlite:///{(tmp_path / 'fresh.db').as_posix()}", connect_args={"check_same_thread": False})
    try:
        Base.metadata.create_all(bind=fresh)
        idx = {ix["name"]: ix for ix in inspect(fresh).get_indexes("a6_entity_relationships")}
        assert ACTIVE_INDEX in idx and bool(idx[ACTIVE_INDEX]["unique"]) is True
    finally:
        fresh.dispose()
