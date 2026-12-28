import sys
from pathlib import Path
from integration.adapters import (b_documents_from_a, b_payloads_to_c, provisional_dimension_scores)
from integration.config import DEFAULT_WEIGHTS, GatewaySettings
from integration.document_cache import DocumentCache

B_DIR = GatewaySettings().member_b_project_dir
C_BACKEND = Path(__file__).resolve().parents[2] / "Agent5,6" / "backend"

A_DOC = {"document_id": "DOC-1", "revision_id": "REV-1", "revision_no": 1,
         "source": {"source_id": "mock_news", "source_name": "示例财经新闻", "source_type": "news"},
         "title": "星河智能公告", "content": "内容", "published_at": "2026-12-18T09:00:00+08:00",
         "fetched_at": "2026-12-18T10:00:00+08:00", "url": "https://example.com/1",
         "canonical_url": "https://example.com/1", "source_item_id": "s1", "language": "zh",
         "retrieval_target_ids": ["target_xinghe"], "availability_status": "active"}
A_MATCH = {"match_id": "m1", "document_id": "DOC-1", "revision_id": "REV-1",
           "target_entity_id": "ent_xinghe_001", "decision": "direct", "matched_entity_ids": ["ent_xinghe_001"],
           "match_confidence": 0.92, "relation_path": [], "via_entity_ids": [],
           "needs_human_review": False, "review_reason": None}

B_EVENT = {"event_id": "evt_1", "entity_id": "ent_xinghe_001", "event_type": "financial",
           "event_subtype": "financial_distress", "dimension_id": "financial_risk",
           "event_title": "星河智能违约", "event_time": "2026-12-18", "event_status": "new",
           "event_severity": "critical", "description": "desc", "document_ids": ["DOC-1"],
           "timeline": [{"event_time": "2026-12-18", "document_id": "DOC-1", "note": None, "status": "new"}]}
B_VERIFICATION = {"event_id": "evt_1", "verification_status": "verified", "independent_sources": 2,
                  "independent_sources_total": 2, "supporting_evidence": ["evd_1"], "contradicting_evidence": [],
                  "unverified_claims": [], "contradictions": [], "needs_human_review": False, "review_reasons": [],
                  "created_at": "2026-12-18T10:00:00+00:00",
                  "evidence": [{"evidence_id": "evd_1", "document_id": "DOC-1", "revision_id": "REV-1",
                                "source": "示例财经新闻", "source_type": "mainstream_news", "url": "https://example.com/1",
                                "published_at": "2026-12-18T09:00:00+08:00", "independence_group": "grp_1",
                                "reliability_score": 0.8, "verification_status": "verified", "supports_event": True,
                                "claims": {}, "snippet": ""}]}

def test_b_documents_from_a_maps_document_and_match():
    docs = b_documents_from_a([A_DOC], [A_MATCH], a_entity_id="ent_xinghe_001",
                              company_name="星河智能股份有限公司", member_b_project_dir=B_DIR)
    d = docs[0]
    assert d["document_id"] == "DOC-1" and d["source"] == "示例财经新闻"
    assert d["source_type"] == "mainstream_news" and d["entity_id"] == "ent_xinghe_001"
    assert d["match_confidence"] == 0.92 and d["match_decision"] == "direct"
    assert d["metadata"]["a_relation_path"] == []

def test_payloads_to_c_rewrites_entity_id_and_keeps_a_entity_id():
    out = b_payloads_to_c(B_EVENT, B_VERIFICATION, c_entity_id="c-entity-9",
                          a_entity_id="ent_xinghe_001", member_b_project_dir=B_DIR)
    assert out["event"]["entity_id"] == "c-entity-9"
    assert out["event"]["event_type"] == "financial_distress"
    assert out["event"]["structured_attributes"]["a_entity_id"] == "ent_xinghe_001"
    assert out["event"]["structured_attributes"]["dimension_id"] == "financial_risk"
    assert [e["evidence_id"] for e in out["evidence"]] == ["evd_1"]
    # 通过 C 的真实输入 schema 校验
    c_dir = str(C_BACKEND)
    sys.path.insert(0, c_dir)
    try:
        from app.agents.agent5.schemas.corporate import EvidenceInput, RiskEventInput
        RiskEventInput.model_validate(out["event"])
        EvidenceInput.model_validate(out["evidence"][0])
    finally:
        sys.path.remove(c_dir)

def test_payloads_to_c_defaults_subtype_when_missing():
    ev = dict(B_EVENT, event_subtype=None, dimension_id=None)
    out = b_payloads_to_c(ev, B_VERIFICATION, c_entity_id="ent_xinghe_001",
                          a_entity_id="ent_xinghe_001", member_b_project_dir=B_DIR)
    assert out["event"]["event_type"] == "financial_distress"

def test_provisional_dimension_scores_mirror_c_pipeline():
    out = b_payloads_to_c(B_EVENT, B_VERIFICATION, c_entity_id="e", a_entity_id="e", member_b_project_dir=B_DIR)
    scores = provisional_dimension_scores([out["event"]], {"evt_1": "verified"})
    assert scores["financial_risk"] == 30.0
    assert scores["legal_regulatory_risk"] is None
    assert sum(DEFAULT_WEIGHTS.values()) == 1.0

def test_document_cache_roundtrip(tmp_path):
    cache = DocumentCache(tmp_path / "docs.json")
    cache.put_b_documents("ent_1", [{"document_id": "A", "title": "a"}, {"document_id": "B", "title": "b"}])
    cache.put_b_documents("ent_1", [{"document_id": "A", "title": "a2"}])
    found, missing = cache.get_b_documents("ent_1", ["A", "Z"])
    assert [d["title"] for d in found] == ["a2"] and missing == ["Z"]
    assert len(DocumentCache(tmp_path / "docs.json").all_b_documents("ent_1")) == 2
