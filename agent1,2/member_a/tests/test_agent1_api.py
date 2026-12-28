from __future__ import annotations

import time
from pathlib import Path

from fastapi.testclient import TestClient

from member_a.agents.information_monitoring.repository import MonitoringRepository
from member_a.agents.information_monitoring.service import MonitoringService
from member_a.api.agent1 import create_app
from member_a.tests.helpers import (
    PROJECT_ROOT,
    feed_document,
    source_config,
    watch_profile,
    write_feed,
)


def _wait_for_run(client: TestClient, run_id: str) -> dict:
    for _ in range(100):
        response = client.get(f"/api/v1/monitoring/runs/{run_id}")
        assert response.status_code == 200
        payload = response.json()
        if payload["data"]["status"] not in {"queued", "running"}:
            return payload["data"]
        time.sleep(0.05)
    raise AssertionError("Run did not finish in time")


def test_monitoring_api_run_documents_and_errors(
    tmp_path: Path,
    closeables: list[object],
) -> None:
    feed = tmp_path / "feed.json"
    write_feed(
        feed,
        [
            feed_document(
                "api-1",
                "星河智能发布公告",
                "星河智能发布公告，股票代码 MOCK-0001.XSHG。",
            ),
            feed_document(
                "api-2",
                "星河智能行业新闻",
                "星河智能行业新闻。",
            ),
        ],
    )
    service = MonitoringService(
        MonitoringRepository(f"sqlite:///{(tmp_path / 'agent1.db').as_posix()}"),
        project_root=PROJECT_ROOT,
        sources=[source_config("test_news", str(feed))],
        seed_targets=[watch_profile(target_id="target_test")],
    )
    closeables.append(service)
    app = create_app(service)

    with TestClient(app) as client:
        root = client.get("/", follow_redirects=False)
        assert root.status_code == 307
        assert root.headers["location"] == "/docs"
        assert client.get("/favicon.ico").status_code == 204
        assert client.get("/health").json()["data"]["service"] == "agent1"
        cors_health = client.get(
            "/health",
            headers={"Origin": "http://127.0.0.1:5173"},
        )
        assert (
            cors_health.headers.get("access-control-allow-origin")
            == "http://127.0.0.1:5173"
        )

        create_run = client.post(
            "/api/v1/monitoring/runs",
            json={
                "task_id": "task-api-1",
                "target_ids": ["target_test"],
                "source_ids": ["test_news"],
            },
        )
        assert create_run.status_code == 202
        body = create_run.json()
        assert body["schema_version"] == "1.0"
        assert body["task_id"] == "task-api-1"
        assert body["status"] == "success"
        assert body["data"]["run_id"].startswith("run_")
        run = _wait_for_run(client, body["data"]["run_id"])
        assert run["status"] == "success"
        assert run["counts"]["new_documents"] == 2

        runs_response = client.get("/api/v1/monitoring/runs", params={"limit": 10})
        assert runs_response.status_code == 200
        assert runs_response.json()["data"]["total"] >= 1
        assert runs_response.json()["data"]["items"][0]["run_id"] == body["data"]["run_id"]

        docs_response = client.get(
            "/api/v1/documents",
            params={"target_id": "target_test", "limit": 10},
        )
        assert docs_response.status_code == 200
        docs_payload = docs_response.json()["data"]
        assert docs_payload["total"] == 2
        document_id = docs_payload["items"][0]["document_id"]

        document = client.get(f"/api/v1/documents/{document_id}")
        assert document.status_code == 200
        assert document.json()["data"]["source"]["source_id"] == "test_news"

        revisions = client.get(f"/api/v1/documents/{document_id}/revisions")
        assert revisions.status_code == 200
        assert len(revisions.json()["data"]) == 1

        sources = client.get("/api/v1/sources")
        assert sources.status_code == 200
        assert sources.json()["data"][0]["health_status"] == "healthy"

        coverage = client.get("/api/v1/coverage")
        assert coverage.status_code == 200
        assert coverage.json()["data"]["coverage_ratio"] == 1.0

        created_target = client.post(
            "/api/v1/monitoring/targets",
            json={
                "target_id": "target_api_created",
                "label": "API target",
                "company_names": ["星河智能"],
            },
        )
        assert created_target.status_code == 200
        assert created_target.json()["data"]["version"] == 1

        missing_document = client.get("/api/v1/documents/does-not-exist")
        assert missing_document.status_code == 404
        error_body = missing_document.json()
        assert error_body["status"] == "failed"
        assert error_body["errors"][0]["code"] == "not_found"

        unknown_target = client.post(
            "/api/v1/monitoring/runs",
            json={"target_ids": ["missing_target"]},
        )
        assert unknown_target.status_code == 400
        assert unknown_target.json()["errors"][0]["code"] == "unknown_target"

        invalid_profile = client.post(
            "/api/v1/monitoring/targets",
            json={"label": "No include signal"},
        )
        assert invalid_profile.status_code == 422
        assert invalid_profile.json()["errors"][0]["code"] == "validation_error"
