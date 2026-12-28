"""Agent 6 — A6-01 Alert Operations Intelligence (Module 07) backend tests.

Covers MTTD / MTTR / acknowledgement / false-positive proxy / escalation rate / rolling 24h /
daily volume / heatmap / distributions / insights / coverage states / API range filtering.
All timestamps are handled in UTC.  Tests insert Agent 6 alert rows and read-only Agent 5
event rows directly into the test database (the ``client`` fixture creates/drops the schema).
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

import pytest

from app.agents.agent5.models.corporate_entities import CorporateRiskEvent
from app.agents.agent6.models import A6Alert
from app.agents.agent6.services import dashboard as dashboard_mod
from app.agents.agent6.services import operations
from app.shared.core.database import SessionLocal

NOW = datetime(2026, 12, 26, 12, 0, 0, tzinfo=timezone.utc)
H = timedelta(hours=1)
D = timedelta(days=1)


def _alert(alert_id: str, created_at: datetime, entity_id: str = "E-DASH", **kw) -> A6Alert:
    base = dict(
        alert_id=alert_id, entity_id=entity_id, title=f"Alert {alert_id}", summary="test", severity="HIGH",
        priority="P2", urgency="URGENT", status="NEW", impact_level="HIGH", confidence="MEDIUM",
        time_horizon="SHORT_TERM", trigger_rules=[{"rule_type": "IMPACT_LEVEL", "rule_id": "a6-rule-impact-level"}],
        linked_event_ids=[], escalation_level=0, created_at=created_at, updated_at=created_at,
    )
    base.update(kw)
    return A6Alert(**base)


def _event(event_id: str, event_time: datetime, entity_id: str = "E-DASH", event_type: str = "lawsuit") -> CorporateRiskEvent:
    return CorporateRiskEvent(
        event_id=event_id, entity_id=entity_id, event_type=event_type,
        dimension_id="legal_regulatory_risk", event_time=event_time, description="test event", evidence_ids=[],
    )


def _save(*rows) -> None:
    db = SessionLocal()
    try:
        db.add_all(list(rows))
        db.commit()
    finally:
        db.close()


def _ops(alerts: list[A6Alert], **kw) -> dict:
    db = SessionLocal()
    try:
        return operations.build_operations(db, alerts, now=kw.pop("now", NOW), **kw)
    finally:
        db.close()


def _metric(ops: dict, key: str) -> dict:
    return ops["metrics"][key]


REQUIRED_METRIC_KEYS = {
    "key", "value", "unit", "status", "numerator", "denominator", "valid_count", "invalid_count",
    "missing_count", "eligible_count", "coverage_pct", "period", "calculated_at", "basis", "data_source",
}


# ---------------------------------------------------------------------------------------------
# MTTD
# ---------------------------------------------------------------------------------------------
def test_mttd_selection_missing_invalid_coverage_and_future_exclusion(client):
    _save(
        _event("ev1", NOW - 13 * H),
        _event("ev2a", NOW - 16 * H),
        _event("ev2b", NOW - 12 * H),
        _event("ev-late", NOW - 2 * H),  # after alert creation for the alert below -> negative MTTD
    )
    alerts = [
        _alert("m1", NOW - 10 * H, linked_event_ids=["ev1"]),                        # 3h valid
        _alert("m2", NOW - 10 * H, linked_event_ids=["ev2a", "ev2b"]),               # earliest -> 6h valid
        _alert("m3", NOW - 5 * H, linked_event_ids=[]),                              # missing
        _alert("m4", NOW - 5 * H, linked_event_ids=["ev-not-recorded"]),             # missing
        _alert("m5", NOW - 5 * H, linked_event_ids=["ev-late"]),                     # invalid (negative)
        _alert("m6", NOW - 5 * H, linked_event_ids=["ev1"]),                         # 8h valid
        _alert("m-future", NOW + 2 * H, linked_event_ids=["ev1"]),                   # future-dated: excluded
    ]
    ops = _ops(alerts, range_key="24h")
    m = _metric(ops, "mttd_hours")
    assert REQUIRED_METRIC_KEYS <= set(m.keys())
    assert m["unit"] == "hours"
    assert m["status"] == "OK"
    assert m["value"] == 5.67  # (3 + 6 + 8) / 3
    assert m["valid_count"] == 3 and m["invalid_count"] == 1 and m["missing_count"] == 2 and m["eligible_count"] == 6
    assert m["coverage_pct"] == 50.0
    assert m["numerator"] is None and m["denominator"] is None
    assert m["source_event_selection"].startswith("earliest linked event_time")
    assert m["period"]["key"] == "24h"
    assert ops["excluded"]["future_dated"] == 1
    assert ops["alerts_in_period"] == 6

    # Pure helper: linked event present but timestamp missing -> missing (never zero)
    valid, invalid, missing, per = operations.compute_mttd(
        [_alert("x", NOW - 2 * H, linked_event_ids=["ev-no-ts"])], {"ev-no-ts": None}
    )
    assert (valid, invalid, missing) == ([], 0, 1)
    assert per["x"] is None


def test_mttd_no_observations_states(client):
    ops = _ops([_alert("a", NOW - 1 * H, linked_event_ids=[]), _alert("b", NOW - 2 * H, linked_event_ids=[])])
    m = _metric(ops, "mttd_hours")
    assert m["value"] is None and m["status"] == "INSUFFICIENT_DATA"
    assert m["valid_count"] == 0 and m["missing_count"] == 2 and m["eligible_count"] == 2 and m["coverage_pct"] == 0.0

    ops_empty = _ops([])
    m2 = _metric(ops_empty, "mttd_hours")
    assert m2["value"] is None and m2["status"] == "NOT_AVAILABLE" and m2["coverage_pct"] is None and m2["eligible_count"] == 0


# ---------------------------------------------------------------------------------------------
# Wave 1C (INT-04) — MTTD linked event enterprise isolation
# ---------------------------------------------------------------------------------------------
def test_mttd_isolates_linked_events_to_alert_enterprise(client):
    _save(
        _event("ev-ok", NOW - 13 * H, entity_id="E-DASH"),
        _event("ev-old", NOW - 15 * H, entity_id="E-DASH"),
        _event("ev-foreign", NOW - 20 * H, entity_id="E-OTHER"),
        _event("ev-foreign-late", NOW - 2 * H, entity_id="E-OTHER"),
    )
    alerts = [
        _alert("n1", NOW - 10 * H, entity_id="E-DASH", linked_event_ids=["ev-ok"]),                       # 3h valid
        _alert("n2", NOW - 10 * H, entity_id="E-DASH", linked_event_ids=["ev-ok", "ev-old"]),            # earliest same-entity -> 5h valid
        _alert("x1", NOW - 10 * H, entity_id="E-DASH", linked_event_ids=["ev-foreign"]),                 # cross-enterprise only -> missing
        _alert("x2", NOW - 10 * H, entity_id="E-DASH", linked_event_ids=["ev-ok", "ev-foreign"]),        # mixed -> only ev-ok (3h), never foreign 10h
        _alert("x3", NOW - 5 * H, entity_id="E-DASH", linked_event_ids=["ev-foreign-late"]),             # foreign negative time -> missing, not invalid
        _alert("o1", NOW - 10 * H, entity_id="E-OTHER", linked_event_ids=["ev-foreign"]),                # other enterprise uses its own event -> 10h
    ]
    ops = _ops(alerts, range_key="24h")
    m = _metric(ops, "mttd_hours")
    assert m["status"] == "OK"
    assert m["valid_count"] == 4 and m["invalid_count"] == 0 and m["missing_count"] == 2 and m["eligible_count"] == 6
    assert m["value"] == 5.25  # (3 + 5 + 3 + 10) / 4
    assert m["coverage_pct"] == 66.67
    assert m["cross_enterprise_event_reference_count"] == 3  # x1, x2 foreign ref, x3
    assert m["source_event_selection"].startswith("earliest linked event_time")
    # Read-only lookup returns only same-enterprise keys; per-alert observations follow same-enterprise selection.
    db = SessionLocal()
    try:
        times = operations.load_linked_event_times(db, alerts)
    finally:
        db.close()
    assert ("E-DASH", "ev-foreign") not in times and ("E-DASH", "ev-foreign-late") not in times
    assert ("E-OTHER", "ev-foreign") in times and ("E-DASH", "ev-ok") in times
    _valid, _invalid, _missing, per = operations.compute_mttd(alerts, times)
    assert per["x1"] is None
    assert per["x3"] is None
    assert per["x2"] == 3.0
    assert per["n2"] == 5.0
    assert per["o1"] == 10.0


def test_mttd_cross_enterprise_and_missing_entity_reference_quality(client):
    _save(
        _event("ev-same", NOW - 9 * H, entity_id="E-DASH"),
        _event("ev-other", NOW - 9 * H, entity_id="E-OTHER"),
    )
    alerts = [
        _alert("q-empty", NOW - 5 * H, entity_id="E-DASH", linked_event_ids=[]),
        _alert("q-ghost", NOW - 5 * H, entity_id="E-DASH", linked_event_ids=["ev-missing"]),
        _alert("q-cross", NOW - 5 * H, entity_id="E-DASH", linked_event_ids=["ev-other"]),
        _alert("q-no-ent", NOW - 5 * H, entity_id=None, linked_event_ids=["ev-same"]),
        _alert("q-empty-ent", NOW - 5 * H, entity_id="", linked_event_ids=["ev-same"]),
    ]
    ops = _ops(alerts, range_key="24h")
    m = _metric(ops, "mttd_hours")
    # Cross-enterprise / missing-enterprise / ghost / empty references all follow the existing missing rule.
    assert m["value"] is None and m["status"] == "INSUFFICIENT_DATA"
    assert m["valid_count"] == 0 and m["invalid_count"] == 0 and m["missing_count"] == 5 and m["eligible_count"] == 5
    assert m["coverage_pct"] == 0.0
    assert m["cross_enterprise_event_reference_count"] == 1  # only q-cross

    # Pure helper: an alert without an enterprise cannot bypass isolation via legacy event_id-only dict keys.
    valid, invalid, missing, per = operations.compute_mttd(
        [_alert("no-ent", NOW - 2 * H, entity_id=None, linked_event_ids=["ev1"])], {"ev1": NOW - 3 * H}
    )
    assert (valid, invalid, missing) == ([], 0, 1) and per["no-ent"] is None
    valid, invalid, missing, per = operations.compute_mttd(
        [_alert("empty-ent", NOW - 2 * H, entity_id="", linked_event_ids=["ev1"])], {"ev1": NOW - 3 * H}
    )
    assert (valid, invalid, missing) == ([], 0, 1) and per["empty-ent"] is None

    # Pure helper: enterprise-keyed map resolves only the alert's own enterprise and picks earliest same-enterprise time.
    valid, invalid, missing, per = operations.compute_mttd(
        [_alert("e", NOW - 2 * H, entity_id="E-DASH", linked_event_ids=["ev1", "ev2"])],
        {("E-DASH", "ev1"): NOW - 3 * H, ("E-OTHER", "ev2"): NOW - 10 * H},
    )
    assert valid == [1.0] and invalid == 0 and missing == 0 and per["e"] == 1.0
    valid, invalid, missing, per = operations.compute_mttd(
        [_alert("e2", NOW - 2 * H, entity_id="E-DASH", linked_event_ids=["ev9"])],
        {("E-OTHER", "ev9"): NOW - 5 * H},
    )
    assert (valid, invalid, missing) == ([], 0, 1) and per["e2"] is None


# ---------------------------------------------------------------------------------------------
# MTTR / acknowledgement
# ---------------------------------------------------------------------------------------------
def test_mttr_and_acknowledgement_valid_invalid_missing(client):
    alerts = [
        _alert("r1", NOW - 10 * H, status="RESOLVED", resolved_at=NOW - 4 * H, acknowledged_at=NOW - 9 * H),   # res 6h, ack 1h
        _alert("r2", NOW - 8 * H, status="CLOSED", resolved_at=NOW - 2 * H, acknowledged_at=NOW - 7 * H),     # res 6h, ack 1h
        _alert("r3", NOW - 6 * H),                                                                             # unresolved, unacked -> missing
        _alert("r4", NOW - 5 * H, status="RESOLVED", resolved_at=NOW - 6 * H, acknowledged_at=NOW - 7 * H),   # negative -> invalid
        _alert("r5", NOW - 4 * H, status="RESOLVED", resolved_at=NOW - 3 * H),                                 # res 1h valid, ack missing
    ]
    ops = _ops(alerts, range_key="24h")
    mttr = _metric(ops, "mttr_hours")
    assert mttr["value"] == 4.33  # (6 + 6 + 1) / 3
    assert (mttr["valid_count"], mttr["invalid_count"], mttr["missing_count"], mttr["eligible_count"]) == (3, 1, 1, 5)
    assert mttr["coverage_pct"] == 60.0 and mttr["status"] == "OK"
    assert mttr["unit"] == "hours"

    ack = _metric(ops, "avg_acknowledgement_hours")
    assert ack["value"] == 1.0
    assert (ack["valid_count"], ack["invalid_count"], ack["missing_count"], ack["eligible_count"]) == (2, 1, 2, 5)
    assert ack["coverage_pct"] == 40.0 and ack["status"] == "OK"

    # No resolved alerts -> MTTR null / insufficient; zero-duration acknowledgement is a valid zero observation
    ops2 = _ops([_alert("u1", NOW - 2 * H, acknowledged_at=NOW - 2 * H)])
    m2 = _metric(ops2, "mttr_hours")
    assert m2["value"] is None and m2["status"] == "INSUFFICIENT_DATA" and m2["valid_count"] == 0
    a2 = _metric(ops2, "avg_acknowledgement_hours")
    assert a2["value"] == 0.0 and a2["status"] == "OK" and a2["valid_count"] == 1  # actual zero, not null


# ---------------------------------------------------------------------------------------------
# False Positive Rate (Proxy)
# ---------------------------------------------------------------------------------------------
def test_false_positive_rate_proxy(client):
    alerts = [
        _alert("f1", NOW - 5 * H, status="RESOLVED", resolved_at=NOW - 1 * H, resolution_outcome="NO_MATERIAL_IMPACT"),
        _alert("f2", NOW - 5 * H, status="CLOSED", resolved_at=NOW - 1 * H, resolution_outcome="CONFIRMED_IMPACT"),
        _alert("f3", NOW - 4 * H, status="RESOLVED", resolved_at=NOW - 1 * H, resolution_outcome=None),       # missing outcome
        _alert("f4", NOW - 4 * H, status="RESOLVED", resolved_at=NOW - 1 * H, resolution_outcome="BOGUS"),    # invalid outcome
        _alert("f5", NOW - 3 * H, status="NEW", resolution_outcome="NO_MATERIAL_IMPACT"),                     # open: excluded
        _alert("f6", NOW - 3 * H, status="NEW"),                                                               # open: excluded
    ]
    ops = _ops(alerts, range_key="24h")
    m = _metric(ops, "false_positive_rate_proxy")
    assert m["value"] == 50.0 and m["unit"] == "percent"
    assert m["numerator"] == 1 and m["denominator"] == 2
    assert (m["valid_count"], m["invalid_count"], m["missing_count"], m["eligible_count"]) == (2, 1, 1, 4)
    assert m["coverage_pct"] == 50.0 and m["status"] == "OK"
    assert m["proxy"] is True and m["proxy_outcome"] == "NO_MATERIAL_IMPACT"

    # Actual zero (denominator > 0, numerator 0)
    zero = _metric(_ops([_alert("z1", NOW - 2 * H, status="RESOLVED", resolved_at=NOW - 1 * H, resolution_outcome="CONFIRMED_IMPACT")]), "false_positive_rate_proxy")
    assert zero["value"] == 0.0 and zero["status"] == "OK" and zero["numerator"] == 0 and zero["denominator"] == 1

    # Zero denominator (only open alerts) -> null NOT_AVAILABLE
    none_open = _metric(_ops([_alert("o1", NOW - 2 * H, status="NEW")]), "false_positive_rate_proxy")
    assert none_open["value"] is None and none_open["status"] == "NOT_AVAILABLE" and none_open["denominator"] == 0 and none_open["coverage_pct"] is None

    # Resolved alerts but no valid outcomes -> null INSUFFICIENT_DATA
    insufficient = _metric(_ops([_alert("i1", NOW - 2 * H, status="RESOLVED", resolved_at=NOW - 1 * H, resolution_outcome=None)]), "false_positive_rate_proxy")
    assert insufficient["value"] is None and insufficient["status"] == "INSUFFICIENT_DATA" and insufficient["eligible_count"] == 1 and insufficient["coverage_pct"] == 0.0


# ---------------------------------------------------------------------------------------------
# Escalation Rate
# ---------------------------------------------------------------------------------------------
def test_escalation_rate_distinct_alerts_and_zero_population(client):
    e1 = _alert("e1", NOW - 3 * H)  # not escalated
    e2 = _alert("e2", NOW - 3 * H, escalation_level=1)
    e3 = _alert("e3", NOW - 3 * H, escalation_level=2)
    ops = _ops([e1, e2, e3, _alert("e2", NOW - 3 * H, escalation_level=1), _alert("e3", NOW - 3 * H, escalation_level=2)], range_key="24h")
    m = _metric(ops, "escalation_rate")
    assert m["value"] == 66.67 and m["numerator"] == 2 and m["denominator"] == 3 and m["valid_count"] == 3
    assert m["eligible_count"] == 3 and m["coverage_pct"] == 100.0 and m["status"] == "OK"
    assert m["unit"] == "percent"
    assert ops["excluded"]["duplicate_alert_ids"] == 2

    zero = _metric(_ops([_alert("n1", NOW - 1 * H), _alert("n2", NOW - 1 * H)], range_key="24h"), "escalation_rate")
    assert zero["value"] == 0.0 and zero["status"] == "OK" and zero["numerator"] == 0 and zero["denominator"] == 2

    none = _metric(_ops([], range_key="24h"), "escalation_rate")
    assert none["value"] is None and none["status"] == "NOT_AVAILABLE" and none["denominator"] == 0 and none["coverage_pct"] is None


# ---------------------------------------------------------------------------------------------
# Rolling 24h + time range / daily buckets
# ---------------------------------------------------------------------------------------------
def test_alerts_last_24h_rolling_window_excludes_future(client):
    alerts = [
        _alert("in1", NOW - 23 * H),
        _alert("in2", NOW - 24 * H),        # inclusive lower boundary
        _alert("old", NOW - 25 * H),
        _alert("fut", NOW + 1 * H),         # future-dated: excluded
    ]
    ops = _ops(alerts, range_key="30d")
    m = _metric(ops, "alerts_last_24h")
    assert m["value"] == 2 and m["unit"] == "count" and m["status"] == "OK"
    assert m["window_start"] == (NOW - 24 * H).isoformat() and m["window_end"] == NOW.isoformat()
    assert ops["alerts_last_24h"]["count"] == 2
    assert ops["excluded"]["future_dated"] == 1 and ops["alerts_in_scope"] == 3

    # The rolling metric is independent of the selected analysis period
    ops_7d = _ops(alerts, range_key="7d")
    assert _metric(ops_7d, "alerts_last_24h")["value"] == 2
    # No alerts -> actual zero count (not null)
    empty = _metric(_ops([], range_key="7d"), "alerts_last_24h")
    assert empty["value"] == 0 and empty["status"] == "OK" and empty["coverage_pct"] is None


def test_daily_volume_zero_fill_order_boundaries_and_custom_range(client):
    alerts = [
        _alert("b-start", datetime(2026, 12, 20, 0, 0, tzinfo=timezone.utc), severity="HIGH"),
        _alert("b-before", datetime(2026, 12, 19, 23, 59, tzinfo=timezone.utc), severity="HIGH"),   # outside custom range
        _alert("b-d22a", datetime(2026, 12, 22, 10, 0, tzinfo=timezone.utc), severity="CRITICAL"),
        _alert("b-d22b", datetime(2026, 12, 22, 23, 59, tzinfo=timezone.utc), severity="LOW"),
        _alert("b-d24", datetime(2026, 12, 24, 8, 0, tzinfo=timezone.utc), severity="MEDIUM"),
        _alert("b-end", datetime(2026, 12, 26, 12, 0, tzinfo=timezone.utc), severity="HIGH"),
        _alert("b-after", datetime(2026, 12, 27, 0, 0, tzinfo=timezone.utc), severity="HIGH"),      # future -> excluded
    ]
    ops = _ops(alerts, range_key="custom", start_date="2026-12-20", end_date="2026-12-26", now=NOW)
    daily = ops["daily_volume"]
    dates = [b["date"] for b in daily["buckets"]]
    assert dates == ["2026-12-20", "2026-12-21", "2026-12-22", "2026-12-23", "2026-12-24", "2026-12-25", "2026-12-26"]
    assert dates == sorted(dates)
    counts = {b["date"]: b["total"] for b in daily["buckets"]}
    assert counts == {"2026-12-20": 1, "2026-12-21": 0, "2026-12-22": 2, "2026-12-23": 0, "2026-12-24": 1, "2026-12-25": 0, "2026-12-26": 1}
    assert daily["total"] == 5 and daily["timezone"] == "UTC" and daily["truncated"] is False
    b22 = next(b for b in daily["buckets"] if b["date"] == "2026-12-22")
    assert b22["by_severity"]["CRITICAL"] == 1 and b22["by_severity"]["LOW"] == 1 and b22["by_severity"]["HIGH"] == 0
    assert ops["alerts_in_period"] == 5 and ops["alerts_in_scope"] == 6  # b-after future excluded from scope

    # Rolling 7d period: [NOW-168h, NOW] -> bucket dates 2026-12-19..2026-12-26 (partial first/last day counted only inside period)
    ops7 = _ops(alerts, range_key="7d", now=NOW)
    assert ops7["period"]["start"] == (NOW - 7 * D).isoformat()
    d7 = ops7["daily_volume"]
    assert [b["date"] for b in d7["buckets"]] == ["2026-12-19", "2026-12-20", "2026-12-21", "2026-12-22", "2026-12-23", "2026-12-24", "2026-12-25", "2026-12-26"]
    c7 = {b["date"]: b["total"] for b in d7["buckets"]}
    # 12-19 23:59 is inside [12-19 12:00, 12-26 12:00] -> counted; 12-19 11:59 would not be
    assert c7["2026-12-19"] == 1 and c7["2026-12-26"] == 1 and c7["2026-12-22"] == 2
    assert d7["total"] == ops7["alerts_in_period"] == 6

    ops_all = _ops(alerts, range_key="all", now=NOW)
    dall = ops_all["daily_volume"]
    assert dall["start_date"] == "2026-12-19" and dall["end_date"] == "2026-12-26"
    assert dall["total"] == ops_all["alerts_in_period"] == 6 and ops_all["period"]["comparison"] is None


# ---------------------------------------------------------------------------------------------
# Heatmap, distributions, groups
# ---------------------------------------------------------------------------------------------
def test_heatmap_distributions_and_performance_groups(client):
    # 2026-12-21 is a Monday (weekday 0)
    mon = datetime(2026, 12, 21, tzinfo=timezone.utc)
    alerts = [
        _alert("t1", mon + 9 * H, severity="CRITICAL", trigger_rules=[{"rule_type": "IMPACT_LEVEL"}],
               acknowledged_at=mon + 9.5 * H, resolved_at=mon + 10 * H),  # ack 0.5h (0-1h), res 1.0h (1-4h)
        _alert("t2", mon + 9 * H, severity="HIGH", trigger_rules=[{"rule_type": "EXPOSURE_AT_RISK"}],
               acknowledged_at=mon + 12 * H, resolved_at=mon + 21 * H),  # ack 3h (1-4h), res 12h (12-24h)
        _alert("t3", mon + 15 * H, severity="HIGH", trigger_rules=[],
               resolved_at=mon + 15 * H + 72 * H),                       # res 72h -> 72h+ bucket; rule UNKNOWN
    ]
    ops = _ops(alerts, range_key="custom", start_date="2026-12-21", end_date="2026-12-21", now=NOW)
    heat = ops["heatmap"]
    assert sum(sum(row) for row in heat["matrix"]) == 3 and heat["total"] == 3 and heat["max_count"] == 2
    assert heat["matrix"][0][9] == 2 and heat["matrix"][0][15] == 1 and heat["sufficient_data"] is True
    assert heat["timezone"] == "UTC"

    trig = {r["rule_type"]: r for r in ops["trigger_rule_distribution"]["items"]}
    assert trig["IMPACT_LEVEL"]["count"] == 1 and trig["EXPOSURE_AT_RISK"]["count"] == 1 and trig["UNKNOWN"]["count"] == 1
    assert trig["IMPACT_LEVEL"]["share_pct"] == 33.33

    ack_dist = {b["key"]: b["count"] for b in ops["performance"]["acknowledgement_distribution"]["buckets"]}
    assert ack_dist == {"0-1h": 1, "1-4h": 1, "4-12h": 0, "12-24h": 0, "24-72h": 0, "72h+": 0}
    res_dist = {b["key"]: b["count"] for b in ops["performance"]["resolution_distribution"]["buckets"]}
    assert res_dist == {"0-1h": 0, "1-4h": 1, "4-12h": 0, "12-24h": 1, "24-72h": 0, "72h+": 1}
    assert ops["performance"]["acknowledgement_distribution"]["total_valid"] == 2
    assert ops["performance"]["resolution_distribution"]["total_valid"] == 3

    by_sev = {r["key"]: r for r in ops["performance"]["by_severity"]}
    assert by_sev["HIGH"]["alerts"] == 2 and by_sev["HIGH"]["acknowledgement_hours"] == 3.0 and by_sev["HIGH"]["resolution_hours"] == 42.0  # (12+72)/2
    assert by_sev["CRITICAL"]["acknowledgement_hours"] == 0.5 and by_sev["CRITICAL"]["resolution_hours"] == 1.0
    assert by_sev["LOW"]["alerts"] == 0 and by_sev["LOW"]["acknowledgement_hours"] is None and by_sev["LOW"]["resolution_valid_count"] == 0

    by_rule = {r["key"]: r for r in ops["performance"]["by_trigger_rule"]}
    assert by_rule["IMPACT_LEVEL"]["alerts"] == 1 and by_rule["UNKNOWN"]["alerts"] == 1

    # Lifecycle counts (existing Agent 6 statuses only)
    lc = ops["lifecycle"]
    assert lc["statuses"] == ["NEW", "ACKNOWLEDGED", "INVESTIGATION_IN_PROGRESS", "ACTION_REQUIRED", "RESOLVED", "CLOSED"]
    assert sum(lc["by_status"].values()) == 3 and lc["total"] == 3 and lc["percentages"]["NEW"] == 100.0


# ---------------------------------------------------------------------------------------------
# Insights
# ---------------------------------------------------------------------------------------------
def test_insights_volume_change_thresholds_and_grounding(client):
    _save(_event("ev-ins", NOW - 100 * H))
    cur = [
        _alert("c1", NOW - 6 * H, linked_event_ids=["ev-ins"], resolved_at=NOW - 1 * H, status="RESOLVED", resolution_outcome="CONFIRMED_IMPACT"),  # mttd 94h, mttr 5h
        _alert("c2", NOW - 6 * H, linked_event_ids=["ev-ins"], resolved_at=NOW - 1 * H, status="RESOLVED", resolution_outcome="NO_MATERIAL_IMPACT"),  # mttd 94h, mttr 5h
        _alert("c3", NOW - 3 * D),
        _alert("c4", NOW - 4 * D),
    ]
    prev = [
        _alert("p1", NOW - 8 * D, linked_event_ids=["ev-ins"], resolved_at=NOW - 7 * D, status="RESOLVED", resolution_outcome="CONFIRMED_IMPACT"),  # mttd 92h, mttr 24h
        _alert("p2", NOW - 9 * D, linked_event_ids=["ev-ins"], resolved_at=NOW - 8 * D, status="RESOLVED", resolution_outcome="CONFIRMED_IMPACT"),  # mttd 92h, mttr 24h
    ]
    ops = _ops(cur + prev, range_key="7d", now=NOW)
    assert ops["period"]["comparison"] is not None
    assert ops["alerts_in_period"] == 4 and ops["alerts_in_previous_period"] == 2
    insights = {i["code"]: i for i in ops["insights"]}
    vol = insights["VOLUME_CHANGE"]
    assert vol["params"] == {"current": 4, "previous": 2, "change_pct": 100.0, "direction": "increased"}
    assert vol["ai_generated"] is False and vol["source"] == "STATISTICAL_RULE" and vol["kind"] == "OBSERVATION"
    # MTTR: current 5h (2 valid), previous 24h (2 valid) -> -79.17% >= 25% -> reported
    mttr_ch = insights["MTTR_CHANGE"]
    assert mttr_ch["params"]["current"] == 5.0 and mttr_ch["params"]["previous"] == 24.0 and mttr_ch["params"]["change_pct"] == -79.17
    assert mttr_ch["params"]["direction"] == "decreased"
    # FPR proxy: current 50% (1/2), previous 0% (0/2) -> +50pp >= 10pp -> reported
    fpr_ch = insights["FALSE_POSITIVE_RATE_CHANGE"]
    assert fpr_ch["params"]["current_pct"] == 50.0 and fpr_ch["params"]["previous_pct"] == 0.0 and fpr_ch["params"]["change_pp"] == 50.0
    # Escalation rate: 0% both -> no insight
    assert "ESCALATION_RATE_CHANGE" not in insights
    # Time concentration grounded in heatmap
    tc = insights["TIME_CONCENTRATION"]
    assert tc["params"]["total"] == 4 and tc["params"]["top_weekday"] in range(7) and tc["params"]["top_hour"] in range(24)
    assert ops["insights_meta"]["ai_generated"] is False and ops["insights_meta"]["source"] == "STATISTICAL_RULE"
    assert ops["insights_meta"]["thresholds"]["material_relative_change_pct"] == 25.0

    # Insufficient comparison samples (previous period has 1 observation only) -> comparison omitted, data-quality note present
    ops_small = _ops(cur + [prev[0]], range_key="7d", now=NOW)
    codes = {i["code"]: i for i in ops_small["insights"]}
    assert "MTTR_CHANGE" not in codes
    assert "mttr" in codes["INSUFFICIENT_COMPARISON_DATA"]["params"]["metrics"]

    # Previous period empty -> no fabricated percentage change
    ops_nobase = _ops(cur, range_key="7d", now=NOW)
    codes2 = {i["code"]: i for i in ops_nobase["insights"]}
    assert "VOLUME_CHANGE" not in codes2 and codes2["VOLUME_NO_BASELINE"]["params"] == {"current": 4, "previous": 0}

    # 'all' range has no comparison period -> no volume comparison insight
    ops_all = _ops(cur + prev, range_key="all", now=NOW)
    assert ops_all["period"]["comparison"] is None
    assert not any(i["code"].startswith("VOLUME_") for i in ops_all["insights"])


def test_insights_low_coverage_and_unavailable_metrics(client):
    # Alerts with no linked Agent 5 events -> MTTD coverage 0% (insufficient), no resolutions -> MTTR insufficient
    ops = _ops([_alert("x1", NOW - 3 * H), _alert("x2", NOW - 4 * H)], range_key="24h", now=NOW)
    codes = {i["code"]: i for i in ops["insights"]}
    low_keys = {m["key"] for m in codes["LOW_COVERAGE_METRICS"]["params"]["metrics"]}
    assert "mttd_hours" in low_keys and "mttr_hours" in low_keys
    unavail = {m["key"]: m for m in codes["METRICS_NOT_AVAILABLE"]["params"]["metrics"]}
    assert unavail["mttd_hours"]["status"] == "INSUFFICIENT_DATA" and unavail["mttr_hours"]["status"] == "INSUFFICIENT_DATA"
    # Escalation rate has full coverage and an actual zero -> neither low coverage nor unavailable
    assert "escalation_rate" not in low_keys and "escalation_rate" not in unavail


# ---------------------------------------------------------------------------------------------
# HTTP API — range filtering, backward compatibility, validation
# ---------------------------------------------------------------------------------------------
def test_overview_endpoint_range_filtering_and_backward_compatibility(client):
    real_now = datetime.now(timezone.utc)
    a_recent = _alert("api-recent", real_now - 2 * H, entity_id="E-API")
    a_week = _alert("api-week", real_now - 3 * D, entity_id="E-API")
    a_old = _alert("api-old", real_now - 20 * D, entity_id="E-API", status="RESOLVED", resolved_at=real_now - 20 * D + 5 * H)
    _save(a_recent, a_week, a_old)

    r = client.get("/api/agent6/overview", params={"entity_id": "E-API"})
    assert r.status_code == 200
    body = r.json()
    # Legacy contract preserved
    for key in ("entity_id", "empty", "alerts", "exposure", "investigations", "impact", "recent_events", "rules_total", "generated_at", "data_basis"):
        assert key in body
    for key in ("total", "open", "by_status", "open_by_severity", "open_by_priority", "escalation_required", "avg_acknowledgement_hours",
                "avg_resolution_hours", "acknowledged_count", "resolved_count", "response_time_basis", "resolution_records"):
        assert key in body["alerts"]
    assert body["alerts"]["total"] == 3 and body["alerts"]["avg_resolution_hours"] == 5.0  # legacy all-time unchanged
    assert "operations" in body
    ops = body["operations"]
    assert ops["period"]["key"] == "30d" and ops["alerts_in_period"] == 3
    for k in ("mttd_hours", "mttr_hours", "avg_acknowledgement_hours", "false_positive_rate_proxy", "escalation_rate", "alerts_last_24h"):
        assert k in ops["metrics"] and REQUIRED_METRIC_KEYS <= set(ops["metrics"][k].keys())
    assert ops["metrics"]["alerts_last_24h"]["value"] == 1

    def ops_for(params):
        rr = client.get("/api/agent6/overview", params={"entity_id": "E-API", **params})
        assert rr.status_code == 200, rr.text
        return rr.json()["operations"]

    o24 = ops_for({"range": "24h"})
    o7 = ops_for({"range": "7d"})
    o90 = ops_for({"range": "90d"})
    oall = ops_for({"range": "all"})
    assert o24["alerts_in_period"] == 1 and o24["metrics"]["alerts_last_24h"]["value"] == 1
    assert o7["alerts_in_period"] == 2 and o7["daily_volume"]["total"] == 2
    assert o90["alerts_in_period"] == 3 and oall["alerts_in_period"] == 3
    # Range genuinely changes the derived metrics: MTTR is period-scoped while legacy avg_resolution_hours stays all-time
    assert o24["metrics"]["mttr_hours"]["value"] is None and o24["metrics"]["mttr_hours"]["status"] == "INSUFFICIENT_DATA"
    assert o90["metrics"]["mttr_hours"]["value"] == 5.0 and o90["metrics"]["mttr_hours"]["valid_count"] == 1
    # Rolling 24h metric unaffected by selected range
    assert o90["metrics"]["alerts_last_24h"]["value"] == 1
    # 7d period has a comparison window; custom/all semantics
    assert o7["period"]["comparison"] is not None and oall["period"]["comparison"] is None
    today = real_now.date()
    custom = ops_for({"range": "custom", "start_date": (today - timedelta(days=1)).isoformat(), "end_date": today.isoformat()})
    assert custom["period"]["key"] == "custom" and custom["alerts_in_period"] == 1 and custom["daily_volume"]["days"] == 2

    # Validation -> 422
    assert client.get("/api/agent6/overview", params={"range": "bogus"}).status_code == 422
    assert client.get("/api/agent6/overview", params={"range": "custom"}).status_code == 422
    assert client.get("/api/agent6/overview", params={"range": "custom", "start_date": "2026-12-10", "end_date": "2026-12-01"}).status_code == 422
    assert client.get("/api/agent6/overview", params={"range": "custom", "start_date": "2024-01-01", "end_date": "2026-01-01"}).status_code == 422
    assert client.get("/api/agent6/overview", params={"range": "7d", "start_date": "2026-12-20"}).status_code == 422

    # Entity scope filters alerts (another entity's alerts do not affect E-API operations)
    _save(_alert("api-other", real_now - 1 * H, entity_id="E-OTHER"))
    o_other = client.get("/api/agent6/overview", params={"entity_id": "E-OTHER", "range": "24h"}).json()["operations"]
    assert o_other["alerts_in_period"] == 1 and o_other["metrics"]["alerts_last_24h"]["value"] == 1
    o_back = client.get("/api/agent6/overview", params={"entity_id": "E-API", "range": "24h"}).json()["operations"]
    assert o_back["alerts_in_period"] == 1


def test_dashboard_direct_call_with_fixed_now_and_empty_data(client):
    db = SessionLocal()
    try:
        empty = dashboard_mod.dashboard(db, entity_id="E-NONE", range_key="7d", now=NOW)
        assert empty["empty"] is True
        ops = empty["operations"]
        assert ops["alerts_in_period"] == 0 and ops["empty"] is True
        assert len(ops["daily_volume"]["buckets"]) == 8 and ops["daily_volume"]["total"] == 0 and all(b["total"] == 0 for b in ops["daily_volume"]["buckets"])
        assert ops["heatmap"]["total"] == 0 and ops["heatmap"]["sufficient_data"] is False
        assert ops["metrics"]["mttd_hours"]["status"] == "NOT_AVAILABLE" and ops["metrics"]["mttd_hours"]["value"] is None
        assert ops["metrics"]["alerts_last_24h"]["value"] == 0
        assert ops["lifecycle"]["by_status"] == {"NEW": 0, "ACKNOWLEDGED": 0, "INVESTIGATION_IN_PROGRESS": 0, "ACTION_REQUIRED": 0, "RESOLVED": 0, "CLOSED": 0}
        assert any(i["code"] == "METRICS_NOT_AVAILABLE" for i in ops["insights"])
        with pytest.raises(ValueError):
            dashboard_mod.dashboard(db, entity_id="E-NONE", range_key="invalid", now=NOW)
    finally:
        db.close()
