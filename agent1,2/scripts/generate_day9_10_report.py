from __future__ import annotations

import json
import os
import platform
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from member_a.agents.entity_intelligence.factory import (  # noqa: E402
    load_entities,
    load_relationships,
)
from member_a.agents.entity_intelligence.repository import EntityRepository  # noqa: E402
from member_a.agents.entity_intelligence.service import (  # noqa: E402
    EntityIntelligenceService,
)
from member_a.agents.information_monitoring.factory import (  # noqa: E402
    load_sources,
    load_watch_profiles,
)
from member_a.agents.information_monitoring.repository import (  # noqa: E402
    MonitoringRepository,
)
from member_a.agents.information_monitoring.service import MonitoringService  # noqa: E402
from shared.schemas.monitoring import (  # noqa: E402
    MonitoringDocument,
    SourceMetadata,
    SourceType,
)

INITIAL_FEEDS = {
    "mock_news": "shared/mock_data/feeds/news_initial.json",
    "mock_announcements": "shared/mock_data/feeds/announcements_initial.json",
    "mock_regulator": "shared/mock_data/feeds/regulator_initial.json",
}
CHANGED_FEEDS = {
    "mock_news": "shared/mock_data/feeds/news_new.json",
    "mock_announcements": "shared/mock_data/feeds/announcements_changed.json",
}
NOW = datetime(2025, 2, 1, 8, 0, tzinfo=timezone.utc)
TARGET_IDS = ["ent_xinghe_001", "ent_xinghe_002"]


def make_document(document_id: str, text: str) -> MonitoringDocument:
    return MonitoringDocument(
        document_id=document_id,
        revision_id=f"rev_{document_id}",
        revision_no=1,
        source=SourceMetadata(
            source_id="evaluation",
            source_name="Labeled evaluation set",
            source_type=SourceType.NEWS,
        ),
        title="评估案例",
        content=text,
        published_at=NOW,
        fetched_at=NOW,
        url=f"https://example.invalid/evaluation/{document_id}",
        canonical_url=f"https://example.invalid/evaluation/{document_id}",
        source_item_id=document_id,
        content_hash="evaluation",
        language="zh",
        created_at=NOW,
        updated_at=NOW,
    )


def run_pytest() -> dict[str, object]:
    env = dict(os.environ)
    env["PYTHONUTF8"] = "1"
    command = [sys.executable, "-m", "pytest", "-q"]
    completed = subprocess.run(
        command,
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
        check=False,
    )
    lines = [line.strip() for line in completed.stdout.splitlines() if line.strip()]
    summary = lines[-1] if lines else (completed.stderr.strip() or "no output")
    return {
        "command": " ".join(command),
        "returncode": completed.returncode,
        "summary": summary,
    }


def main() -> None:
    generated_at = datetime.now(timezone.utc)
    with TemporaryDirectory() as temporary:
        temp_dir = Path(temporary)
        feed_paths: dict[str, Path] = {}
        sources = []
        for source in load_sources(ROOT / "shared/mock_data/sources.json"):
            target = temp_dir / f"{source.source_id}.json"
            shutil.copyfile(ROOT / INITIAL_FEEDS[source.source_id], target)
            feed_paths[source.source_id] = target
            sources.append(source.model_copy(update={"endpoint": str(target)}))

        agent1 = MonitoringService(
            MonitoringRepository(f"sqlite:///{(temp_dir / 'agent1.db').as_posix()}"),
            project_root=ROOT,
            sources=sources,
            seed_targets=load_watch_profiles(
                ROOT / "shared/mock_data/watch_profiles.json"
            ),
        )
        agent2 = EntityIntelligenceService(
            EntityRepository(f"sqlite:///{(temp_dir / 'agent2.db').as_posix()}"),
            seed_entities=load_entities(ROOT / "shared/mock_data/entities.json"),
            seed_relationships=load_relationships(
                ROOT / "shared/mock_data/relationships.json"
            ),
        )
        try:
            first_started = time.perf_counter()
            first_run = agent1.run_once()
            first_finished = time.perf_counter()

            for source_id, relative_path in CHANGED_FEEDS.items():
                shutil.copyfile(ROOT / relative_path, feed_paths[source_id])

            second_started = time.perf_counter()
            second_run = agent1.run_once()
            second_finished = time.perf_counter()
            coverage = agent1.coverage()

            expected_counts = {
                "new_documents": 2,
                "updated_documents": 1,
                "unchanged_documents": 2,
            }
            observed_counts = {
                "new_documents": second_run.counts.new_documents,
                "updated_documents": second_run.counts.updated_documents,
                "unchanged_documents": second_run.counts.unchanged_documents,
            }
            incremental_ok = (
                first_run.counts.new_documents == 6
                and observed_counts == expected_counts
            )

            cases_payload = json.loads(
                (ROOT / "shared/mock_data/evaluation_cases.json").read_text(
                    encoding="utf-8"
                )
            )
            cases = cases_payload["cases"]
            total_pairs = 0
            correct_pairs = 0
            cases_correct = 0
            review_required = 0
            mismatches: list[dict[str, object]] = []
            decision_counts: dict[str, int] = {}

            matching_started = time.perf_counter()
            for case in cases:
                document = make_document(
                    f"evaluation_{case['case_id']}",
                    case["text"],
                )
                batch = agent2.match(document, case["target_entity_ids"])
                actual = {
                    item.target_entity_id: item.decision.value
                    for item in batch.results
                }
                expected = case["expected_decisions"]
                case_correct = actual == expected
                if case_correct:
                    cases_correct += 1
                for target_id, expected_decision in expected.items():
                    total_pairs += 1
                    actual_decision = actual.get(target_id, "missing")
                    decision_counts[actual_decision] = (
                        decision_counts.get(actual_decision, 0) + 1
                    )
                    if actual_decision == expected_decision:
                        correct_pairs += 1
                    else:
                        mismatches.append(
                            {
                                "case_id": case["case_id"],
                                "target_entity_id": target_id,
                                "expected": expected_decision,
                                "actual": actual_decision,
                            }
                        )
                review_required += sum(
                    1 for item in batch.results if item.needs_human_review
                )
            matching_finished = time.perf_counter()

            graph_path = agent2.get_graph_path(
                "ent_xinghe_001",
                "ent_chen_xinghe_001",
                max_depth=1,
            )
            graph_path_ok = (
                graph_path.path_entity_ids
                == ["ent_xinghe_001", "ent_chen_xinghe_001"]
                and abs(graph_path.path_confidence - 0.85) < 1e-9
            )

            extraction_document = make_document(
                "evaluation_relationship_claim",
                "星河智能科技有限公司持有星河智能股份有限公司 5% 股权。",
            )
            extracted = agent2.extract_relationships(
                extraction_document,
                persist=True,
            )
            claim = extracted.relationships[0]
            related_document = make_document(
                "evaluation_indirect_gate",
                "星河智能科技有限公司发布公告。",
            )
            before = {
                item.target_entity_id: item.decision.value
                for item in agent2.match(
                    related_document,
                    TARGET_IDS,
                ).results
            }
            agent2.review_relationship(claim.relationship_id, "accepted")
            after = {
                item.target_entity_id: item.decision.value
                for item in agent2.match(
                    related_document,
                    TARGET_IDS,
                ).results
            }
            gating_ok = (
                before.get("ent_xinghe_001") == "unmatched"
                and after.get("ent_xinghe_001") == "indirect"
            )

            relationships = agent2.list_relationships(include_rejected=True)
            provenance_covered = sum(
                1 for item in relationships if item.evidence
            )
        finally:
            agent1.close()
            agent2.close()

    tests = run_pytest()
    run_counts = {
        "first": {
            "new_documents": first_run.counts.new_documents,
            "updated_documents": first_run.counts.updated_documents,
            "unchanged_documents": first_run.counts.unchanged_documents,
        },
        "second": observed_counts,
    }
    matching_ms = (matching_finished - matching_started) * 1000
    agent1_ms = (
        (first_finished - first_started) + (second_finished - second_started)
    ) * 1000

    metrics = {
        "monitoring_coverage": {
            "value": coverage.coverage_ratio,
            "numerator": coverage.covered_sources,
            "denominator": coverage.enabled_sources,
        },
        "entity_matching_accuracy": {
            "value": correct_pairs / total_pairs if total_pairs else 0.0,
            "numerator": correct_pairs,
            "denominator": total_pairs,
        },
        "entity_matching_case_accuracy": {
            "value": cases_correct / len(cases) if cases else 0.0,
            "numerator": cases_correct,
            "denominator": len(cases),
        },
        "graph_provenance_coverage": {
            "value": provenance_covered / len(relationships) if relationships else 0.0,
            "numerator": provenance_covered,
            "denominator": len(relationships),
        },
        "agent1_scenario_latency_ms": round(agent1_ms, 2),
        "entity_matching_latency_ms": round(matching_ms, 2),
        "review_required_pairs": review_required,
    }
    payload = {
        "generated_at": generated_at.isoformat(),
        "scope": "Fraud Radar 2.0 member A, Day 1-10",
        "environment": {
            "python": platform.python_version(),
            "platform": platform.platform(),
        },
        "tests": tests,
        "metrics": metrics,
        "datasets": {
            "monitoring_sources": coverage.total_sources,
            "evaluation_cases": len(cases),
            "evaluation_target_pairs": total_pairs,
        },
        "scenario": {
            "first_run": run_counts["first"],
            "second_run": run_counts["second"],
            "expected_second_run": expected_counts,
            "incremental_counts_ok": incremental_ok,
            "decision_distribution": decision_counts,
            "mismatches": mismatches,
            "graph_path_expected_ok": graph_path_ok,
            "pending_relation_gating_ok": gating_ok,
        },
        "out_of_scope": [
            "Event Detection Precision: member B",
            "Evidence Verification Accuracy: member B",
            "Risk Scoring Consistency: member C",
            "Alert Precision: member C",
        ],
    }

    report_dir = ROOT / "member_a" / "reports"
    report_dir.mkdir(parents=True, exist_ok=True)
    json_path = report_dir / "day9_10_metrics.json"
    markdown_path = report_dir / "day9_10_test_report.md"

    json_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    test_summary = tests["summary"]
    test_status = "通过" if tests["returncode"] == 0 else "失败"
    mismatch_text = (
        "无"
        if not mismatches
        else "; ".join(
            f"{item['case_id']}/{item['target_entity_id']}: "
            f"{item['expected']} → {item['actual']}"
            for item in mismatches
        )
    )
    markdown = f"""# Fraud Radar 2.0 · 成员 A Day 9–10 测试报告

生成时间：{generated_at.isoformat()}  
Python：{platform.python_version()}  
平台：{platform.platform()}

## 1. 测试范围

本报告覆盖成员 A 的独立能力：信息采集与增量监测、来源覆盖、企业实体匹配、企业关系图谱与间接关联。

成员 B 的事件检测、证据验证，以及成员 C 的风险评分、预警指标不在本报告测量范围内，避免把 A 的测试结果误写成全系统结果。

## 2. 自动化测试

- 命令：`{tests['command']}`
- 结果：`{test_summary}`
- 状态：**{test_status}**

## 3. 评估数据集

- 信息源：{coverage.total_sources} 个 Mock 来源
- 人工标注案例：{len(cases)} 个
- 目标企业判断对：{total_pairs} 个
- 数据集性质：合成测试集，用于验证契约和确定性规则，不代表真实市场准确率。

## 4. 核心指标

| 指标 | 结果 | 计算方式 | 说明 |
|---|---:|---|---|
| Monitoring Coverage | {coverage.coverage_ratio * 100:.1f}% | {coverage.covered_sources}/{coverage.enabled_sources} | 成功覆盖的启用来源 / 启用来源 |
| Entity Matching Accuracy | {correct_pairs / total_pairs * 100:.1f}% | {correct_pairs}/{total_pairs} | 目标企业判断对与人工标注一致的比例 |
| Entity Matching Case Accuracy | {cases_correct / len(cases) * 100:.1f}% | {cases_correct}/{len(cases)} | 每个案例内所有目标判断均正确才算正确 |
| Graph Provenance Coverage | {provenance_covered / len(relationships) * 100:.1f}% | {provenance_covered}/{len(relationships)} | 带来源/引文证据的关系占比 |
| A 范围采集运行耗时 | {metrics['agent1_scenario_latency_ms']:.2f} ms | 两次 Mock 采集 | 本地临时数据库，不含网络耗时 |
| A 范围实体匹配耗时 | {metrics['entity_matching_latency_ms']:.2f} ms | {len(cases)} 个案例 | 本地临时数据库，不含 LLM/网络 |

## 5. 场景结果

### Agent 1 增量监测

| 运行 | 新增 | 更新 | 未变化 |
|---|---:|---:|---:|
| 第一次 | {run_counts['first']['new_documents']} | {run_counts['first']['updated_documents']} | {run_counts['first']['unchanged_documents']} |
| 第二次 | {run_counts['second']['new_documents']} | {run_counts['second']['updated_documents']} | {run_counts['second']['unchanged_documents']} |

- 预期第二次：新增 2、更新 1、未变化 2。
- 增量统计符合预期：**{'是' if incremental_ok else '否'}**

### Agent 2 匹配与图谱

- 决策分布：`{json.dumps(decision_counts, ensure_ascii=False)}`
- 标记人工复核的匹配数：{review_required}
- 不匹配明细：{mismatch_text}
- 已知关系路径（星河智能股份有限公司 → 陈星河）符合预期：**{'是' if graph_path_ok else '否'}**
- 待复核关系不参与间接匹配、复核后产生 `indirect`：**{'通过' if gating_ok else '未通过'}**

## 6. 指标边界

- `Monitoring Coverage` 是“已配置且启用的来源覆盖率”，不是全网信息覆盖率。
- `Entity Matching Accuracy` 是合成标注集上的决策一致率，样本量和覆盖分布有限。
- 当前未测量事件、证据、风险评分和告警指标；这些归属成员 B/C。
- 延迟是本地临时 SQLite 环境下的 A 范围测量，不能替代生产环境或全链路延迟。

## 7. 产物

- 结构化指标：[day9_10_metrics.json](day9_10_metrics.json)
- 报告生成脚本：`scripts/generate_day9_10_report.py`
"""

    markdown_path.write_text(markdown, encoding="utf-8")
    print(f"Wrote {markdown_path}")
    print(f"Wrote {json_path}")
    print(f"Tests: {test_summary}")


if __name__ == "__main__":
    main()
