from datetime import datetime, timezone

from app.agents.agent5.services import events


def raw(event_id, event_type="data_breach", event_time=None, cluster=None):
    return {
        "event_id": event_id,
        "entity_id": "C1",
        "event_type": event_type,
        "event_time": event_time or datetime(2026, 1, 1, tzinfo=timezone.utc),
        "description": "d",
        "event_cluster_id": cluster,
        "evidence_ids": [],
        "structured_attributes": {},
    }


def test_normalize_maps_event_to_dimension():
    norm = events.normalize_events([raw("e1", event_type="lawsuit")])
    assert norm[0].dimension_id == "legal_regulatory_risk"


def test_normalize_unknown_event_type_has_no_dimension():
    norm = events.normalize_events([raw("e1", event_type="mystery_event")])
    assert norm[0].dimension_id is None


def test_deduplicate_removes_duplicate_event_ids():
    out = events.deduplicate_events(events.normalize_events([raw("e1"), raw("e1"), raw("e2")]))
    assert [e.event_id for e in out.kept] == ["e1", "e2"]
    assert len(out.dropped_duplicates) == 1


def test_deduplicate_cluster_keeps_earliest():
    norm = events.normalize_events(
        [
            raw("e1", cluster="C", event_time=datetime(2026, 2, 1, tzinfo=timezone.utc)),
            raw("e2", cluster="C", event_time=datetime(2026, 1, 1, tzinfo=timezone.utc)),
        ]
    )
    out = events.deduplicate_events(norm)
    assert [e.event_id for e in out.kept] == ["e2"]
    assert len(out.dropped_cluster_members) == 1
