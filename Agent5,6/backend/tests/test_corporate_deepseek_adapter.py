import asyncio
import json

import pytest

from app.agents.agent5.schemas.corporate import CorporateExplanation
from app.agents.agent5.services.deepseek_adapter import CorporateDeepSeekAdapter
from app.shared.llm.deepseek import DeepSeekProvider, LLMServiceError

DIM_KEYS = ["financial_risk", "legal_regulatory_risk", "reputation_risk", "operational_risk", "transaction_risk", "cyber_network_risk"]


def valid_payload() -> dict:
    return {
        "executive_summary": "The deterministic engine computed 50/100.",
        "dimension_explanations": {k: f"{k} explanation" for k in DIM_KEYS},
        "key_risk_drivers": ["Financial Risk"],
        "evidence_limitations": ["No verified evidence"],
        "recommended_attention": ["Monitor financial risk"],
    }


def context() -> dict:
    return {"model_version": "corporate_risk_v1", "risk_score": 50.0, "risk_level": "Medium Risk", "dimension_scores": [], "evidence_confidence": None}


def make_adapter() -> CorporateDeepSeekAdapter:
    return CorporateDeepSeekAdapter("fake-key", "deepseek-model", "https://example.com")


def test_adapter_returns_validated_explanation(monkeypatch):
    async def fake_complete(self, messages, json_mode=True):
        return json.dumps(valid_payload())

    monkeypatch.setattr(DeepSeekProvider, "_complete", fake_complete)
    adapter = make_adapter()
    result = asyncio.run(adapter.generate_explanation(context()))
    assert isinstance(result, CorporateExplanation)
    assert result.executive_summary == "The deterministic engine computed 50/100."
    assert set(result.dimension_explanations.keys()) == set(DIM_KEYS)


def test_adapter_rejects_invalid_json(monkeypatch):
    async def fake_complete(self, messages, json_mode=True):
        return "not json"

    monkeypatch.setattr(DeepSeekProvider, "_complete", fake_complete)
    with pytest.raises(LLMServiceError) as exc:
        asyncio.run(make_adapter().generate_explanation(context()))
    assert exc.value.code == "invalid_response"


def test_adapter_rejects_schema_validation_failure(monkeypatch):
    payload = valid_payload()
    del payload["dimension_explanations"]["financial_risk"]  # missing required dimension

    async def fake_complete(self, messages, json_mode=True):
        return json.dumps(payload)

    monkeypatch.setattr(DeepSeekProvider, "_complete", fake_complete)
    with pytest.raises(LLMServiceError) as exc:
        asyncio.run(make_adapter().generate_explanation(context()))
    assert exc.value.code == "invalid_response"


def test_adapter_propagates_timeout(monkeypatch):
    async def fake_complete(self, messages, json_mode=True):
        raise LLMServiceError("timeout", "DeepSeek request timed out")

    monkeypatch.setattr(DeepSeekProvider, "_complete", fake_complete)
    with pytest.raises(LLMServiceError) as exc:
        asyncio.run(make_adapter().generate_explanation(context()))
    assert exc.value.code == "timeout"


def test_adapter_propagates_api_error(monkeypatch):
    async def fake_complete(self, messages, json_mode=True):
        raise LLMServiceError("api_error", "DeepSeek returned HTTP 500")

    monkeypatch.setattr(DeepSeekProvider, "_complete", fake_complete)
    with pytest.raises(LLMServiceError) as exc:
        asyncio.run(make_adapter().generate_explanation(context()))
    assert exc.value.code == "api_error"
