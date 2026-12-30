import type { EChartsOption } from "echarts";
import { useEffect, useMemo, useState } from "react";
import { getAgent1 } from "../api";
import { Badge } from "../components/Badge";
import { EChart } from "../components/EChart";
import { StatCard } from "../components/StatCard";
import { EmptyState, ErrorState, LoadingState } from "../components/StateViews";
import type { MonitoringRun, RunList } from "../types";
import { formatDateTime } from "../utils";
import { useMemberATranslate } from "../i18n";

const runStatusMeta: Record<
  string,
  { labelKey: string; tone: "green" | "blue" | "amber" | "red" | "slate" }
> = {
  queued: { labelKey: "Queued", tone: "slate" },
  running: { labelKey: "Running", tone: "blue" },
  success: { labelKey: "Succeeded", tone: "green" },
  partial: { labelKey: "Partially succeeded", tone: "amber" },
  failed: { labelKey: "Failed", tone: "red" },
};

function runStatus(status: string) {
  return runStatusMeta[status] || { labelKey: status, tone: "slate" as const };
}

function chartLabel(value: string): string {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) {
    return value;
  }
  const mm = String(date.getMonth() + 1).padStart(2, "0");
  const dd = String(date.getDate()).padStart(2, "0");
  const hh = String(date.getHours()).padStart(2, "0");
  const min = String(date.getMinutes()).padStart(2, "0");
  const sec = String(date.getSeconds()).padStart(2, "0");
  return `${mm}-${dd} ${hh}:${min}:${sec}`;
}

export function TimelinePage() {
  const t = useMemberATranslate();
  const [runs, setRuns] = useState<MonitoringRun[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError(null);
    getAgent1<RunList>("/api/v1/monitoring/runs", { limit: 100 })
      .then((data) => {
        if (active) {
          setRuns(data.items);
          setTotal(data.total);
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

  const ordered = useMemo(() => [...runs].reverse(), [runs]);

  const chartOption = useMemo<EChartsOption>(() => {
    return {
      tooltip: {
        trigger: "axis",
        formatter: (params: any) => {
          const rows = Array.isArray(params) ? params : [params];
          if (!rows.length) {
            return "";
          }
          const label = rows[0].axisValue;
          const lines = rows.map(
            (item: any) => `${item.marker}${item.seriesName}: ${item.value}`,
          );
          return `${label}<br/>${lines.join("<br/>")}`;
        },
      },
      legend: {
        top: 0,
        icon: "circle",
        itemWidth: 10,
        itemHeight: 10,
        textStyle: { color: "#64748b", fontSize: 12 },
      },
      grid: { left: 48, right: 48, top: 42, bottom: 42 },
      xAxis: {
        type: "category",
        data: ordered.map((run) => chartLabel(run.created_at)),
        axisLabel: {
          color: "#64748b",
          fontSize: 11,
          rotate: ordered.length > 6 ? 30 : 0,
        },
        axisLine: { lineStyle: { color: "#cbd5e1" } },
      },
      yAxis: [
        {
          type: "value",
          name: t("Documents"),
          minInterval: 1,
          nameTextStyle: { color: "#64748b" },
          splitLine: { lineStyle: { color: "#eef2f7" } },
          axisLabel: { color: "#64748b" },
        },
        {
          type: "value",
          name: t("Failed sources"),
          minInterval: 1,
          nameTextStyle: { color: "#64748b" },
          splitLine: { show: false },
          axisLabel: { color: "#64748b" },
        },
      ],
      series: [
        {
          name: t("New documents"),
          type: "bar",
          stack: "documents",
          barMaxWidth: 34,
          itemStyle: { color: "#2563eb", borderRadius: [0, 0, 4, 4] },
          data: ordered.map((run) => run.counts.new_documents),
        },
        {
          name: t("Updated documents"),
          type: "bar",
          stack: "documents",
          barMaxWidth: 34,
          itemStyle: { color: "#f59e0b" },
          data: ordered.map((run) => run.counts.updated_documents),
        },
        {
          name: t("Unchanged"),
          type: "bar",
          stack: "documents",
          barMaxWidth: 34,
          itemStyle: { color: "#94a3b8", borderRadius: [4, 4, 0, 0] },
          data: ordered.map((run) => run.counts.unchanged_documents),
        },
        {
          name: t("Failed sources"),
          type: "line",
          yAxisIndex: 1,
          smooth: true,
          symbolSize: 8,
          lineStyle: { width: 2, color: "#dc2626" },
          itemStyle: { color: "#dc2626" },
          data: ordered.map((run) => run.counts.failed_sources),
        },
      ],
    };
  }, [ordered, t]);

  const latest = runs[0];
  const totalNew = runs.reduce((sum, run) => sum + run.counts.new_documents, 0);
  const totalFailed = runs.reduce((sum, run) => sum + run.counts.failed_sources, 0);

  return (
    <section className="page-shell">
      <header className="page-header">
        <div>
          <p className="eyebrow">{t("Agent 1 · Monitoring Runs")}</p>
          <h1>{t("Monitoring Activity Timeline")}</h1>
          <p className="page-subtitle">
            {t("Status, new/updated/unchanged counts and failed sources for each collection run.")}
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

      {loading && !runs.length ? (
        <LoadingState label={t("Loading collection run history…")} />
      ) : error && !runs.length ? (
        <ErrorState message={error} onRetry={() => setReloadKey((value) => value + 1)} />
      ) : !runs.length ? (
        <EmptyState
          title={t("No collection runs yet")}
          description={t("Start Agent 1 and trigger /api/v1/monitoring/runs, or run scripts/prepare_dashboard_demo.py.")}
        />
      ) : (
        <>
          <div className="stat-grid five">
            <StatCard
              label={t("Runs")}
              value={total}
              hint={t("Showing the latest {n} runs.", { n: runs.length })}
              accent="blue"
            />
            <StatCard
              label={t("Latest status")}
              value={latest ? t(runStatus(latest.status).labelKey) : "—"}
              hint={latest ? formatDateTime(latest.created_at) : "—"}
              accent={
                latest?.status === "success"
                  ? "green"
                  : latest?.status === "failed"
                    ? "red"
                    : "amber"
              }
            />
            <StatCard
              label={t("New in displayed range")}
              value={totalNew}
              hint={t("Total new documents in recent runs")}
              accent="green"
            />
            <StatCard
              label={t("Failed source total")}
              value={totalFailed}
              hint={t("Failed source count in recent runs")}
              accent="red"
            />
            <StatCard
              label={t("Latest new / updated")}
              value={
                latest
                  ? `${latest.counts.new_documents} / ${latest.counts.updated_documents}`
                  : "—"
              }
              hint={t("Latest run")}
              accent="amber"
            />
          </div>

          <div className="card chart-card">
            <div className="card-heading">
              <div>
                <h2>{t("Monitoring activity timeline")}</h2>
                <p>{t("Bars show document counts; the line shows failed source counts.")}</p>
              </div>
            </div>
            <EChart option={chartOption} height={350} />
          </div>

          <div className="card table-card">
            <div className="card-heading">
              <div>
                <h2>{t("Run details")}</h2>
                <p>{t("Ordered by run time descending.")}</p>
              </div>
            </div>
            <div className="table-scroll">
              <table>
                <thead>
                  <tr>
                    <th>{t("Time")}</th>
                    <th>{t("Status")}</th>
                    <th>{t("Mode")}</th>
                    <th>{t("Target")}</th>
                    <th>{t("Sources count")}</th>
                    <th>{t("New")}</th>
                    <th>{t("Updated")}</th>
                    <th>{t("Unchanged")}</th>
                    <th>{t("Failed sources")}</th>
                  </tr>
                </thead>
                <tbody>
                  {runs.map((run) => {
                    const status = runStatus(run.status);
                    return (
                      <tr key={run.run_id}>
                        <td>{formatDateTime(run.created_at)}</td>
                        <td>
                          <Badge tone={status.tone}>{t(status.labelKey)}</Badge>
                        </td>
                        <td>{run.mode === "incremental" ? t("Incremental") : run.mode === "backfill" ? t("Backfill") : run.mode}</td>
                        <td>{run.target_ids.length || t("All")}</td>
                        <td>{run.source_ids.length}</td>
                        <td>{run.counts.new_documents}</td>
                        <td>{run.counts.updated_documents}</td>
                        <td>{run.counts.unchanged_documents}</td>
                        <td>{run.counts.failed_sources}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>
        </>
      )}
    </section>
  );
}
