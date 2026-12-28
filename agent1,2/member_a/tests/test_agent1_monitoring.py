from __future__ import annotations

from pathlib import Path

import httpx

from member_a.agents.information_monitoring.repository import MonitoringRepository
from member_a.agents.information_monitoring.scheduler import build_scheduler
from member_a.agents.information_monitoring.service import MonitoringService
from member_a.tests.helpers import (
    PROJECT_ROOT,
    feed_document,
    source_config,
    watch_profile,
    write_feed,
)
from shared.schemas.monitoring import SourceHealthStatus, SourceType


def test_initial_run_is_idempotent_and_detects_changes(
    tmp_path: Path,
    closeables: list[object],
) -> None:
    feed = tmp_path / "feed.json"
    write_feed(
        feed,
        [
            feed_document(
                "item-1",
                "星河智能发布年度业绩预告",
                "星河智能发布年度业绩预告，股票代码 MOCK-0001.XSHG。",
            ),
            feed_document(
                "item-2",
                "智能制造行业观察",
                "智能制造行业观察：供应链数字化进入新阶段。",
            ),
        ],
    )
    service = MonitoringService(
        MonitoringRepository(f"sqlite:///{(tmp_path / 'agent1.db').as_posix()}"),
        project_root=PROJECT_ROOT,
        sources=[source_config("test_news", str(feed))],
        seed_targets=[watch_profile(company_names=["星河智能"])],
    )
    closeables.append(service)

    first = service.run_once()
    assert first.status.value == "success"
    assert first.counts.new_documents == 2
    assert len(first.changes) == 2
    assert {change.change_type.value for change in first.changes} == {"new"}
    assert service.list_sources()[0].health_status == SourceHealthStatus.HEALTHY
    assert service.coverage().coverage_ratio == 1.0

    second = service.run_once()
    assert second.status.value == "success"
    assert second.counts.new_documents == 0
    assert second.counts.updated_documents == 0
    assert second.counts.unchanged_documents == 2
    assert second.changes == []

    document_before = service.repository.find_document_by_identity(
        "test_news", "item-1"
    )
    assert document_before is not None
    assert len(service.list_document_revisions(document_before.document_id)) == 1

    write_feed(
        feed,
        [
            feed_document(
                "item-1",
                "星河智能发布年度业绩预告（更正）",
                "更正后的公告：星河智能发布年度业绩预告，新增风险提示。",
            ),
            feed_document(
                "item-2",
                "智能制造行业观察",
                "智能制造行业观察：供应链数字化进入新阶段。",
            ),
            feed_document(
                "item-3",
                "星河智能收到监管关注函",
                "星河智能收到监管关注函，相关事项正在核实。",
                published_at="2024-12-31T09:00:00+08:00",
            ),
        ],
    )
    third = service.run_once()
    assert third.status.value == "success"
    assert third.counts.new_documents == 1
    assert third.counts.updated_documents == 1
    assert third.counts.unchanged_documents == 1
    assert len(third.changes) == 2

    updated_change = next(
        item for item in third.changes if item.change_type.value == "updated"
    )
    assert updated_change.changed_fields == ["title", "content"]
    assert updated_change.previous_revision_id is not None

    revisions = service.list_document_revisions(document_before.document_id)
    assert [item.revision_no for item in revisions] == [1, 2]
    assert "更正后的公告" in revisions[1].content
    assert "更正后的公告" not in revisions[0].content
    assert revisions[1].changed_fields == ["title", "content"]

    new_change = next(
        item for item in third.changes if item.change_type.value == "new"
    )
    late_arrival = service.get_document(new_change.document_id)
    assert late_arrival.source_item_id == "item-3"
    assert late_arrival.published_at is not None
    assert late_arrival.published_at.year == 2024
    assert service.list_sources()[0].last_document_count == 3


def test_source_failure_is_isolated_and_tracked(
    tmp_path: Path,
    closeables: list[object],
) -> None:
    feed = tmp_path / "valid.json"
    write_feed(
        feed,
        [
            feed_document(
                "valid-1",
                "星河智能公告",
                "星河智能发布公告。",
            )
        ],
    )
    service = MonitoringService(
        MonitoringRepository(f"sqlite:///{(tmp_path / 'agent1.db').as_posix()}"),
        project_root=PROJECT_ROOT,
        sources=[
            source_config("test_valid", str(feed)),
            source_config("test_missing", str(tmp_path / "does-not-exist.json")),
        ],
    )
    closeables.append(service)

    run = service.run_once()
    assert run.status.value == "partial"
    assert run.counts.failed_sources == 1
    assert run.counts.new_documents == 1
    assert {item.source_id: item.status for item in run.source_results} == {
        "test_valid": "success",
        "test_missing": "failed",
    }
    assert any(item.code == "source_unavailable" for item in run.errors)

    missing_health = service.get_source("test_missing")
    assert missing_health.health_status == SourceHealthStatus.FAILED
    assert missing_health.consecutive_failures == 1
    assert missing_health.last_error is not None
    assert missing_health.last_error.code == "source_unavailable"
    assert service.get_source("test_valid").health_status == SourceHealthStatus.HEALTHY

    coverage = service.coverage()
    assert coverage.enabled_sources == 2
    assert coverage.covered_sources == 1
    assert coverage.failed_sources == 1
    assert coverage.coverage_ratio == 0.5
    assert len(service.list_documents(limit=10)[0]) == 1


def test_target_upsert_rebuilds_retrieval_links(
    tmp_path: Path,
    closeables: list[object],
) -> None:
    feed = tmp_path / "feed.json"
    write_feed(
        feed,
        [
            feed_document("name", "星河智能发布公告", "星河智能发布公告。"),
            feed_document("keyword", "年度业绩预告", "某公司发布年度业绩预告。"),
            feed_document("code", "公司公告", "股票代码 MOCK-0001.XSHG。"),
            feed_document("excluded", "星河智能招聘广告", "星河智能招聘广告。"),
            feed_document("other", "其他行业新闻", "其他行业新闻。"),
        ],
    )
    service = MonitoringService(
        MonitoringRepository(f"sqlite:///{(tmp_path / 'agent1.db').as_posix()}"),
        project_root=PROJECT_ROOT,
        sources=[source_config("test_news", str(feed))],
    )
    closeables.append(service)

    service.run_once()
    docs_before, total_before = service.list_documents(target_id="target_rebuilt", limit=20)
    assert total_before == 0
    assert docs_before == []

    profile = watch_profile(
        target_id="target_rebuilt",
        company_names=["星河智能"],
        stock_codes=["MOCK-0001.XSHG"],
        industry=None,
        keywords_include=["业绩预告"],
        keywords_exclude=["招聘广告"],
    )
    created = service.upsert_target(profile)
    assert created.version == 1

    docs, total = service.list_documents(target_id="target_rebuilt", limit=20)
    assert total == 3
    by_item = {doc.source_item_id: doc for doc in docs}
    assert set(by_item) == {"name", "keyword", "code"}
    assert all("target_rebuilt" in doc.retrieval_target_ids for doc in docs)
    assert by_item["name"].matched_keywords
    assert service.upsert_target(profile).version == 2


def test_scheduler_builds_jobs_for_enabled_sources(
    tmp_path: Path,
    closeables: list[object],
) -> None:
    service = MonitoringService(
        MonitoringRepository(f"sqlite:///{(tmp_path / 'agent1.db').as_posix()}"),
        project_root=PROJECT_ROOT,
        sources=[
            source_config("test_enabled", str(tmp_path / "enabled.json")),
            source_config(
                "test_disabled",
                str(tmp_path / "disabled.json"),
                enabled=False,
            ),
        ],
    )
    closeables.append(service)
    scheduler = build_scheduler(service)
    jobs = scheduler.get_jobs()
    assert [job.id for job in jobs] == ["agent1:test_enabled"]


def test_json_feed_and_rss_adapters(
    tmp_path: Path,
    closeables: list[object],
) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/json":
            return httpx.Response(
                200,
                json={
                    "documents": [
                        {
                            "source_item_id": "json-1",
                            "url": "https://example.invalid/json/1",
                            "title": "星河智能JSON公告",
                            "content": "星河智能发布JSON公告。",
                            "published_at": "2025-01-15T09:00:00+08:00",
                            "language": "zh",
                        }
                    ]
                },
            )
        if request.url.path == "/rss":
            return httpx.Response(
                200,
                text=(
                    "<rss><channel><item>"
                    "<title>星河智能RSS公告</title>"
                    "<link>https://example.invalid/rss/1</link>"
                    "<guid>rss-1</guid>"
                    "<description>&lt;p&gt;星河智能发布RSS公告。&lt;/p&gt;</description>"
                    "<pubDate>Wed, 15 Jan 2025 09:00:00 GMT</pubDate>"
                    "</item></channel></rss>"
                ),
                headers={"content-type": "application/rss+xml"},
            )
        return httpx.Response(404)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    closeables.append(client)
    service = MonitoringService(
        MonitoringRepository(f"sqlite:///{(tmp_path / 'agent1.db').as_posix()}"),
        project_root=PROJECT_ROOT,
        sources=[
            source_config(
                "test_json",
                "https://example.invalid/json",
                adapter="json_feed",
                source_type=SourceType.NEWS,
            ),
            source_config(
                "test_rss",
                "https://example.invalid/rss",
                adapter="rss",
                source_type=SourceType.ANNOUNCEMENT,
            ),
        ],
        client=client,
    )
    closeables.append(service)

    run = service.run_once()
    assert run.status.value == "success"
    assert run.counts.new_documents == 2
    docs, total = service.list_documents(limit=20)
    assert total == 2
    by_source = {doc.source.source_id: doc for doc in docs}
    assert by_source["test_json"].title == "星河智能JSON公告"
    assert by_source["test_rss"].title == "星河智能RSS公告"
    assert "<p>" not in by_source["test_rss"].content
    assert "星河智能发布RSS公告" in by_source["test_rss"].content
    assert by_source["test_rss"].published_at is not None

