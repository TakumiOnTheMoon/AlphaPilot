"use client";

import BacktestCompareChart from "@/components/BacktestCompareChart";
import { Badge } from "@/components/Ui";
import type { BacktestCompareMetric, BacktestCompareResponse } from "@/lib/api";

function formatMetric(value: number | null | undefined, unit: string): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "--";
  if (unit === "%") return `${value > 0 ? "+" : ""}${value.toFixed(2)}%`;
  if (unit === "x") return `${value.toFixed(2)}x`;
  return value.toFixed(2);
}

/** Phase S: selected runs comparison view (chart + metric matrix + best highlights). */
export default function BacktestComparePanel({ comparison }: { comparison: BacktestCompareResponse }) {
  const items = comparison.items;
  if (items.length === 0) return null;
  return (
    <section
      data-testid="compare-panel"
      className="mb-6 rounded-xl border border-slate-200 bg-white p-4 shadow-sm dark:border-white/10 dark:bg-[#131722]"
    >
      <div className="mb-2 flex flex-wrap items-center gap-2">
        <h2 className="text-lg font-medium">策略横向对比</h2>
        <Badge tone="info">{items.length} 条回测</Badge>
        <Badge>{comparison.date_range.points ?? comparison.aligned_dates.length} 个对齐交易日</Badge>
        <span className="text-xs text-slate-500 dark:text-slate-400">
          {comparison.date_range.start ?? "--"} ~ {comparison.date_range.end ?? "--"}
        </span>
      </div>
      <p className="mb-3 text-xs text-slate-500 dark:text-slate-400">{comparison.notice}</p>

      <div className="mb-3 grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-4">
        {items.map((item) => (
          <div key={item.id} className="rounded-lg border border-slate-200 p-2 text-xs dark:border-white/10">
            <div className="font-medium">#{item.id} {item.code} {item.name}</div>
            <div className="mt-0.5 text-slate-500 dark:text-slate-400">
              {item.strategy_name} · {Object.entries(item.params).map(([k, v]) => `${k}=${v}`).join(", ")}
            </div>
            <div className="mt-1 flex flex-wrap gap-1 tabular-nums">
              <Badge tone="muted">仓位 {formatMetric(item.metrics.average_position_utilization_pct ?? null, "%")}</Badge>
              <Badge tone="muted">费用拖累 {formatMetric(item.metrics.fee_drag_ratio_pct ?? null, "%")}</Badge>
            </div>
          </div>
        ))}
      </div>

      <div className="mb-4 rounded-lg border border-slate-200 p-2 dark:border-white/10">
        <BacktestCompareChart curves={comparison.curves} />
      </div>

      <div className="overflow-x-auto rounded-xl border border-slate-200 dark:border-white/10">
        <table data-testid="compare-matrix" className="w-full text-sm tabular-nums">
          <thead className="bg-slate-50 text-left text-[11px] text-slate-500 dark:bg-white/[0.04] dark:text-slate-400">
            <tr>
              <th className="px-3 py-2">指标</th>
              <th className="px-3 py-2">方向</th>
              {items.map((item) => (
                <th key={item.id} className="px-3 py-2 text-right">#{item.id} {item.code}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {comparison.metric_matrix.map((metric: BacktestCompareMetric) => (
              <tr key={metric.key} className="border-t border-slate-100 dark:border-white/[0.06]">
                <td className="px-3 py-2 font-medium">{metric.label}</td>
                <td className="px-3 py-2 text-xs text-slate-500">
                  {metric.better === "higher" ? "越高越好" : metric.better === "lower" ? "越低越好" : "参考"}
                </td>
                {items.map((item) => {
                  const value = metric.values[String(item.id)] ?? null;
                  const best = metric.best_run_id === item.id;
                  return (
                    <td
                      key={item.id}
                      data-testid={best ? `metric-best-${metric.key}` : undefined}
                      className={`px-3 py-2 text-right ${
                        best
                          ? "bg-amber-50 font-semibold text-amber-800 dark:bg-amber-500/10 dark:text-amber-300"
                          : ""
                      }`}
                    >
                      {formatMetric(value, metric.unit)}
                      {best && <span className="ml-1 text-[10px]">★最优</span>}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
