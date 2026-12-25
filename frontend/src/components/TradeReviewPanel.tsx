"use client";

import { useCallback, useEffect, useState } from "react";
import { ApiError, fetchTradeReview, type TradeReviewResponse } from "@/lib/api";
import { formatMoney, formatPercent } from "@/lib/format";
import { ErrorState, LoadingState } from "@/components/StateViews";

function errText(err: unknown): string {
  return err instanceof ApiError ? `${err.code}: ${err.message}` : "unknown error";
}

function Kpi({ label, value, tone, testId }: { label: string; value: string; tone?: string; testId: string }) {
  return (
    <div className="rounded-lg border border-slate-200 p-2.5 dark:border-white/10">
      <div className="text-[11px] text-slate-500">{label}</div>
      <div data-testid={testId} className={`mt-1 text-base font-semibold tabular-nums ${tone ?? ""}`}>
        {value}
      </div>
    </div>
  );
}

/** Phase V Stage 1: monthly PnL bars + holding-day bucket table over FIFO closed trades. */
export default function TradeReviewPanel({ accountId }: { accountId?: number }) {
  const [data, setData] = useState<TradeReviewResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [nonce, setNonce] = useState(0);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setData(await fetchTradeReview(accountId));
    } catch (err) {
      setError(errText(err));
    } finally {
      setLoading(false);
    }
  }, [accountId]);

  useEffect(() => {
    void load();
  }, [load, nonce]);

  const monthly = data?.monthly ?? [];
  const maxAbs = Math.max(1, ...monthly.map((m) => Math.abs(m.net_pnl)));
  const cellW = 92;
  const width = Math.max(520, 90 + monthly.length * cellW);
  const height = 230;
  const pad = { top: 18, bottom: 44, mid: 108 };
  const half = pad.mid - pad.top - 16;

  return (
    <section
      data-testid="trade-review-panel"
      className="mb-6 rounded-xl border border-slate-200 p-4 dark:border-white/10"
    >
      <div className="mb-2 flex flex-wrap items-center gap-2">
        <h2 className="text-base font-medium">交易复盘（FIFO 已平仓盈亏归因）</h2>
        <button
          type="button"
          data-testid="trade-review-refresh"
          onClick={() => setNonce((n) => n + 1)}
          className="ml-auto rounded border border-slate-300 px-3 py-1 text-xs hover:bg-slate-100 dark:border-white/10 dark:hover:bg-white/[0.06]"
        >
          刷新复盘
        </button>
      </div>
      <p className="mb-3 text-xs text-slate-500">
        基于只增账本流水 FIFO 配对派生的已平仓交易，按月与持仓天数拆解净盈亏、胜率与连胜/连亏。仅研究复盘，不构成投资建议。
      </p>

      {loading && <LoadingState />}
      {error && <ErrorState message={error} onRetry={() => setNonce((n) => n + 1)} />}
      {data && !loading && (
        <>
          <div className="mb-4 grid grid-cols-2 gap-2 sm:grid-cols-4 lg:grid-cols-8">
            <Kpi label="最大连胜" value={`${data.max_consecutive_wins} 笔`} tone="text-red-600 dark:text-red-400" testId="review-max-win-streak" />
            <Kpi label="最大连亏" value={`${data.max_consecutive_losses} 笔`} tone="text-emerald-600 dark:text-emerald-400" testId="review-max-loss-streak" />
            <Kpi label="盈亏比" value={data.profit_loss_ratio === null ? "--" : data.profit_loss_ratio.toFixed(2)} testId="review-profit-loss-ratio" />
            <Kpi label="平均持仓天数" value={data.avg_holding_days === null ? "--" : data.avg_holding_days.toFixed(1)} testId="review-avg-holding" />
            <Kpi label="平均盈利" value={formatMoney(data.avg_win, true)} tone="text-red-600 dark:text-red-400" testId="review-avg-win" />
            <Kpi label="平均亏损" value={formatMoney(data.avg_loss, true)} tone="text-emerald-600 dark:text-emerald-400" testId="review-avg-loss" />
            <Kpi label="单笔最大盈利" value={formatMoney(data.max_win, true)} testId="review-max-win" />
            <Kpi label="单笔最大亏损" value={formatMoney(data.max_loss, true)} testId="review-max-loss" />
          </div>

          <div className="mb-4 rounded-lg border border-slate-200 p-2 dark:border-white/10">
            <div className="mb-1 text-xs font-medium">
              月度净盈亏（柔红盈利 / 翡翠绿亏损） · 已平仓 {data.closed_trade_count} 笔 · 胜率{" "}
              {data.win_rate_pct === null ? "--" : formatPercent(data.win_rate_pct)} · 已实现{" "}
              {formatMoney(data.realized_pnl, true)}
            </div>
            {monthly.length === 0 ? (
              <p data-testid="review-empty" className="py-6 text-center text-xs text-slate-500">
                暂无已平仓交易，录入买入后卖出流水即可生成盈亏复盘。
              </p>
            ) : (
              <div className="overflow-x-auto">
                <svg
                  role="img"
                  aria-label="月度盈亏柱状图"
                  data-testid="trade-review-monthly-chart"
                  viewBox={`0 0 ${width} ${height}`}
                  className="h-auto w-full min-w-[480px]"
                >
                  <line x1={60} x2={width - 12} y1={pad.mid} y2={pad.mid} stroke="currentColor" strokeOpacity={0.25} />
                  <text x={54} y={pad.mid + 3} textAnchor="end" fontSize={10} fill="currentColor" fillOpacity={0.5} className="tabular-nums">
                    0
                  </text>
                  <text x={54} y={pad.top + 4} textAnchor="end" fontSize={10} fill="currentColor" fillOpacity={0.5} className="tabular-nums">
                    +{maxAbs.toFixed(0)}
                  </text>
                  <text x={54} y={height - pad.bottom + 8} textAnchor="end" fontSize={10} fill="currentColor" fillOpacity={0.5} className="tabular-nums">
                    -{maxAbs.toFixed(0)}
                  </text>
                  {monthly.map((m, idx) => {
                    const barH = (Math.abs(m.net_pnl) / maxAbs) * half;
                    const x = 70 + idx * cellW;
                    const y = m.net_pnl >= 0 ? pad.mid - barH : pad.mid;
                    const fill = m.net_pnl >= 0 ? "rgba(239, 68, 68, 0.75)" : "rgba(16, 185, 129, 0.75)";
                    return (
                      <g key={m.month} data-testid={`trade-review-bar-${m.month}`}>
                        <rect x={x} y={y} width={Math.min(52, cellW - 26)} height={Math.max(2, barH)} rx={4} fill={fill}>
                          <title>{`${m.month} 净盈亏 ${m.net_pnl.toFixed(2)} · ${m.trade_count} 笔 · 胜率 ${m.win_rate_pct ?? "--"}%`}</title>
                        </rect>
                        <text x={x + 26} y={m.net_pnl >= 0 ? y - 5 : y + barH + 13} textAnchor="middle" fontSize={10} fill="currentColor" className="tabular-nums">
                          {m.net_pnl.toFixed(0)}
                        </text>
                        <text x={x + 26} y={height - 14} textAnchor="middle" fontSize={10} fill="currentColor" fillOpacity={0.65} className="tabular-nums">
                          {m.month}
                        </text>
                      </g>
                    );
                  })}
                </svg>
              </div>
            )}
          </div>

          <div className="overflow-x-auto rounded-lg border border-slate-200 dark:border-white/10">
            <table data-testid="trade-review-buckets" className="w-full text-xs tabular-nums">
              <thead className="bg-slate-50 text-left text-slate-500 dark:bg-white/[0.04]">
                <tr>
                  <th className="px-3 py-2">持仓天数分桶</th>
                  <th className="px-3 py-2 text-right">交易笔数</th>
                  <th className="px-3 py-2 text-right">胜率</th>
                  <th className="px-3 py-2 text-right">净盈亏</th>
                  <th className="px-3 py-2 text-right">平均盈亏</th>
                  <th className="px-3 py-2 text-right">平均持仓天数</th>
                </tr>
              </thead>
              <tbody>
                {data.holding_buckets.map((b) => (
                  <tr key={b.label} data-testid={`review-bucket-${b.label}`} className="border-t border-slate-100 dark:border-white/[0.06]">
                    <td className="px-3 py-2 font-medium">{b.label}</td>
                    <td className="px-3 py-2 text-right">{b.trade_count}</td>
                    <td className="px-3 py-2 text-right">{b.win_rate_pct === null ? "--" : formatPercent(b.win_rate_pct)}</td>
                    <td className="px-3 py-2 text-right">{formatMoney(b.net_pnl, true)}</td>
                    <td className="px-3 py-2 text-right">{formatMoney(b.avg_pnl, true)}</td>
                    <td className="px-3 py-2 text-right">{b.avg_holding_days === null ? "--" : b.avg_holding_days.toFixed(1)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="mt-2 text-[11px] text-slate-500">{data.note}</p>
        </>
      )}
    </section>
  );
}

