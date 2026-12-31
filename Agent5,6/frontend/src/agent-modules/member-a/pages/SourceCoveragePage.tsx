import type { EChartsOption } from "echarts";
import { useEffect, useMemo, useState } from "react";
import { getAgent1 } from "../api";
import { Badge } from "../components/Badge";
import { EChart } from "../components/EChart";
import { StatCard } from "../components/StatCard";
import { ErrorState, LoadingState } from "../components/StateViews";
import type { CoverageSummary, SourceHealth } from "../types";
import { formatDateTime, formatPercent } from "../utils";
import { useMemberATranslate } from "../i18n";

const sourceTypeKeys: Record<string, string> = {
  news: "News",
  announcement: "Announcement",
  regulator: "Regulator",
  other: "Other",
};

const healthMeta: Record<
  string,
  { labelKey: string; tone: "green" | "red" | "slate"; color: string }
> = {
  healthy: { labelKey: "Healthy", tone: "green", color: "#16a34a" },
  failed: { labelKey: "Collection failed", tone: "red", color: "#dc2626" },
  never: { labelKey: "Never collected", tone: "slate", color: "#94a3b8" },
};

function sourceStatus(source: SourceHealth) {
  return healthMeta[source.health_status] || healthMeta.never;
}

export function SourceCoveragePage() {
  const t = useMemberATranslate();
  const [coverage, setCoverage] = useState<CoverageSummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError(null);
    getAgent1<CoverageSummary>("/api/v1/coverage")
      .then((data) => {
        if (active) {
          setCoverage(data);
        }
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

  const chartOption = useMemo<EChartsOption>(() => {
    const covered = coverage?.covered_sources ?? 0;
    const failed = coverage?.failed_sources ?? 0;
    const never = coverage?.never_attempted_sources ?? 0;
    return {
      tooltip: {
        trigger: "item",
        formatter: t("{b}<br/>{c} sources ({d}%)"),
      },
      legend: {
        bottom: 0,
        icon: "circle",
        itemWidth: 10,
        itemHeight: 10,
        textStyle: { color: "#64748b", fontSize: 12 },
      },
      series: [
        {
          name: t("Source Coverage"),
          type: "pie",
          radius: ["48%", "72%"],
          center: ["50%", "45%"],
          avoidLabelOverlap: true,
          itemStyle: {
            borderColor: "#ffffff",
            borderWidth: 3,
            borderRadius: 8,
          },
          label: { show: false },
          emphasis: {
            label: { show: true, fontWeight: "bold", fontSize: 14 },
          },
          data: [
            {
              name: t("Covered"),
              value: covered,
              itemStyle: { color: "#16a34a" },
            },
            {
              name: t("Collection failed"),
              value: failed,
              itemStyle: { color: "#dc2626" },
            },
            {
              name: t("Not collected yet"),
              value: never,
              itemStyle: { color: "#94a3b8" },
            },
          ],
        },
      ],
    };
  }, [coverage, t]);

  return (
    <section className="page-shell">
      <header className="page-header">
        <div>
          <p className="eyebrow">{t("Agent 1 · Information Monitoring")}</p>
          <h1>{t("Source Coverage")}</h1>
          <p className="page-subtitle">
            {t("Coverage, health and latest collection errors for configured sources. Coverage is not whole-web coverage.")}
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

      {loading && !coverage ? (
        <LoadingState label={t("Loading source coverage…")} />
      ) : error && !coverage ? (
        <ErrorState message={error} onRetry={() => setReloadKey((value) => value + 1)} />
      ) : coverage ? (
        <>
          <div className="stat-grid five">
            <StatCard
              label={t("Configured sources coverage")}
              value={formatPercent(coverage.coverage_ratio)}
              hint={t("{n}/{total} enabled sources", { n: coverage.covered_sources, total: coverage.enabled_sources })}
              accent="green"
            />
            <StatCard
              label={t("Enabled sources")}
              value={coverage.enabled_sources}
              hint={t("Total sources {n}", { n: coverage.total_sources })}
              accent="blue"
            />
            <StatCard
              label={t("Healthy sources")}
              value={coverage.covered_sources}
              hint={t("Latest collection succeeded")}
              accent="green"
            />
            <StatCard
              label={t("Collection failed")}
              value={coverage.failed_sources}
              hint={t("Latest collection failed")}
              accent="red"
            />
            <StatCard
              label={t("Not collected / disabled")}
              value={`${coverage.never_attempted_sources} / ${coverage.disabled_sources}`}
              hint={t("Not attempted or disabled")}
              accent="slate"
            />
          </div>

          <div className="two-column">
            <div className="card chart-card">
              <div className="card-heading">
                <div>
                  <h2>{t("Source health distribution")}</h2>
                  <p>{t("Latest collection status of enabled sources.")}</p>
                </div>
              </div>
              <EChart option={chartOption} height={310} />
            </div>

            <div className="card">
              <div className="card-heading">
                <div>
                  <h2>{t("Coverage notes")}</h2>
                  <p>{t("Source-level observability for the demo.")}</p>
                </div>
              </div>
              <div className="info-list">
                <div>
                  <span className="info-k">{t("Coverage definition")}</span>
                  <span className="info-v">
                    {t("Verified sources successfully collected in the latest cycle / enabled sources")}
                  </span>
                </div>
                <div>
                  <span className="info-k">{t("Failure handling")}</span>
                  <span className="info-v">
                    {t("A single failed source does not block the others and keeps its error state")}
                  </span>
                </div>
                <div>
                  <span className="info-k">{t("Scheduling")}</span>
                  <span className="info-v">
                    {t("An independent APScheduler process triggers collection by source schedule")}
                  </span>
                </div>
              </div>
            </div>
          </div>

          <div className="card table-card">
            <div className="card-heading">
              <div>
                <h2>{t("Source details")}</h2>
                <p>{t("Latest success time, consecutive failures, document count and errors.")}</p>
              </div>
            </div>
            <div className="table-scroll">
              <table>
                <thead>
                  <tr>
                    <th>{t("Source")}</th>
                    <th>{t("Type")}</th>
                    <th>{t("Status")}</th>
                    <th>{t("Enabled")}</th>
                    <th>{t("Last success")}</th>
                    <th>{t("Last attempt")}</th>
                    <th>{t("Documents")}</th>
                    <th>{t("Error")}</th>
                  </tr>
                </thead>
                <tbody>
                  {coverage.sources.map((source) => {
                    const status = sourceStatus(source);
                    return (
                      <tr key={source.source_id}>
                        <td>
                          <div className="strong-cell">{source.source_name}</div>
                          <div className="muted mono">{source.source_id}</div>
                        </td>
                        <td>{t(sourceTypeKeys[source.source_type] || source.source_type)}</td>
                        <td>
                          <Badge tone={status.tone}>{t(status.labelKey)}</Badge>
                        </td>
                        <td>{source.enabled ? t("Yes") : t("No")}</td>
                        <td>{formatDateTime(source.last_success_at)}</td>
                        <td>{formatDateTime(source.last_attempt_at)}</td>
                        <td>{source.last_document_count}</td>
                        <td>
                          {source.last_error ? (
                            <span className="error-text">
                              {source.last_error.code}: {source.last_error.message}
                            </span>
                          ) : (
                            <span className="muted">—</span>
                          )}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>
        </>
      ) : null}
    </section>
  );
}
