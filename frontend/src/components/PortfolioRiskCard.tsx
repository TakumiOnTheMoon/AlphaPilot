"use client";

import MonthlyReturnHeatmap from "@/components/MonthlyReturnHeatmap";
import type { PortfolioRiskReport } from "@/lib/api";
import { formatMoney, formatPercent } from "@/lib/format";

function Metric({ label, value, testId }: { label: string; value: string; testId?: string }) {
  return (
    <div className="rounded border border-slate-200 p-2 dark:border-white/10">
      <div className="text-[11px] text-slate-500">{label}</div>
      <div data-testid={testId} className="mt-0.5 text-sm font-semibold tabular-nums">
        {value}
      </div>
    </div>
  );
}

function fmtPct(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "--";
  return `${value.toFixed(2)}%`;
}

/** Phase P: portfolio risk card (concentration CR1/CR3/HHI, drawdowns, rule-based hints). */
export default function PortfolioRiskCard({ report }: { report: PortfolioRiskReport }) {
  const dd = report.drawdown;
  return (
    <section
      data-testid="portfolio-risk-card"
      className="mb-6 rounded-xl border border-slate-200 p-4 dark:border-white/10"
    >
      <div className="mb-2 flex flex-wrap items-center gap-2">
        <h2 className="text-base font-medium">组合风险体检</h2>
        {report.as_of && (
          <span data-testid="risk-as-of" className="text-xs text-slate-500">
            截至 {report.as_of}
          </span>
        )}
        <div className="ml-auto flex flex-wrap items-center gap-1">
          {report.hints.length === 0 ? (
            <span
              data-testid="risk-hint-none"
              className="rounded bg-emerald-100 px-2 py-0.5 text-xs text-emerald-800 dark:bg-emerald-900 dark:text-emerald-200"
            >
              无风险阈值提示
            </span>
          ) : (
            report.hints.map((h) => (
              <span
                key={h.code}
                data-testid={`risk-hint-${h.code}`}
                title={h.message}
                className={`rounded px-2 py-0.5 text-xs ${
                  h.level === "warning"
                    ? "bg-amber-100 text-amber-800 dark:bg-amber-900 dark:text-amber-200"
                    : "bg-slate-100 text-slate-700 dark:bg-white/[0.04] dark:text-slate-200"
                }`}
              >
                {h.code}
              </span>
            ))
          )}
        </div>
      </div>

      <div className="mb-3 grid grid-cols-2 gap-2 sm:grid-cols-4 lg:grid-cols-6">
        <Metric label="持仓数量" value={String(report.position_count)} testId="risk-position-count" />
        <Metric label="CR1 第一大占比" value={fmtPct(report.cr1_pct)} testId="risk-cr1" />
        <Metric label="CR3 前三占比" value={fmtPct(report.cr3_pct)} testId="risk-cr3" />
        <Metric label="CR5 前五占比" value={fmtPct(report.cr5_pct)} testId="risk-cr5" />
        <Metric
          label="HHI 赫芬达尔指数"
          value={report.hhi === null ? "--" : report.hhi.toFixed(4)}
          testId="risk-hhi"
        />
        <Metric
          label="现金占比"
          value={report.cash_share_pct === null ? "--" : fmtPct(report.cash_share_pct)}
          testId="risk-cash-share"
        />
        <Metric
          label="当前回撤"
          value={dd.current_drawdown_pct > 0 ? `-${dd.current_drawdown_pct.toFixed(2)}%` : "0.00%"}
          testId="risk-current-drawdown"
        />
        <Metric
          label="历史最大回撤"
          value={dd.max_drawdown_pct > 0 ? `-${dd.max_drawdown_pct.toFixed(2)}%` : "0.00%"}
          testId="risk-max-drawdown"
        />
        <Metric
          label="最大回撤谷底"
          value={dd.max_drawdown_trough ?? "--"}
          testId="risk-dd-trough"
        />
        <Metric
          label={dd.recovered ? "修复天数" : "未修复已过天数"}
          value={dd.recovery_days === null ? "--" : `${dd.recovery_days} 天`}
          testId="risk-recovery-days"
        />
        <Metric label="市值合计" value={formatMoney(report.total_market_value)} testId="risk-total-mv" />
        <Metric label="现金" value={formatMoney(report.cash, true)} testId="risk-cash" />
      </div>

      <h3 className="mb-1 text-sm font-medium">集中度 Top 持仓</h3>
      {report.top_positions.length === 0 ? (
        <p data-testid="risk-top-empty" className="mb-3 text-xs text-slate-500">
          暂无已估值持仓。
        </p>
      ) : (
        <ol data-testid="risk-top-positions" className="mb-3 space-y-1 text-xs">
          {report.top_positions.slice(0, 5).map((p) => (
            <li
              key={p.security_id}
              data-testid={`risk-pos-${p.security_id}`}
              className="flex flex-wrap items-center gap-2"
            >
              <span className="font-mono">{p.code}</span>
              <span>{p.name}</span>
              {p.is_st && (
                <span className="rounded bg-red-100 px-1 text-[10px] text-red-700 dark:bg-red-900 dark:text-red-200">
                  ST
                </span>
              )}
              <span className="text-slate-500">{p.board_type}</span>
              <span className="ml-auto tabular-nums">
                {formatMoney(p.market_value ?? 0)} · {p.weight_pct === null ? "--" : `${p.weight_pct.toFixed(2)}%`}
              </span>
            </li>
          ))}
        </ol>
      )}

      {report.hints.length > 0 && (
        <ul data-testid="risk-hints" className="mb-3 space-y-1 text-xs">
          {report.hints.map((h) => (
            <li
              key={h.code}
              data-testid={`risk-hint-message-${h.code}`}
              className={
                h.level === "warning" ? "text-amber-700 dark:text-amber-400" : "text-slate-600 dark:text-slate-300"
              }
            >
              · {h.message}
            </li>
          ))}
        </ul>
      )}

      <h3 className="mb-1 text-sm font-medium">月度收益热力图</h3>
      <MonthlyReturnHeatmap cells={report.monthly_returns} />
      <p className="mt-2 text-xs text-slate-500">{report.note}</p>
    </section>
  );
}
