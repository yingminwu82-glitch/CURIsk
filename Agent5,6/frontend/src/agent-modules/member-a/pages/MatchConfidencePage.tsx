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
import { useMemberATranslate } from "../i18n";

const decisionOrder = ["direct", "indirect", "ambiguous", "unmatched"];

export function MatchConfidencePage() {
  const t = useMemberATranslate();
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
                item.seriesName === t("Average confidence")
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
          name: t("Count"),
          minInterval: 1,
          splitLine: { lineStyle: { color: "#eef2f7" } },
          nameTextStyle: { color: "#64748b" },
          axisLabel: { color: "#64748b" },
        },
        {
          type: "value",
          name: t("Average confidence"),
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
          name: t("Count"),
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
          name: t("Average confidence"),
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
  }, [stats, t]);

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
        <div className="muted small">{types || t("relationship path")}</div>
      </div>
    );
  }

  return (
    <section className="page-shell">
      <header className="page-header">
        <div>
          <p className="eyebrow">{t("Agent 2 · Entity Intelligence")}</p>
          <h1>{t("Entity Matching Confidence")}</h1>
          <p className="page-subtitle">
            {t("Match decisions, confidence, evidence and human-review flags for documents and target companies.")}
          </p>
        </div>
        <button
          className="button"
          onClick={() => setReloadKey((value) => value + 1)}
          disabled={loading}
        >
          {t("Refresh data")}
        </button>
      </header>

      {loading && !matchList ? (
        <LoadingState label={t("Loading entity match results…")} />
      ) : error && !matchList ? (
        <ErrorState message={error} onRetry={() => setReloadKey((value) => value + 1)} />
      ) : !latestMatches.length ? (
        <EmptyState
          title={t("No entity match results yet")}
          description={t("Run scripts/prepare_dashboard_demo.py, or run a match through Agent 2's /api/v1/entities/match and refresh.")}
        />
      ) : (
        <>
          <div className="stat-grid five">
            <StatCard
              label={t("Latest match pairs")}
              value={stats.total}
              hint={t("Deduplicated by document + revision + target")}
              accent="blue"
            />
            <StatCard
              label={t("Direct matches")}
              value={stats.counts.direct ?? 0}
              hint={t("Unique name, identifier or confirmed alias")}
              accent="green"
            />
            <StatCard
              label={t("Indirect associations")}
              value={stats.counts.indirect ?? 0}
              hint={t("Through accepted relationship paths")}
              accent="blue"
            />
            <StatCard
              label={t("Ambiguous matches")}
              value={stats.counts.ambiguous ?? 0}
              hint={t("Same-name companies need confirmation")}
              accent="amber"
            />
            <StatCard
              label={t("Needs human review")}
              value={stats.review}
              hint={t("Review flags in the displayed results")}
              accent="red"
            />
          </div>

          <div className="card chart-card">
            <div className="card-heading">
              <div>
                <h2>{t("Match decisions & average confidence")}</h2>
                <p>{t("Bars show result counts; the line shows average confidence per decision.")}</p>
              </div>
            </div>
            <EChart option={chartOption} height={330} />
          </div>

          <div className="card table-card">
            <div className="card-heading">
              <div>
                <h2>{t("Match details")}</h2>
                <p>
                  {documents
                    ? t("Linked Agent 1 documents: {n}.", { n: documents.items.length })
                    : t("Agent 1 document list unavailable; showing document IDs only.")}
                </p>
              </div>
              <div className="toolbar">
                <input
                  className="input"
                  value={search}
                  onChange={(event) => setSearch(event.target.value)}
                  placeholder={t("Search documents or companies")}
                />
                <select
                  className="select"
                  value={decisionFilter}
                  onChange={(event) => setDecisionFilter(event.target.value)}
                >
                  <option value="all">{t("All decisions")}</option>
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
                    <th>{t("Document")}</th>
                    <th>{t("Target company")}</th>
                    <th>{t("Decision")}</th>
                    <th>{t("Confidence")}</th>
                    <th>{t("Relation path")}</th>
                    <th>{t("Review")}</th>
                    <th>{t("Time")}</th>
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
                            {document?.title || t("Document {id}", { id: item.document_id.slice(0, 12) })}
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
                              <Badge tone="amber">{t("Needs review")}</Badge>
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
              <div className="inline-empty">{t("No matching results for the current filters.")}</div>
            ) : null}
          </div>
        </>
      )}
    </section>
  );
}
