"""Orchestrator task understanding & planning (deterministic rule-based; no LLM required)."""
from __future__ import annotations

TASK_TYPE_LABELS: dict[str, str] = {
    "company_monitoring": "Company Monitoring",
    "corporate_risk_investigation": "Corporate Risk Investigation",
    "regulatory_legal_investigation": "Regulatory & Legal Investigation",
    "recent_risk_changes": "Recent Risk Changes",
    "evidence_verification": "Evidence Verification",
    "full_corporate_intelligence_report": "Full Corporate Intelligence Report",
}

# first matching group wins (order matters: specific before generic)
GOAL_KEYWORDS: list[tuple[str, list[str]]] = [
    ("regulatory_legal_investigation", ["regulat", "legal", "lawsuit", "litigation", "sanction", "compliance", "监管", "法律", "诉讼", "合规"]),
    ("recent_risk_changes", ["recent", "change", "trend", "delta", "变化", "最近", "趋势"]),
    ("evidence_verification", ["evidence", "verify", "verification", "证据", "核验", "验证"]),
    ("full_corporate_intelligence_report", ["full", "report", "intelligence", "完整", "报告", "全景", "尽调"]),
    ("corporate_risk_investigation", ["investigat", "risk", "调查", "风险"]),
]


def classify_goal(goal: str) -> str:
    g = (goal or "").lower()
    for task_type, keywords in GOAL_KEYWORDS:
        if any(k in g for k in keywords):
            return task_type
    return "company_monitoring"


def _collect_plan(reason_prefix: str) -> list[dict]:
    return [
        {"agent": "Agent 1 · Information Monitoring", "action": "collect", "reason": f"{reason_prefix}Gather recent documents from the enabled RSS sources."},
        {"agent": "Agent 2 · Entity Intelligence", "action": "match", "reason": "Match collected documents to the target entity; ambiguous matches go to human review."},
        {"agent": "Agent 3 · Event Detection", "action": "detect", "reason": "Extract and cluster risk events from matched documents."},
        {"agent": "Agent 4 · Evidence Verification", "action": "verify", "reason": "Cross-verify evidence across independent sources (reprints are not independent)."},
        {"agent": "Agent 5 · Corporate Risk Assessment", "action": "assess", "reason": "Recompute the corporate risk assessment from the verified events/evidence."},
        {"agent": "Agent 6 · Impact & Alert", "action": "alert", "reason": "Evaluate alert rules against the new assessment."},
    ]


PLANS: dict[str, list[dict]] = {
    "company_monitoring": _collect_plan("Monitor the company: "),
    "corporate_risk_investigation": _collect_plan("Investigate corporate risk: "),
    "regulatory_legal_investigation": _collect_plan("Investigate regulatory/legal exposure: "),
    "full_corporate_intelligence_report": _collect_plan("Full corporate intelligence: "),
    "recent_risk_changes": [
        {"agent": "Agent 5 · Corporate Risk Assessment", "action": "assess", "reason": "Recompute the latest assessment and compare it with the previous snapshot."},
        {"agent": "Agent 6 · Impact & Alert", "action": "alert", "reason": "Evaluate alert rules for recent risk changes."},
    ],
    "evidence_verification": [
        {"agent": "Agent 4 · Evidence Verification", "action": "verify_existing", "reason": "Re-verify evidence for existing events that have no evidence yet."},
        {"agent": "Agent 5 · Corporate Risk Assessment", "action": "assess", "reason": "Recompute the assessment from verified evidence."},
        {"agent": "Agent 6 · Impact & Alert", "action": "alert", "reason": "Evaluate alert rules."},
    ],
}


def build_plan(task_type: str) -> list[dict]:
    base = PLANS.get(task_type, PLANS["company_monitoring"])
    return [dict(step, step=i + 1) for i, step in enumerate(base)]
