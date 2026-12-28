from __future__ import annotations

import json
import os
from pathlib import Path

from shared.schemas.monitoring import SourceConfig, WatchProfileCreate

from .repository import MonitoringRepository
from .service import MonitoringService

PROJECT_ROOT = Path(__file__).resolve().parents[3]


def _read_json(path: Path) -> object:
    return json.loads(path.read_text(encoding="utf-8"))


def _resolve_path(value: str | Path, *, project_root: Path) -> Path:
    path = Path(value)
    if path.is_absolute():
        return path
    return project_root / path


def load_sources(path: Path) -> list[SourceConfig]:
    payload = _read_json(path)
    if isinstance(payload, dict):
        payload = payload.get("sources", [])
    if not isinstance(payload, list):
        raise ValueError("sources JSON must be a list or an object with a sources list")
    return [SourceConfig.model_validate(item) for item in payload]


def load_watch_profiles(path: Path) -> list[WatchProfileCreate]:
    payload = _read_json(path)
    if isinstance(payload, dict):
        payload = payload.get("targets", [])
    if not isinstance(payload, list):
        raise ValueError("watch profiles JSON must be a list or an object with a targets list")
    return [WatchProfileCreate.model_validate(item) for item in payload]


def _env_bool(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def build_default_service(
    *,
    seed_targets: bool | None = None,
) -> MonitoringService:
    project_root = Path(
        os.getenv("AGENT1_PROJECT_ROOT", str(PROJECT_ROOT))
    ).resolve()
    database_url = os.getenv("AGENT1_DATABASE_URL")
    if not database_url:
        database_url = (
            "sqlite://"
            if os.getenv("VERCEL") or os.getenv("VERCEL_ENV")
            else f"sqlite:///{(project_root / 'data' / 'agent1.db').as_posix()}"
        )
    sources_file = _resolve_path(
        os.getenv("AGENT1_SOURCES_FILE", "shared/mock_data/sources.json"),
        project_root=project_root,
    )
    sources = load_sources(sources_file)

    profiles_file = _resolve_path(
        os.getenv("AGENT1_WATCH_PROFILES_FILE", "shared/mock_data/watch_profiles.json"),
        project_root=project_root,
    )
    should_seed = (
        _env_bool("AGENT1_SEED_MOCK_TARGETS", True)
        if seed_targets is None
        else seed_targets
    )
    targets = load_watch_profiles(profiles_file) if should_seed else []
    repository = MonitoringRepository(database_url)
    return MonitoringService(
        repository,
        project_root=project_root,
        sources=sources,
        seed_targets=targets or None,
    )
