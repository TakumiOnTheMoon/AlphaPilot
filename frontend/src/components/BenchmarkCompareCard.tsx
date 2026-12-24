"use client";

import type { BenchmarkComparison } from "@/lib/api";
import { formatPercent, pnlColorClass } from "@/lib/format";

function MetricRow({
  label,
  value,
  valueClass,
  testId,
}: {
  label: string;
  value: string;
  valueClass?: string;
  testId?: string;
}) {
  return (
    <div className="flex items-center justify-between border-b border-slate-100 py-2 last:border-0 dark:border-white/[0.06]">
      <span className="text-sm text-slate-600 dark:text-slate-300">{label}</span>
      <span data-testid={testId} className={`text-sm font-semibold tabular-nums ${valueClass ?? ""}`}>
        {value}
      </span>
    </div>
  );
}

/** Portfolio period return vs benchmark buy-and-hold card (zero deps). */
export default function BenchmarkCompareCard({ comparison }: { comparison: BenchmarkComparison }) {
  const benchLabel = comparison.benchmark_name
    ? `${comparison.benchmark_name}${comparison.benchmark_code ? ` (${comparison.benchmark_code})` : ""}`
    : "未配置基准指数";
  return (
    <section data-testid="benchmark-compare-card" className="rounded-xl border border-slate-200 p-4 dark:border-white/10">
      <h3 className="mb-1 text-base font-medium">组合 vs 基准</h3>
      <p className="mb-2 text-xs text-slate-500">
        基准：{benchLabel}
        {comparison.start_date && comparison.end_date
          ? ` ｜ 区间：${comparison.start_date} ~ ${comparison.end_date}`
          : ""}
      </p>
      <MetricRow
        label="组合期间总收益"
        value={formatPercent(comparison.portfolio_total_return_pct)}
        valueClass={pnlColorClass(comparison.portfolio_total_return_pct)}
        testId="bench-portfolio-return"
      />
      <MetricRow
        label="基准买入持有收益"
        value={formatPercent(comparison.benchmark_total_return_pct)}
        valueClass={pnlColorClass(comparison.benchmark_total_return_pct)}
        testId="bench-benchmark-return"
      />
      <MetricRow
        label="超额收益"
        value={formatPercent(comparison.excess_return_pct)}
        valueClass={pnlColorClass(comparison.excess_return_pct)}
        testId="bench-excess-return"
      />
      <MetricRow
        label="组合最大回撤"
        value={formatPercent(comparison.portfolio_max_drawdown_pct)}
        testId="bench-portfolio-dd"
      />
      <MetricRow
        label="基准最大回撤"
        value={formatPercent(comparison.benchmark_max_drawdown_pct)}
        testId="bench-benchmark-dd"
      />
      <p className="mt-2 text-xs text-slate-500">{comparison.note}</p>
    </section>
  );
}
