"use client";

import { JOURNAL_RANGES, JOURNAL_RANGE_LABELS, type JournalRange, type JournalStatsResponse } from "@/lib/api";
import { changeColorClass, formatDate, formatMoney, formatPercent, pnlColorClass } from "@/lib/format";

function Stat({ label, value, valueClass, testId }: { label: string; value: string; valueClass?: string; testId?: string }) {
  return (
    <div className="rounded border border-slate-200 p-2 dark:border-white/10">
      <div className="text-[11px] text-slate-500">{label}</div>
      <div data-testid={testId} className={`mt-0.5 text-sm font-semibold tabular-nums ${valueClass ?? ""}`}>
        {value}
      </div>
    </div>
  );
}

/** Phase O: FIFO closed-trade journal statistics card with a range switch bar. */
export default function JournalStatsCard({
  stats,
  range,
  onRangeChange,
  onExportCsv,
}: {
  stats: JournalStatsResponse;
  range: JournalRange;
  onRangeChange: (next: JournalRange) => void;
  onExportCsv?: () => void;
}) {
  return (
    <section data-testid="journal-stats-card" className="mb-6 rounded-xl border border-slate-200 p-4 dark:border-white/10">
      <div className="mb-2 flex flex-wrap items-center gap-2">
        <h2 className="text-base font-medium">交易日志统计（FIFO 已平仓）</h2>
        <div data-testid="journal-range-bar" className="ml-auto flex flex-wrap items-center gap-1">
          {JOURNAL_RANGES.map((r) => (
            <button
              key={r}
              type="button"
              data-testid={`journal-range-${r}`}
              aria-pressed={range === r}
              onClick={() => onRangeChange(r)}
              className={`rounded px-2 py-1 text-xs ${
                range === r
                  ? "bg-slate-900 text-white dark:bg-slate-100 dark:text-slate-900"
                  : "border border-slate-300 hover:bg-slate-100 dark:border-white/10 dark:hover:bg-white/[0.06]"
              }`}
            >
              {JOURNAL_RANGE_LABELS[r]}
            </button>
          ))}
          {onExportCsv && (
            <button
              type="button"
              data-testid="journal-export-csv"
              onClick={onExportCsv}
              className="ml-1 rounded border border-slate-300 px-2 py-1 text-xs hover:bg-slate-100 dark:border-white/10 dark:hover:bg-white/[0.06]"
            >
              导出已平仓 CSV
            </button>
          )}
        </div>
      </div>

      <div className="mb-3 grid grid-cols-2 gap-2 sm:grid-cols-4 lg:grid-cols-6">
        <Stat label="已平仓交易" value={String(stats.closed_trade_count)} testId="journal-closed-count" />
        <Stat
          label="胜率"
          value={stats.win_rate_pct === null ? "--" : formatPercent(stats.win_rate_pct)}
          testId="journal-win-rate"
        />
        <Stat
          label="盈亏比"
          value={stats.profit_loss_ratio === null ? "--" : stats.profit_loss_ratio.toFixed(2)}
          testId="journal-profit-loss-ratio"
        />
        <Stat
          label="平均持仓天数"
          value={stats.avg_holding_days === null ? "--" : stats.avg_holding_days.toFixed(1)}
          testId="journal-avg-holding"
        />
        <Stat
          label="已实现盈亏"
          value={formatMoney(stats.realized_pnl, true)}
          valueClass={pnlColorClass(stats.realized_pnl)}
          testId="journal-realized-pnl"
        />
        <Stat label="累计费用" value={formatMoney(stats.total_fees)} testId="journal-total-fees" />
        <Stat label="最大盈利" value={formatMoney(stats.max_win, true)} valueClass="text-red-600 dark:text-red-400" testId="journal-max-win" />
        <Stat label="最大亏损" value={formatMoney(stats.max_loss, true)} valueClass="text-green-600 dark:text-green-400" testId="journal-max-loss" />
        <Stat label="平均盈利" value={formatMoney(stats.avg_win, true)} testId="journal-avg-win" />
        <Stat label="平均亏损" value={formatMoney(stats.avg_loss, true)} testId="journal-avg-loss" />
        <Stat
          label="换手率"
          value={stats.turnover_ratio === null ? "--" : `${stats.turnover_ratio.toFixed(2)}x`}
          testId="journal-turnover"
        />
        <Stat
          label="费用率"
          value={stats.fee_ratio_pct === null ? "--" : formatPercent(stats.fee_ratio_pct)}
          testId="journal-fee-ratio"
        />
      </div>

      {stats.trades.length === 0 ? (
        <p data-testid="journal-empty" className="text-xs text-slate-500">
          该区间暂无已平仓交易（需要卖出流水与已建立成本的多头持仓配对）。
        </p>
      ) : (
        <div className="overflow-x-auto rounded border border-slate-200 dark:border-white/10">
          <table data-testid="journal-trades-table" className="w-full text-xs tabular-nums">
            <thead className="bg-slate-50 text-left text-slate-500 dark:bg-white/[0.04]">
              <tr>
                <th className="px-2 py-1">标的</th>
                <th className="px-2 py-1">开仓</th>
                <th className="px-2 py-1">平仓</th>
                <th className="px-2 py-1 text-right">数量</th>
                <th className="px-2 py-1 text-right">成本价</th>
                <th className="px-2 py-1 text-right">卖出价</th>
                <th className="px-2 py-1 text-right">盈亏</th>
                <th className="px-2 py-1 text-right">收益率</th>
                <th className="px-2 py-1 text-right">持仓天数</th>
              </tr>
            </thead>
            <tbody>
              {stats.trades.map((t, idx) => (
                <tr key={`${t.security_id}-${t.close_time}-${idx}`} className="border-t border-slate-100 dark:border-white/[0.06]">
                  <td className="px-2 py-1">{t.code ?? `#${t.security_id}`} {t.name ?? ""}</td>
                  <td className="px-2 py-1">{formatDate(t.open_time)}</td>
                  <td className="px-2 py-1">{formatDate(t.close_time)}</td>
                  <td className="px-2 py-1 text-right">{t.quantity}</td>
                  <td className="px-2 py-1 text-right">{t.entry_price.toFixed(2)}</td>
                  <td className="px-2 py-1 text-right">{t.exit_price.toFixed(2)}</td>
                  <td className={`px-2 py-1 text-right ${pnlColorClass(t.pnl)}`}>{formatMoney(t.pnl, true)}</td>
                  <td className={`px-2 py-1 text-right ${changeColorClass(t.return_pct)}`}>{formatPercent(t.return_pct)}</td>
                  <td className="px-2 py-1 text-right">{t.holding_days}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <p className="mt-2 text-xs text-slate-500">{stats.note}</p>
    </section>
  );
}
