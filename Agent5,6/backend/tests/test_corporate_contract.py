"""Contract freeze regression tests — corporate_risk_v1 API Contract v1.0.0.

These tests pin the public contract so that a destructive change (field
deletion, field addition, requiredness change, type change, or a change to the
four-state verification enum) fails the suite and forces an explicit review.

They assert against the real Pydantic models and the JSON contract examples in
``data/`` — they never depend on scoring internals.
"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

import pytest
from pydantic import TypeAdapter

from app.agents.agent5.schemas.corporate import (
    SCHEMA_VERSION,
    CorporateAssessmentResponse,
    CorporateExplanationResponse,
    DimensionScoreResult,
    EvidenceConfidenceResult,
    EvidenceInput,
    RiskEventInput,
)

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"


def _field_names(model) -> set[str]:
    return set(model.model_fields.keys())


# --- frozen version ---------------------------------------------------------
def test_schema_version_is_frozen():
    assert SCHEMA_VERSION == "1.0"


# --- frozen input field names -----------------------------------------------
def test_risk_event_input_field_names_frozen():
    assert _field_names(RiskEventInput) == {
        "event_id", "entity_id", "event_type", "event_time", "description",
        "event_cluster_id", "evidence_ids", "structured_attributes",
    }


def test_evidence_input_field_names_frozen():
    assert _field_names(EvidenceInput) == {
        "evidence_id", "event_id", "source_url", "verification_status",
        "source_reliability", "published_at", "verified_at",
        "contradiction_group_id", "verification_notes",
    }


# --- frozen output field names ----------------------------------------------
def test_assessment_response_field_names_frozen():
    assert _field_names(CorporateAssessmentResponse) == {
        "schema_version", "task_id", "status", "created_at", "errors",
        "entity_id", "model_version", "assessment_id", "risk_score", "risk_level",
        "dimension_scores", "evidence_confidence", "completeness_status",
        "missing_dimensions", "weight_coverage", "events", "report",
    }


def test_explanation_response_field_names_frozen():
    assert _field_names(CorporateExplanationResponse) == {
        "schema_version", "task_id", "status", "created_at", "errors",
        "entity_id", "model_version", "risk_score", "risk_level",
        "generation_mode", "explanation",
    }


# --- requiredness (Agent 3 input) ------------------------------------------
def test_event_required_fields():
    valid = {
        "event_id": "e1", "entity_id": "E1", "event_type": "data_breach",
        "event_time": "2026-01-01T00:00:00Z",
    }
    RiskEventInput.model_validate(valid)
    for required in ("event_id", "entity_id", "event_type", "event_time"):
        bad = {k: v for k, v in valid.items() if k != required}
        with pytest.raises(Exception):
            RiskEventInput.model_validate(bad)


# --- requiredness + four-state enum (Agent 4 input) --------------------------
def test_evidence_required_fields_and_four_states():
    valid = {
        "evidence_id": "ev1", "event_id": "e1", "source_url": "https://x",
        "verification_status": "verified", "source_reliability": 0.9,
        "published_at": "2026-01-01T00:00:00Z",
    }
    for status in ("verified", "partially_supported", "pending", "contradicted"):
        EvidenceInput.model_validate({**valid, "verification_status": status})
    with pytest.raises(Exception):
        EvidenceInput.model_validate({**valid, "verification_status": "bogus"})
    for required in ("evidence_id", "event_id", "source_url", "verification_status", "source_reliability", "published_at"):
        bad = {k: v for k, v in valid.items() if k != required}
        with pytest.raises(Exception):
            EvidenceInput.model_validate(bad)


# --- frozen output field types ----------------------------------------------
def test_output_field_types_frozen():
    data = CorporateAssessmentResponse.model_validate(
        json.loads((DATA / "corporate_agent5_output_example.mock.json").read_text(encoding="utf-8"))
    )
    assert isinstance(data.risk_score, float)
    assert isinstance(data.risk_level, str)
    assert isinstance(data.schema_version, str)
    assert isinstance(data.entity_id, str)
    assert isinstance(data.errors, list)
    assert isinstance(data.created_at, datetime)
    assert isinstance(data.dimension_scores, list)
    assert isinstance(data.evidence_confidence, EvidenceConfidenceResult)
    for d in data.dimension_scores:
        assert isinstance(d, DimensionScoreResult)
        assert d.dimension_id and d.dimension_name and d.status in ("available", "unavailable")


# --- JSON examples stay in sync with the frozen contract --------------------
def test_json_examples_match_frozen_contract():
    TypeAdapter(list[RiskEventInput]).validate_python(
        json.loads((DATA / "corporate_agent3_event_example.mock.json").read_text(encoding="utf-8"))
    )
    TypeAdapter(list[EvidenceInput]).validate_python(
        json.loads((DATA / "corporate_agent4_evidence_example.mock.json").read_text(encoding="utf-8"))
    )
    CorporateAssessmentResponse.model_validate(
        json.loads((DATA / "corporate_agent5_output_example.mock.json").read_text(encoding="utf-8"))
    )
