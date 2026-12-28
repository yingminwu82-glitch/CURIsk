"""Phase 11 monitoring tests (offline fixtures — no network)."""
from __future__ import annotations

from datetime import datetime, timezone

import pytest

from app.services.monitoring.entity_matching import match_document
from app.services.monitoring.event_detection import detect_events
from app.services.monitoring.evidence_verification import classify_verification
from app.services.monitoring.feeds import parse_feed_bytes
from app.services.monitoring.pipeline import provisional_dimension_scores

DT = datetime(2026, 12, 20, tzinfo=timezone.utc)


def _doc(title, content, url, source="CNBC Business"):
    return {"title": title, "content": content, "url": url, "published_at": DT, "source_name": source}


def test_feed_parse():
    xml = b"""<?xml version="1.0"?><rss version="2.0"><channel><title>T</title>
      <item><title>Acme faces class action lawsuit</title><link>https://x.test/1</link>
      <pubDate>Fri, 25 Dec 2026 10:00:00 +0000</pubDate>
      <description>&lt;p&gt;A lawsuit was filed.&lt;/p&gt;</description></item>
    </channel></rss>"""
    items = parse_feed_bytes(xml)
    assert items[0]["title"].startswith("Acme")
    assert "lawsuit was filed" in items[0]["content"]
    assert items[0]["published_at"].year == 2026


def test_entity_matching():
    status, _conf, on, _ = match_document("Acme Corp", ["ACME"], [], "Acme Corp announces results", "")
    assert status == "matched" and on == "Acme Corp"
    status, _conf, _on, _ = match_document("Acme Corp", [], [], "Some other news", "nothing here")
    assert status == "unmatched"
    status, _conf, _on, _ = match_document("Acme Corp", [], ["IPO"], "Tech IPO market", "an IPO happened")
    assert status == "needs_review"
    status, _conf, _on, _ = match_document("AI", [], [], "AI is everywhere", "")
    assert status == "needs_review"  # short ambiguous name


def test_event_detection():
    events = detect_events("Acme faces class action lawsuit", "shareholders sued Acme")
    by_type = {e["event_type"]: e for e in events}
    assert "lawsuit" in by_type
    assert by_type["lawsuit"]["dimension_id"] == "legal_regulatory_risk"


def test_reprint_is_not_an_independent_source():
    docs = [
        {"doc_id": "d1", "source_name": "A", "title": "Acme sued", "content": "Acme Corp was sued in a class action lawsuit.", "url": "u1"},
        {"doc_id": "d2", "source_name": "B", "title": "Acme sued", "content": "Acme Corp was sued in a class action lawsuit.", "url": "u2"},
    ]
    v = classify_verification(docs)
    assert v["status"] != "verified"
    assert len(v["independent_sources"]) == 1
    assert "d2" in v["reprint_doc_ids"]


def test_two_independent_sources_verified():
    docs = [
        {"doc_id": "d1", "source_name": "A", "title": "Acme faces class action lawsuit", "content": "Shareholders filed a class action lawsuit against Acme Corp alleging product defects.", "url": "u1"},
        {"doc_id": "d2", "source_name": "B", "title": "Acme faces class action lawsuit over defects", "content": "Investors accuse Acme Corp of misleading disclosures; a lawsuit was filed this week.", "url": "u2"},
    ]
    v = classify_verification(docs)
    assert v["status"] == "verified"
    assert len(v["independent_sources"]) == 2


def test_single_source_partially_supported():
    docs = [{"doc_id": "d1", "source_name": "CNBC Business", "title": "Acme lawsuit", "content": "Acme Corp sued.", "url": "u1"}]
    v = classify_verification(docs)
    assert v["status"] == "partially_supported"


def test_provisional_dimension_scores():
    assert all(v is None for v in provisional_dimension_scores([]).values())
    scores = provisional_dimension_scores([{"dimension_id": "legal_regulatory_risk", "verification_status": "verified"}])
    assert scores["legal_regulatory_risk"] == 30
    assert scores["financial_risk"] is None
    # contradicted-only -> None (no supportive evidence), never 0
    scores2 = provisional_dimension_scores([{"dimension_id": "financial_risk", "verification_status": "contradicted"}])
    assert scores2["financial_risk"] is None


def _fake_feed(url: str):
    if "cnbc" in url:
        return [_doc("Acme Corp faces class action lawsuit",
                     "Shareholders filed a class action lawsuit against Acme Corp alleging product defects.", "https://cnbc.test/acme-1")]
    if "dowjones" in url:
        return [_doc("Acme Corp faces class action lawsuit over defects",
                     "Investors accuse Acme Corp of misleading disclosures; a lawsuit was filed this week.", "https://mw.test/acme-2", "MarketWatch Top Stories")]
    raise RuntimeError("source unavailable")


def test_pipeline_end_to_end_and_alerts(client, monkeypatch):
    from app.services.monitoring import feeds as feeds_mod

    monkeypatch.setattr(feeds_mod, "fetch_feed", _fake_feed)

    r = client.post("/api/monitor/targets", json={"company_name": "Acme Corp", "aliases": ["ACME"], "keywords": ["IPO"]})
    assert r.status_code == 201
    eid = r.json()["entity_id"]

    run = client.post(f"/api/monitor/targets/{eid}/run")
    assert run.status_code == 200
    s = run.json()
    assert s["status"] == "partial"  # PR Newswire failed, others processed
    assert s["documents_matched"] == 2
    assert s["events_created"] == 2
    assert s["evidence_created"] == 2
    assert all(e["verification_status"] == "verified" for e in s["evidence"])
    assert s["risk_score"] == 60.0  # legal_regulatory_risk 30+30
    assert s["completeness"] == "PARTIAL"
    assert len(s["alerts_created"]) >= 1

    events = client.get(f"/api/monitor/events?entity_id={eid}").json()
    assert len(events) == 2
    alerts = client.get("/api/monitor/alerts").json()
    assert len(alerts) >= 1 and alerts[0]["status"] == "unread"

    # human confirmation of entity match
    docs = client.get(f"/api/monitor/documents?entity_id={eid}").json()
    patched = client.patch(f"/api/monitor/documents/{docs[0]['document_id']}/match", json={"match_status": "needs_review"})
    assert patched.status_code == 200 and patched.json()["match_status"] == "needs_review"

    # alert status transitions
    patched_alert = client.patch(f"/api/monitor/alerts/{alerts[0]['alert_id']}", json={"status": "closed"})
    assert patched_alert.json()["status"] == "closed"

    # re-run: incremental (no duplicate documents/events)
    rerun = client.post(f"/api/monitor/targets/{eid}/run").json()
    assert rerun["documents_fetched"] == 0
    assert rerun["events_created"] == 0


def test_source_status_and_scheduler(client):
    st = client.get("/api/monitor/status").json()
    assert len(st["feeds"]) == 3
    assert st["targets"] == 0
    assert client.get("/api/monitor/scheduler").json()["running"] is False
