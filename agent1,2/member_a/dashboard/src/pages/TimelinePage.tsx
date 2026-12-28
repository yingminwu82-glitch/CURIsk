import type { EChartsOption } from "echarts";
import { useEffect, useMemo, useState } from "react";
import { getAgent1 } from "../api";
import { Badge } from "../components/Badge";
import { EChart } from "../components/EChart";
import { StatCard } from "../components/StatCard";
import { EmptyState, ErrorState, LoadingState } from "../components/StateViews";
import type { MonitoringRun, RunList } from "../types";
import { formatDateTime } from "../utils";

const runStatusMeta: Record<
  string,
  { label: string; tone: "green" | "blue" | "amber" | "red" | "slate" }
> = {
  queued: { label: "排队中", tone: "slate" },
  running: { label: "运行中", tone: "blue" },
  success: { label: "成功", tone: "green" },
  partial: { label: "部分成功", tone: "amber" },
  failed: { label: "失败", tone: "red" },
};

function runStatus(status: string) {
  return runStatusMeta[status] || { label: status, tone: "slate" as const };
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
          name: "文档数",
          minInterval: 1,
          nameTextStyle: { color: "#64748b" },
          splitLine: { lineStyle: { color: "#eef2f7" } },
          axisLabel: { color: "#64748b" },
        },
        {
          type: "value",
          name: "失败来源",
          minInterval: 1,
          nameTextStyle: { color: "#64748b" },
          splitLine: { show: false },
          axisLabel: { color: "#64748b" },
        },
      ],
      series: [
        {
          name: "新增文档",
          type: "bar",
          stack: "documents",
          barMaxWidth: 34,
          itemStyle: { color: "#2563eb", borderRadius: [0, 0, 4, 4] },
          data: ordered.map((run) => run.counts.new_documents),
        },
        {
          name: "更新文档",
          type: "bar",
          stack: "documents",
          barMaxWidth: 34,
          itemStyle: { color: "#f59e0b" },
          data: ordered.map((run) => run.counts.updated_documents),
        },
        {
          name: "未变化",
          type: "bar",
          stack: "documents",
          barMaxWidth: 34,
          itemStyle: { color: "#94a3b8", borderRadius: [4, 4, 0, 0] },
          data: ordered.map((run) => run.counts.unchanged_documents),
        },
        {
          name: "失败来源",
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
  }, [ordered]);

  const latest = runs[0];
  const totalNew = runs.reduce((sum, run) => sum + run.counts.new_documents, 0);
  const totalFailed = runs.reduce((sum, run) => sum + run.counts.failed_sources, 0);

  return (
    <section className="page-shell">
      <header className="page-header">
        <div>
          <p className="eyebrow">Agent 1 · Monitoring Runs</p>
          <h1>Monitoring Activity Timeline</h1>
          <p className="page-subtitle">
            每次采集运行的状态、新增/更新/未变化数量与失败来源。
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

      {loading && !runs.length ? (
        <LoadingState label="正在读取采集运行历史…" />
      ) : error && !runs.length ? (
        <ErrorState message={error} onRetry={() => setReloadKey((value) => value + 1)} />
      ) : !runs.length ? (
        <EmptyState
          title="还没有采集运行记录"
          description="启动 Agent 1 后触发一次 /api/v1/monitoring/runs，或运行 scripts/prepare_dashboard_demo.py。"
        />
      ) : (
        <>
          <div className="stat-grid five">
            <StatCard
              label="运行记录"
              value={total}
              hint={`当前展示最近 ${runs.length} 次`}
              accent="blue"
            />
            <StatCard
              label="最近一次状态"
              value={latest ? runStatus(latest.status).label : "—"}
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
              label="展示范围内新增"
              value={totalNew}
              hint="最近运行的文档新增总数"
              accent="green"
            />
            <StatCard
              label="失败来源总数"
              value={totalFailed}
              hint="最近运行中的失败来源计数"
              accent="red"
            />
            <StatCard
              label="最近新增 / 更新"
              value={
                latest
                  ? `${latest.counts.new_documents} / ${latest.counts.updated_documents}`
                  : "—"
              }
              hint="最新一次运行"
              accent="amber"
            />
          </div>

          <div className="card chart-card">
            <div className="card-heading">
              <div>
                <h2>采集活动时间线</h2>
                <p>柱状图表示文档数量，折线表示失败来源数量。</p>
              </div>
            </div>
            <EChart option={chartOption} height={350} />
          </div>

          <div className="card table-card">
            <div className="card-heading">
              <div>
                <h2>运行明细</h2>
                <p>按运行时间倒序展示。</p>
              </div>
            </div>
            <div className="table-scroll">
              <table>
                <thead>
                  <tr>
                    <th>时间</th>
                    <th>状态</th>
                    <th>模式</th>
                    <th>目标</th>
                    <th>来源数</th>
                    <th>新增</th>
                    <th>更新</th>
                    <th>未变化</th>
                    <th>失败来源</th>
                  </tr>
                </thead>
                <tbody>
                  {runs.map((run) => {
                    const status = runStatus(run.status);
                    return (
                      <tr key={run.run_id}>
                        <td>{formatDateTime(run.created_at)}</td>
                        <td>
                          <Badge tone={status.tone}>{status.label}</Badge>
                        </td>
                        <td>{run.mode}</td>
                        <td>{run.target_ids.length || "全部"}</td>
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
