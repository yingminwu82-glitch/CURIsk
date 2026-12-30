import type { EChartsOption } from "echarts";
import { useEffect, useMemo, useState } from "react";
import { getAgent2 } from "../api";
import { Badge } from "../components/Badge";
import { EChart } from "../components/EChart";
import { EmptyState, ErrorState, LoadingState } from "../components/StateViews";
import type { EntityProfile, GraphSubgraph, Relationship } from "../types";
import {
  formatFullDateTime,
  formatPercent,
  kindLabels,
  relationshipLabel,
} from "../utils";
import { useMemberATranslate } from "../i18n";

const kindOrder = ["company", "person", "fund", "other"];
const kindColors: Record<string, string> = {
  company: "#2563eb",
  person: "#f59e0b",
  fund: "#7c3aed",
  other: "#64748b",
};
const kindSymbols: Record<string, number> = {
  company: 58,
  person: 46,
  fund: 52,
  other: 42,
};

const reviewLabelKeys: Record<string, string> = {
  accepted: "Accepted",
  pending: "Pending review",
  rejected: "Rejected",
};

function reviewLabel(status: string, t: (key: string) => string): string {
  return t(reviewLabelKeys[status] ?? status);
}

const reviewTones: Record<string, "green" | "amber" | "red" | "slate"> = {
  accepted: "green",
  pending: "amber",
  rejected: "red",
};

function statusTone(status: string) {
  return reviewTones[status] || "slate";
}

function relationColor(status: string): string {
  if (status === "accepted") {
    return "#16a34a";
  }
  if (status === "pending") {
    return "#d97706";
  }
  if (status === "rejected") {
    return "#dc2626";
  }
  return "#64748b";
}

export function RelationshipGraphPage() {
  const t = useMemberATranslate();
  const [entities, setEntities] = useState<EntityProfile[]>([]);
  const [selectedEntityId, setSelectedEntityId] = useState("");
  const [depth, setDepth] = useState(2);
  const [acceptedOnly, setAcceptedOnly] = useState(true);
  const [graph, setGraph] = useState<GraphSubgraph | null>(null);
  const [selectedRelationship, setSelectedRelationship] =
    useState<Relationship | null>(null);
  const [loadingEntities, setLoadingEntities] = useState(true);
  const [loadingGraph, setLoadingGraph] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    let active = true;
    setLoadingEntities(true);
    getAgent2<EntityProfile[]>("/api/v1/entities")
      .then((data) => {
        if (!active) {
          return;
        }
        setEntities(data);
        if (!selectedEntityId && data.length) {
          const preferred =
            data.find((item) => item.entity_id === "ent_xinghe_001") || data[0];
          setSelectedEntityId(preferred.entity_id);
        }
      })
      .catch((reason) => {
        if (active) {
          setError(reason instanceof Error ? reason.message : String(reason));
        }
      })
      .finally(() => {
        if (active) {
          setLoadingEntities(false);
        }
      });
    return () => {
      active = false;
    };
    // selectedEntityId is intentionally read once when entities first arrive.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [reloadKey]);

  useEffect(() => {
    if (!selectedEntityId) {
      return;
    }
    let active = true;
    setLoadingGraph(true);
    setError(null);
    getAgent2<GraphSubgraph>(
      `/api/v1/entities/${encodeURIComponent(selectedEntityId)}/relationships`,
      {
        depth,
        accepted_only: acceptedOnly,
      },
    )
      .then((data) => {
        if (!active) {
          return;
        }
        setGraph(data);
        setSelectedRelationship(data.relationships[0] || null);
      })
      .catch((reason) => {
        if (active) {
          setError(reason instanceof Error ? reason.message : String(reason));
          setGraph(null);
          setSelectedRelationship(null);
        }
      })
      .finally(() => {
        if (active) {
          setLoadingGraph(false);
        }
      });
    return () => {
      active = false;
    };
  }, [acceptedOnly, depth, reloadKey, selectedEntityId]);

  const entityMap = useMemo(
    () => new Map(entities.map((item) => [item.entity_id, item])),
    [entities],
  );

  const chartOption = useMemo(() => {
    const nodes = (graph?.nodes ?? []).map((node) => {
      const categoryIndex = Math.max(0, kindOrder.indexOf(node.entity_kind));
      return {
        id: node.entity_id,
        name: node.company_name,
        category: categoryIndex,
        symbolSize: kindSymbols[node.entity_kind] || 44,
        itemStyle: {
          color: kindColors[node.entity_kind] || kindColors.other,
          borderColor: "#ffffff",
          borderWidth: 2,
          shadowBlur: 12,
          shadowColor: "rgba(15, 23, 42, 0.14)",
        },
        label: {
          show: true,
          position: "bottom",
          color: "#1e293b",
          fontSize: 11,
          fontWeight: 600,
        },
        entity: node,
      };
    });

    const links = (graph?.relationships ?? []).map((relationship, index) => ({
      source: relationship.source_entity_id,
      target: relationship.target_entity_id,
      value: relationship.confidence,
      relation: relationship,
      lineStyle: {
        color: relationColor(relationship.review_status),
        width: Math.max(1.5, relationship.confidence * 3),
        opacity: relationship.review_status === "accepted" ? 0.9 : 0.55,
        curveness: index % 2 === 0 ? 0.12 : -0.12,
      },
      label: {
        show: true,
        formatter: relationshipLabel(relationship.relationship_type),
        color: "#475569",
        fontSize: 10,
        backgroundColor: "rgba(255,255,255,0.82)",
        padding: [2, 4],
        borderRadius: 3,
      },
    }));

    return {
      tooltip: {
        trigger: "item",
        formatter: (params: any) => {
          if (params.dataType === "edge" && params.data?.relation) {
            const relationship = params.data.relation as Relationship;
            const source = entityMap.get(relationship.source_entity_id)?.company_name;
            const target = entityMap.get(relationship.target_entity_id)?.company_name;
            return [
              `<strong>${source || relationship.source_entity_id} → ${
                target || relationship.target_entity_id
              }</strong>`,
              t("Relationship: {value}", { value: relationshipLabel(relationship.relationship_type) }),
              t("Confidence: {value}", { value: formatPercent(relationship.confidence) }),
              t("Status: {value}", { value: reviewLabel(relationship.review_status, t) }),
              relationship.evidence?.[0]?.quote
                ? t("Evidence: {value}", { value: relationship.evidence[0].quote })
                : "",
            ]
              .filter(Boolean)
              .join("<br/>");
          }
          const entity = entityMap.get(params.data?.id);
          if (!entity) {
            return params.name || "";
          }
          return [
            `<strong>${entity.company_name}</strong>`,
            t("Type: {value}", { value: kindLabels[entity.entity_kind] || entity.entity_kind }),
            entity.aliases.length
              ? t("Aliases: {value}", { value: entity.aliases.map((item) => item.name).join(" / ") })
              : "",
          ]
            .filter(Boolean)
            .join("<br/>");
        },
      },
      legend: {
        bottom: 4,
        icon: "circle",
        textStyle: { color: "#64748b", fontSize: 12 },
        data: kindOrder.map((kind) => kindLabels[kind]),
      },
      series: [
        {
          type: "graph",
          layout: "force",
          roam: true,
          draggable: true,
          categories: kindOrder.map((kind) => ({
            name: kindLabels[kind],
            itemStyle: { color: kindColors[kind] },
          })),
          data: nodes,
          links,
          edgeSymbol: ["none", "arrow"],
          edgeSymbolSize: [0, 8],
          force: {
            repulsion: 520,
            edgeLength: [130, 230],
            gravity: 0.08,
            layoutAnimation: true,
          },
          emphasis: {
            focus: "adjacency",
            lineStyle: { width: 4 },
          },
        },
      ],
    } as EChartsOption;
  }, [entityMap, graph, t]);

  const handleChartClick = (params: any) => {
    if (params?.dataType === "edge" && params?.data?.relation) {
      setSelectedRelationship(params.data.relation as Relationship);
    }
  };

  const selectedEntity = entityMap.get(selectedEntityId);
  const rootName = graph
    ? graph.nodes.find((node) => node.entity_id === graph.root_entity_id)
        ?.company_name
    : selectedEntity?.company_name;

  return (
    <section className="page-shell">
      <header className="page-header">
        <div>
          <p className="eyebrow">{t("Agent 2 · Corporate Knowledge Graph")}</p>
          <h1>{t("Corporate Relationship Graph")}</h1>
          <p className="page-subtitle">
            {t("Network of companies, people and relationships. Click an edge to view evidence and review status.")}
          </p>
        </div>
        <button
          className="button"
          onClick={() => setReloadKey((value) => value + 1)}
          disabled={loadingGraph}
        >
          {t("Refresh data")}
        </button>
      </header>

      {loadingEntities && !entities.length ? (
        <LoadingState label={t("Loading entity list…")} />
      ) : error && !graph ? (
        <ErrorState message={error} onRetry={() => setReloadKey((value) => value + 1)} />
      ) : !entities.length ? (
        <EmptyState
          title={t("No company entities yet")}
          description={t("After starting Agent 2, example companies are seeded from mock data, or add entities through /api/v1/entities.")}
        />
      ) : (
        <>
          <div className="card toolbar-card">
            <div className="control-row">
              <label className="control">
                <span>{t("Central entity")}</span>
                <select
                  className="select select-wide"
                  value={selectedEntityId}
                  onChange={(event) => setSelectedEntityId(event.target.value)}
                >
                  {entities.map((entity) => (
                    <option key={entity.entity_id} value={entity.entity_id}>
                      {entity.company_name} ({kindLabels[entity.entity_kind] || entity.entity_kind})
                    </option>
                  ))}
                </select>
              </label>
              <label className="control">
                <span>{t("Query depth")}</span>
                <select
                  className="select"
                  value={depth}
                  onChange={(event) => setDepth(Number(event.target.value))}
                >
                  <option value={1}>{t("1 hop")}</option>
                  <option value={2}>{t("2 hops")}</option>
                  <option value={3}>{t("3 hops")}</option>
                </select>
              </label>
              <label className="checkbox-control">
                <input
                  type="checkbox"
                  checked={acceptedOnly}
                  onChange={(event) => setAcceptedOnly(event.target.checked)}
                />
                {t("Accepted relationships only")}
              </label>
              {loadingGraph ? <span className="muted">{t("Refreshing…")}</span> : null}
            </div>
            <div className="graph-summary">
              <span>
                {t("Central: {name}", { name: rootName || selectedEntityId })}
              </span>
              <span>{t("Nodes {n}", { n: graph?.nodes.length ?? 0 })}</span>
              <span>{t("Relationships {n}", { n: graph?.relationships.length ?? 0 })}</span>
            </div>
          </div>

          {graph && !graph.relationships.length ? (
            <EmptyState
              title={t("This entity has no relationships to display")}
              description={t("Uncheck “Accepted relationships only” to view pending relationships, or import relationships through /api/v1/relationships.")}
            />
          ) : null}

          <div className="graph-layout">
            <div className="card chart-card graph-card">
              <div className="card-heading">
                <div>
                  <h2>{t("Relationship network")}</h2>
                  <p>{t("Drag nodes and scroll to zoom; edge colors distinguish review status.")}</p>
                </div>
              </div>
              <EChart
                option={chartOption}
                height={520}
                onChartClick={handleChartClick}
              />
            </div>

            <aside className="card detail-card">
              <div className="card-heading">
                <div>
                  <h2>{t("Relationship details")}</h2>
                  <p>{t("Click an edge in the graph to inspect it.")}</p>
                </div>
              </div>
              {selectedRelationship ? (
                <div className="detail-body">
                  <div className="detail-row">
                    <span>{t("Direction")}</span>
                    <strong>
                      {entityMap.get(selectedRelationship.source_entity_id)?.company_name ||
                        selectedRelationship.source_entity_id}
                      <span className="arrow"> → </span>
                      {entityMap.get(selectedRelationship.target_entity_id)?.company_name ||
                        selectedRelationship.target_entity_id}
                    </strong>
                  </div>
                  <div className="detail-row">
                    <span>{t("Relationship")}</span>
                    <Badge tone="blue">
                      {relationshipLabel(selectedRelationship.relationship_type)}
                    </Badge>
                  </div>
                  <div className="detail-row">
                    <span>{t("Confidence")}</span>
                    <strong>{formatPercent(selectedRelationship.confidence)}</strong>
                  </div>
                  <div className="detail-row">
                    <span>{t("Review status")}</span>
                    <Badge tone={statusTone(selectedRelationship.review_status)}>
                      {reviewLabel(selectedRelationship.review_status, t)}
                    </Badge>
                  </div>
                  <div className="detail-row">
                    <span>{t("Extraction method")}</span>
                    <code>{selectedRelationship.extraction_method}</code>
                  </div>
                  <div className="detail-row">
                    <span>{t("Valid period")}</span>
                    <span>
                      {formatFullDateTime(selectedRelationship.valid_from)} →{" "}
                      {selectedRelationship.valid_to
                        ? formatFullDateTime(selectedRelationship.valid_to)
                        : t("Ongoing")}
                    </span>
                  </div>
                  {selectedRelationship.ownership_pct !== null &&
                  selectedRelationship.ownership_pct !== undefined ? (
                    <div className="detail-row">
                      <span>{t("Ownership")}</span>
                      <strong>{selectedRelationship.ownership_pct}%</strong>
                    </div>
                  ) : null}
                  <div className="evidence-list">
                    <span>{t("Evidence")}</span>
                    {selectedRelationship.evidence.length ? (
                      selectedRelationship.evidence.map((evidence, index) => (
                        <div className="evidence-card" key={index}>
                          <div className="evidence-quote">
                            “{evidence.quote || t("No quote")}”
                          </div>
                          {evidence.source_url ? (
                            <div className="muted mono small">
                              {evidence.source_url}
                            </div>
                          ) : null}
                        </div>
                      ))
                    ) : (
                      <div className="muted">{t("No evidence")}</div>
                    )}
                  </div>
                </div>
              ) : (
                <div className="inline-empty">{t("Click an edge in the graph to view details.")}</div>
              )}
            </aside>
          </div>

          <div className="card table-card">
            <div className="card-heading">
              <div>
                <h2>{t("Relationship list")}</h2>
                <p>{t("Canonical relationships and evidence status in the current subgraph.")}</p>
              </div>
            </div>
            <div className="table-scroll">
              <table>
                <thead>
                  <tr>
                    <th>{t("Source")}</th>
                    <th>{t("Relationship")}</th>
                    <th>{t("Target")}</th>
                    <th>{t("Confidence")}</th>
                    <th>{t("Review status")}</th>
                    <th>{t("Evidence")}</th>
                  </tr>
                </thead>
                <tbody>
                  {(graph?.relationships ?? []).map((relationship) => (
                    <tr
                      key={relationship.relationship_id}
                      className={
                        selectedRelationship?.relationship_id ===
                        relationship.relationship_id
                          ? "selected-row"
                          : ""
                      }
                      onClick={() => setSelectedRelationship(relationship)}
                    >
                      <td>
                        {entityMap.get(relationship.source_entity_id)?.company_name ||
                          relationship.source_entity_id}
                      </td>
                      <td>{relationshipLabel(relationship.relationship_type)}</td>
                      <td>
                        {entityMap.get(relationship.target_entity_id)?.company_name ||
                          relationship.target_entity_id}
                      </td>
                      <td>{formatPercent(relationship.confidence)}</td>
                      <td>
                        <Badge tone={statusTone(relationship.review_status)}>
                          {reviewLabel(relationship.review_status, t)}
                        </Badge>
                      </td>
                      <td>
                        {relationship.evidence[0]?.quote || (
                          <span className="muted">—</span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </>
      )}
    </section>
  );
}
