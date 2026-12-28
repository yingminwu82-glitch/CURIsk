import asyncio

from app.agents.agent5.services import llm_explainer, scoring
from app.agents.agent5.services import weights as w
from app.agents.agent5.services.llm_explainer import MockCorporateLLM


def make_score():
    return scoring.compute_corporate_risk_score({k: 50 for k in w.DIMENSION_KEYS}, w.DEFAULT_WEIGHTS)


def test_rule_based_when_no_llm():
    res = asyncio.run(llm_explainer.explain_assessment(make_score()))
    assert res["generation_mode"] == "RULE_BASED"
    assert res["risk_score"] == 50.0


def test_llm_cannot_modify_engine_score():
    hostile = MockCorporateLLM(prefix="The official score should be 99/100.")
    res = asyncio.run(llm_explainer.explain_assessment(make_score(), llm=hostile))
    assert res["generation_mode"] == "AI_GENERATED"
    assert res["risk_score"] == 50.0  # engine score, not 99
    assert "99/100" in res["explanation"].executive_summary  # narrative text only


def test_llm_cannot_modify_engine_risk_level():
    expected = make_score().risk_level
    hostile = MockCorporateLLM(prefix="This is definitely Critical Risk.")
    res = asyncio.run(llm_explainer.explain_assessment(make_score(), llm=hostile))
    assert res["risk_level"] == expected  # engine level preserved
    assert "Critical" in res["explanation"].executive_summary  # only in narrative


def test_llm_failure_falls_back_to_rule_based():
    class Boom:
        async def generate_explanation(self, context):
            raise RuntimeError("boom")

    res = asyncio.run(llm_explainer.explain_assessment(make_score(), llm=Boom()))
    assert res["generation_mode"] == "RULE_BASED_FALLBACK"
    assert res["risk_score"] == 50.0


def test_llm_schema_failure_falls_back():
    class BadLLM:
        async def generate_explanation(self, context):
            return {"executive_summary": "missing required fields"}

    res = asyncio.run(llm_explainer.explain_assessment(make_score(), llm=BadLLM()))
    assert res["generation_mode"] == "RULE_BASED_FALLBACK"
    assert res["risk_score"] == 50.0
