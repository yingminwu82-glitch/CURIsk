from __future__ import annotations

import json
import os
from pathlib import Path

from shared.schemas.entity import EntityCreate, Relationship

from .repository import EntityRepository
from .service import EntityIntelligenceService

PROJECT_ROOT = Path(__file__).resolve().parents[3]


def load_entities(path: Path) -> list[EntityCreate]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(payload, dict):
        payload = payload.get("entities", [])
    if not isinstance(payload, list):
        raise ValueError("entities JSON must be a list or an object with an entities list")
    return [EntityCreate.model_validate(item) for item in payload]


def load_relationships(path: Path) -> list[Relationship]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(payload, dict):
        payload = payload.get("relationships", [])
    if not isinstance(payload, list):
        raise ValueError(
            "relationships JSON must be a list or an object with a relationships list"
        )
    return [Relationship.model_validate(item) for item in payload]


def _env_bool(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def build_default_service(
    *,
    seed_entities: bool | None = None,
    seed_relationships: bool | None = None,
) -> EntityIntelligenceService:
    project_root = Path(
        os.getenv("AGENT2_PROJECT_ROOT", str(PROJECT_ROOT))
    ).resolve()
    database_url = os.getenv("AGENT2_DATABASE_URL")
    if not database_url:
        database_url = (
            "sqlite://"
            if os.getenv("VERCEL") or os.getenv("VERCEL_ENV")
            else f"sqlite:///{(project_root / 'data' / 'agent2.db').as_posix()}"
        )
    entities_file = Path(
        os.getenv("AGENT2_ENTITIES_FILE", "shared/mock_data/entities.json")
    )
    if not entities_file.is_absolute():
        entities_file = project_root / entities_file
    should_seed_entities = (
        _env_bool("AGENT2_SEED_MOCK_ENTITIES", True)
        if seed_entities is None
        else seed_entities
    )
    entity_seeds = load_entities(entities_file) if should_seed_entities else []

    relationships_file = Path(
        os.getenv("AGENT2_RELATIONSHIPS_FILE", "shared/mock_data/relationships.json")
    )
    if not relationships_file.is_absolute():
        relationships_file = project_root / relationships_file
    should_seed_relationships = (
        _env_bool("AGENT2_SEED_MOCK_RELATIONSHIPS", True)
        if seed_relationships is None
        else seed_relationships
    )
    relationship_seeds = (
        load_relationships(relationships_file)
        if should_seed_relationships
        else []
    )
    repository = EntityRepository(database_url)
    return EntityIntelligenceService(
        repository,
        seed_entities=entity_seeds or None,
        seed_relationships=relationship_seeds or None,
    )
