import type { EChartsOption } from "echarts";
import { useEffect, useMemo, useState } from "react";
import { getAgent1, getAgent2 } from "../api";
import { Badge } from "../components/Badge";
import { EChart } from "../components/EChart";
import { StatCard } from "../components/StatCard";
import { EmptyState, ErrorState, LoadingState } from "../components/StateViews";
import type {
  DocumentList,
  EntityMatchList,
  EntityMatchResult,
  EntityProfile,
} from "../types";
import {
  decisionColors,
  decisionLabels,
  formatDateTime,
  formatPercent,
  relationshipLabel,
} from "../utils";

const decisionOrder = ["direct", "indirect", "ambiguous", "unmatched"];

export function MatchConfidencePage() {
  const [matchList, setMatchList] = useState<EntityMatchList | null>(null);
  const [entities, setEntities] = useState<EntityProfile[]>([]);
  const [documents, setDocuments] = useState<DocumentList | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [reloadKey, setReloadKey] = useState(0);
  const [decisionFilter, setDecisionFilter] = useState("all");
  const [search, setSearch] = useState("");

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError(null);
    Promise.all([
      getAgent2<EntityMatchList>("/api/v1/matches", { limit: 200 }),
      getAgent2<EntityProfile[]>("/api/v1/entities"),
      getAgent1<DocumentList>("/api/v1/documents", { limit: 300 }).catch(() => null),
    ])
      .then(([matches, entityList, documentList]) => {
        if (!active) {
          return;
        }
        setMatchList(matches);
        setEntities(entityList);
        setDocuments(documentList);
      })
      .catch((reason) => {
        if (active) {
          setError(reason instanceof Error ? reason.message : String(reason));
        }
      })
      .finally(() => {
        if (active) {
          setLoading(false);
        }
      });
    return () => {
      active = false;
    };
  }, [reloadKey]);

  const latestMatches = useMemo(() => {
    const items = matchList?.items ?? [];
    const sorted = [...items].sort(
      (left, right) =>
        new Date(right.created_at).getTime() - new Date(left.created_at).getTime(),
    );
    const seen = new Set<string>();
    return sorted.filter((item) => {
      const key = `${item.document_id}:${item.revision_id}:${item.target_entity_id}`;
      if (seen.has(key)) {
        return false;
      }
      seen.add(key);
      return true;
    });
  }, [matchList]);

  const entityMap = useMemo(
    () => new Map(entities.map((item) => [item.entity_id, item])),
    [entities],
  );
  const documentMap = useMemo(
    () => new Map((documents?.items ?? []).map((item) => [item.document_id, item])),
    [documents],
  );

  const stats = useMemo(() => {
    const counts: Record<string, number> = {};
    const confidenceSums: Record<string, number> = {};
    for (const item of latestMatches) {
      counts[item.decision] = (counts[item.decision] ?? 0) + 1;
      confidenceSums[item.decision] =
        (confidenceSums[item.decision] ?? 0) + item.match_confidence;
    }
    return {
      total: latestMatches.length,
      counts,
      averages: Object.fromEntries(
        Object.keys(confidenceSums).map((key) => [
          key,
          confidenceSums[key] / counts[key],
        ]),
      ) as Record<string, number>,
      review: latestMatches.filter((item) => item.needs_human_review).length,
    };
  }, [latestMatches]);

  const chartOption = useMemo<EChartsOption>(() => {
    return {
      tooltip: {
        trigger: "axis",
        formatter: (params: any) => {
          const rows = Array.isArray(params) ? params : [params];
          if (!rows.length) {
            return "";
          }
          const decision = rows[0].axisValue;
          const lines = rows.map(
            (item: any) =>
              `${item.marker}${item.seriesName}: ${
                item.seriesName === "平均置信度"
                  ? formatPercent(item.value)
                  : item.value
              }`,
          );
          return `${decisionLabels[decision] || decision}<br/>${lines.join("<br/>")}`;
        },
      },
      legend: {
        top: 0,
        icon: "circle",
        itemWidth: 10,
        itemHeight: 10,
        textStyle: { color: "#64748b", fontSize: 12 },
      },
      grid: { left: 52, right: 56, top: 48, bottom: 34 },
      xAxis: {
        type: "category",
        data: decisionOrder,
        axisLabel: {
          color: "#64748b",
          formatter: (value: string) => decisionLabels[value] || value,
        },
        axisLine: { lineStyle: { color: "#cbd5e1" } },
      },
      yAxis: [
        {
          type: "value",
          name: "数量",
          minInterval: 1,
          splitLine: { lineStyle: { color: "#eef2f7" } },
          nameTextStyle: { color: "#64748b" },
          axisLabel: { color: "#64748b" },
        },
        {
          type: "value",
          name: "平均置信度",
          min: 0,
          max: 1,
          splitLine: { show: false },
          axisLabel: {
            color: "#64748b",
            formatter: (value: number) => `${Math.round(value * 100)}%`,
          },
          nameTextStyle: { color: "#64748b" },
        },
      ],
      series: [
        {
          name: "数量",
          type: "bar",
          barMaxWidth: 38,
          data: decisionOrder.map((decision) => ({
            value: stats.counts[decision] ?? 0,
            itemStyle: {
              color: decisionColors[decision],
              borderRadius: [6, 6, 0, 0],
            },
          })),
        },
        {
          name: "平均置信度",
          type: "line",
          yAxisIndex: 1,
          smooth: true,
          symbolSize: 8,
          lineStyle: { color: "#0f172a", width: 2 },
          itemStyle: { color: "#0f172a" },
          data: decisionOrder.map((decision) => stats.averages[decision] ?? 0),
        },
      ],
    };
  }, [stats]);

  const filteredMatches = useMemo(() => {
    const query = search.trim().toLowerCase();
    return latestMatches.filter((item) => {
      if (decisionFilter !== "all" && item.decision !== decisionFilter) {
        return false;
      }
      if (!query) {
        return true;
      }
      const document = documentMap.get(item.document_id);
      const target = entityMap.get(item.target_entity_id);
      return (
        (document?.title || "").toLowerCase().includes(query) ||
        item.document_id.toLowerCase().includes(query) ||
        (target?.company_name || "").toLowerCase().includes(query) ||
        item.target_entity_id.toLowerCase().includes(query)
      );
    });
  }, [decisionFilter, documentMap, entityMap, latestMatches, search]);

  function renderRelation(item: EntityMatchResult) {
    if (item.decision !== "indirect" || !item.via_entity_ids.length) {
      return <span className="muted">—</span>;
    }
    const via = item.via_entity_ids
      .map((id) => entityMap.get(id)?.company_name || id)
      .join("、");
    const types = item.relationship_path
      .map((step) => relationshipLabel(step.relationship_type))
      .join(" → ");
    return (
      <div>
        <div>{via}</div>
        <div className="muted small">{types || "关系路径"}</div>
      </div>
    );
  }

  return (
    <section className="page-shell">
      <header className="page-header">
        <div>
          <p className="eyebrow">Agent 2 · Entity Intelligence</p>
          <h1>Entity Matching Confidence</h1>
          <p className="page-subtitle">
            文档与企业目标的匹配决策、置信度、证据和人工复核标记。
          </p>
        </div>
        <button
          className="button"
          onClick={() => setReloadKey((value) => value + 1)}
          disabled={loading}
        >
          刷新数据
        </button>
      </header>

      {loading && !matchList ? (
        <LoadingState label="正在读取实体匹配结果…" />
      ) : error && !matchList ? (
        <ErrorState message={error} onRetry={() => setReloadKey((value) => value + 1)} />
      ) : !latestMatches.length ? (
        <EmptyState
          title="还没有实体匹配结果"
          description="运行 scripts/prepare_dashboard_demo.py，或通过 Agent 2 的 /api/v1/entities/match 执行一次匹配后刷新。"
        />
      ) : (
        <>
          <div className="stat-grid five">
            <StatCard
              label="最新匹配对"
              value={stats.total}
              hint="按文档 + 修订 + 目标去重"
              accent="blue"
            />
            <StatCard
              label="直接匹配"
              value={stats.counts.direct ?? 0}
              hint="唯一名称、标识符或确认别名"
              accent="green"
            />
            <StatCard
              label="间接关联"
              value={stats.counts.indirect ?? 0}
              hint="通过已接受关系路径"
              accent="blue"
            />
            <StatCard
              label="歧义匹配"
              value={stats.counts.ambiguous ?? 0}
              hint="需要确认同名企业"
              accent="amber"
            />
            <StatCard
              label="需要人工复核"
              value={stats.review}
              hint="当前展示结果的复核标记"
              accent="red"
            />
          </div>

          <div className="card chart-card">
            <div className="card-heading">
              <div>
                <h2>匹配决策与平均置信度</h2>
                <p>柱状图为结果数量，折线为该决策下的平均置信度。</p>
              </div>
            </div>
            <EChart option={chartOption} height={330} />
          </div>

          <div className="card table-card">
            <div className="card-heading">
              <div>
                <h2>匹配明细</h2>
                <p>
                  {documents
                    ? `已关联 Agent 1 文档 ${documents.items.length} 篇。`
                    : "Agent 1 文档列表不可用，仅显示文档 ID。"}
                </p>
              </div>
              <div className="toolbar">
                <input
                  className="input"
                  value={search}
                  onChange={(event) => setSearch(event.target.value)}
                  placeholder="搜索文档或企业"
                />
                <select
                  className="select"
                  value={decisionFilter}
                  onChange={(event) => setDecisionFilter(event.target.value)}
                >
                  <option value="all">全部决策</option>
                  {decisionOrder.map((decision) => (
                    <option key={decision} value={decision}>
                      {decisionLabels[decision]}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            <div className="table-scroll">
              <table>
                <thead>
                  <tr>
                    <th>文档</th>
                    <th>目标企业</th>
                    <th>决策</th>
                    <th>置信度</th>
                    <th>关联路径</th>
                    <th>复核</th>
                    <th>时间</th>
                  </tr>
                </thead>
                <tbody>
                  {filteredMatches.map((item) => {
                    const document = documentMap.get(item.document_id);
                    const target = entityMap.get(item.target_entity_id);
                    const evidence = item.evidence[0];
                    const tone =
                      item.decision === "direct"
                        ? "green"
                        : item.decision === "indirect"
                          ? "blue"
                          : item.decision === "ambiguous"
                            ? "amber"
                            : "slate";
                    return (
                      <tr key={item.match_id}>
                        <td>
                          <div className="strong-cell">
                            {document?.title || `文档 ${item.document_id.slice(0, 12)}`}
                          </div>
                          <div className="muted mono small">{item.document_id}</div>
                          {evidence ? (
                            <div className="evidence-chip">
                              “{evidence.quote}”
                            </div>
                          ) : null}
                        </td>
                        <td>
                          <div className="strong-cell">
                            {target?.company_name || item.target_entity_id}
                          </div>
                          <div className="muted mono small">{item.target_entity_id}</div>
                        </td>
                        <td>
                          <Badge tone={tone}>
                            {decisionLabels[item.decision] || item.decision}
                          </Badge>
                        </td>
                        <td>
                          <div className="confidence-cell">
                            <div className="confidence-bar">
                              <span
                                style={{
                                  width: `${Math.max(
                                    0,
                                    Math.min(100, item.match_confidence * 100),
                                  )}%`,
                                }}
                              />
                            </div>
                            <span className="mono">
                              {formatPercent(item.match_confidence)}
                            </span>
                          </div>
                        </td>
                        <td>{renderRelation(item)}</td>
                        <td>
                          {item.needs_human_review ? (
                            <div>
                              <Badge tone="amber">需复核</Badge>
                              {item.review_reason ? (
                                <div className="muted small">{item.review_reason}</div>
                              ) : null}
                            </div>
                          ) : (
                            <span className="muted">—</span>
                          )}
                        </td>
                        <td>{formatDateTime(item.created_at)}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
            {!filteredMatches.length ? (
              <div className="inline-empty">没有符合当前筛选条件的匹配结果。</div>
            ) : null}
          </div>
        </>
      )}
    </section>
  );
}
