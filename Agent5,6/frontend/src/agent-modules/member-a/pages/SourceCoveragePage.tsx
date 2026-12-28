import type { EChartsOption } from "echarts";
import { useEffect, useMemo, useState } from "react";
import { getAgent1 } from "../api";
import { Badge } from "../components/Badge";
import { EChart } from "../components/EChart";
import { StatCard } from "../components/StatCard";
import { ErrorState, LoadingState } from "../components/StateViews";
import type { CoverageSummary, SourceHealth } from "../types";
import { formatDateTime, formatPercent } from "../utils";

const sourceTypeLabels: Record<string, string> = {
  news: "新闻",
  announcement: "公告",
  regulator: "监管",
  other: "其他",
};

const healthMeta: Record<
  string,
  { label: string; tone: "green" | "red" | "slate"; color: string }
> = {
  healthy: { label: "健康", tone: "green", color: "#16a34a" },
  failed: { label: "失败", tone: "red", color: "#dc2626" },
  never: { label: "未采集", tone: "slate", color: "#94a3b8" },
};

function sourceStatus(source: SourceHealth) {
  return healthMeta[source.health_status] || healthMeta.never;
}

export function SourceCoveragePage() {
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
        formatter: "{b}<br/>{c} 个来源（{d}%）",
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
          name: "Source Coverage",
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
              name: "已覆盖",
              value: covered,
              itemStyle: { color: "#16a34a" },
            },
            {
              name: "采集失败",
              value: failed,
              itemStyle: { color: "#dc2626" },
            },
            {
              name: "尚未采集",
              value: never,
              itemStyle: { color: "#94a3b8" },
            },
          ],
        },
      ],
    };
  }, [coverage]);

  return (
    <section className="page-shell">
      <header className="page-header">
        <div>
          <p className="eyebrow">Agent 1 · Information Monitoring</p>
          <h1>Source Coverage</h1>
          <p className="page-subtitle">
            已配置来源的覆盖、健康状态与最近采集错误。覆盖率不是全网覆盖率。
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

      {loading && !coverage ? (
        <LoadingState label="正在读取来源覆盖数据…" />
      ) : error && !coverage ? (
        <ErrorState message={error} onRetry={() => setReloadKey((value) => value + 1)} />
      ) : coverage ? (
        <>
          <div className="stat-grid five">
            <StatCard
              label="已配置来源覆盖率"
              value={formatPercent(coverage.coverage_ratio)}
              hint={`${coverage.covered_sources}/${coverage.enabled_sources} 个启用来源`}
              accent="green"
            />
            <StatCard
              label="启用来源"
              value={coverage.enabled_sources}
              hint={`总来源 ${coverage.total_sources}`}
              accent="blue"
            />
            <StatCard
              label="健康来源"
              value={coverage.covered_sources}
              hint="最近一次采集成功"
              accent="green"
            />
            <StatCard
              label="采集失败"
              value={coverage.failed_sources}
              hint="最近一次采集失败"
              accent="red"
            />
            <StatCard
              label="未采集 / 停用"
              value={`${coverage.never_attempted_sources} / ${coverage.disabled_sources}`}
              hint="尚未执行或已停用"
              accent="slate"
            />
          </div>

          <div className="two-column">
            <div className="card chart-card">
              <div className="card-heading">
                <div>
                  <h2>来源健康分布</h2>
                  <p>当前启用来源的最近采集状态。</p>
                </div>
              </div>
              <EChart option={chartOption} height={310} />
            </div>

            <div className="card">
              <div className="card-heading">
                <div>
                  <h2>覆盖说明</h2>
                  <p>用于演示的来源级可观测性。</p>
                </div>
              </div>
              <div className="info-list">
                <div>
                  <span className="info-k">覆盖率定义</span>
                  <span className="info-v">
                    最近一个周期成功采集的已验证来源 / 启用来源
                  </span>
                </div>
                <div>
                  <span className="info-k">失败处理</span>
                  <span className="info-v">
                    单个来源失败不会阻塞其他来源，并保留错误状态
                  </span>
                </div>
                <div>
                  <span className="info-k">调度</span>
                  <span className="info-v">
                    独立 APScheduler 进程按来源周期触发采集
                  </span>
                </div>
              </div>
            </div>
          </div>

          <div className="card table-card">
            <div className="card-heading">
              <div>
                <h2>来源明细</h2>
                <p>最近成功时间、连续失败次数、文档数量与错误信息。</p>
              </div>
            </div>
            <div className="table-scroll">
              <table>
                <thead>
                  <tr>
                    <th>来源</th>
                    <th>类型</th>
                    <th>状态</th>
                    <th>启用</th>
                    <th>最近成功</th>
                    <th>最近尝试</th>
                    <th>文档数</th>
                    <th>错误</th>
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
                        <td>{sourceTypeLabels[source.source_type] || source.source_type}</td>
                        <td>
                          <Badge tone={status.tone}>{status.label}</Badge>
                        </td>
                        <td>{source.enabled ? "是" : "否"}</td>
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
