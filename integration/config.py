"""Gateway settings and constants shared with the integration pipeline.

The provisional scoring constants mirror member C's own pipeline:
- ``Agent5,6/backend/app/services/monitoring/pipeline.py`` (VERIFICATION_POINTS)
- ``Agent5,6/backend/app/agents/agent5/services/weights.py`` (DEFAULT_WEIGHTS)
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path

INTEGRATION_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = INTEGRATION_DIR.parent

DIMENSION_KEYS: list[str] = [
    "financial_risk",
    "legal_regulatory_risk",
    "reputation_risk",
    "operational_risk",
    "transaction_risk",
    "cyber_network_risk",
]
PROVISIONAL_VERIFICATION_POINTS: dict[str, float] = {
    "verified": 30.0,
    "partially_supported": 15.0,
    "pending": 5.0,
    "contradicted": 0.0,
}
DEFAULT_WEIGHTS: dict[str, float] = {key: 1 / len(DIMENSION_KEYS) for key in DIMENSION_KEYS}


@dataclass
class GatewaySettings:
    agent1_url: str = "http://127.0.0.1:8101"
    agent2_url: str = "http://127.0.0.1:8102"
    member_b_url: str = "http://127.0.0.1:8130"
    member_c_url: str = "http://127.0.0.1:8000"
    member_b_project_dir: Path = PROJECT_ROOT / "agent 3,4"
    entity_map_path: Path = INTEGRATION_DIR / "entity_map.json"
    state_dir: Path = INTEGRATION_DIR / ".state"
    timeout_seconds: float = 30.0
    health_timeout_seconds: float = 1.5
    run_poll_timeout_seconds: float = 60.0
    run_poll_interval_seconds: float = 0.5

    @classmethod
    def from_env(cls) -> "GatewaySettings":
        env = os.environ
        kwargs: dict = {}
        for field, name in (
            ("agent1_url", "AGENT1_URL"),
            ("agent2_url", "AGENT2_URL"),
            ("member_b_url", "MEMBER_B_URL"),
            ("member_c_url", "MEMBER_C_URL"),
        ):
            if env.get(name):
                kwargs[field] = env[name]
        member_a_service = env.get("CURISK_MEMBER_A_SERVICE_URL", "").rstrip("/")
        member_b_service = env.get("CURISK_MEMBER_B_SERVICE_URL", "").rstrip("/")
        member_c_service = env.get("CURISK_MEMBER_C_SERVICE_URL", "").rstrip("/")
        if member_a_service:
            kwargs["agent1_url"] = f"{member_a_service}/agent1"
            kwargs["agent2_url"] = f"{member_a_service}/agent2"
        if member_b_service:
            kwargs["member_b_url"] = f"{member_b_service}/member-b"
        if member_c_service:
            kwargs["member_c_url"] = member_c_service
        else:
            # Service bindings cannot form a cycle (system -> integration -> system),
            # so the gateway reaches the system service over HTTP. On production the
            # public production domain is used (per-deployment URLs are protected by
            # Vercel Authentication); previews fall back to the deployment URL.
            vercel_host = None
            if env.get("VERCEL_ENV") == "production" and env.get("VERCEL_PROJECT_PRODUCTION_URL"):
                vercel_host = env["VERCEL_PROJECT_PRODUCTION_URL"]
            elif env.get("VERCEL_URL"):
                vercel_host = env["VERCEL_URL"]
            if vercel_host:
                vercel_host = vercel_host.rstrip("/")
                if not vercel_host.startswith(("http://", "https://")):
                    vercel_host = f"https://{vercel_host}"
                kwargs["member_c_url"] = vercel_host
        for field, name in (
            ("member_b_project_dir", "MEMBER_B_PROJECT_DIR"),
            ("entity_map_path", "INTEGRATION_ENTITY_MAP"),
            ("state_dir", "INTEGRATION_STATE_DIR"),
        ):
            if env.get(name):
                kwargs[field] = Path(env[name])
        if not env.get("INTEGRATION_STATE_DIR") and (
            os.getenv("VERCEL") or os.getenv("VERCEL_ENV")
        ):
            kwargs["state_dir"] = Path("/tmp/curisk-integration")
        for field, name in (
            ("timeout_seconds", "INTEGRATION_TIMEOUT_SECONDS"),
            ("health_timeout_seconds", "INTEGRATION_HEALTH_TIMEOUT_SECONDS"),
            ("run_poll_timeout_seconds", "INTEGRATION_RUN_POLL_TIMEOUT_SECONDS"),
        ):
            if env.get(name):
                kwargs[field] = float(env[name])
        return cls(**kwargs)


def load_entity_map(path: str | Path) -> list[dict]:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def resolve_entry(
    entries: list[dict],
    *,
    c_entity_id: str | None = None,
    company_name: str | None = None,
) -> dict | None:
    """Match by C entity id first, then by company name or alias (case-insensitive)."""
    if c_entity_id:
        for entry in entries:
            if entry.get("c_entity_id") == c_entity_id:
                return entry
    if company_name:
        needle = company_name.strip().lower()
        for entry in entries:
            names = [entry.get("company_name") or "", *(entry.get("aliases") or [])]
            if any(name.strip().lower() == needle for name in names if name):
                return entry
    return None
