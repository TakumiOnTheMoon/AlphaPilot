"use client";

import type { PortfolioAttributionResponse } from "@/lib/api";
import { formatMoney, pnlColorClass } from "@/lib/format";

function AttributionRow({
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

/** Return attribution card: realized vs unrealized vs cumulative fees. */
export default function AttributionCard({ attribution }: { attribution: PortfolioAttributionResponse }) {
  return (
    <section data-testid="attribution-card" className="rounded-xl border border-slate-200 p-4 dark:border-white/10">
      <h3 className="mb-2 text-base font-medium">收益归因</h3>
      <AttributionRow
        label="已实现盈亏"
        value={formatMoney(attribution.realized_pnl, true)}
        valueClass={pnlColorClass(attribution.realized_pnl)}
        testId="attr-realized"
      />
      <AttributionRow
        label="未实现盈亏 (Mock 估值)"
        value={formatMoney(attribution.unrealized_pnl, true)}
        valueClass={pnlColorClass(attribution.unrealized_pnl)}
        testId="attr-unrealized"
      />
      <AttributionRow
        label="累计交易费用拖累"
        value={formatMoney(-attribution.total_fees, true)}
        valueClass={pnlColorClass(-attribution.total_fees)}
        testId="attr-fees"
      />
      <AttributionRow
        label="分红"
        value={formatMoney(attribution.dividends, true)}
        testId="attr-dividends"
      />
      <p className="mt-2 text-xs text-slate-500">{attribution.attribution_note}</p>
    </section>
  );
}
