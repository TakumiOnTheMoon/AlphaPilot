"use client";

import { useState } from "react";
import { ApiError, runRiskStressTest, type StressTestResponse } from "@/lib/api";

function errText(err: unknown): string {
  return err instanceof ApiError ? `${err.code}: ${err.message}` : "unknown error";
}

function fmtPct(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "—";
  return `${value.toFixed(2)}%`;
}

function fmtRatio(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "—";
  return value.toFixed(2);
}

/** Phase Y Stage 3: stress-test panel for a security (comparison, drawdowns, rolling chart). */
export default function RiskStressPanel({ securityId }: { securityId: number }) {
  const [data, setData] = useState<StressTestResponse | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function onRun() {
    setBusy(true);
    setError(null);
    try {
      const res = await runRiskStressTest({ security_id: securityId, window: 60 });
      setData(res);
    } catch (err) {
      setError(errText(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section
      data-testid="risk-stress-panel"
      className="mb-6 rounded-xl border border-slate-200 p-4 dark:border-white/10"
    >
      <div className="mb-2 flex flex-wrap items-center gap-2">
        <h2 className="text-lg font-medium">压力测试模拟器</h2>
        <span className="rounded bg-amber-100 px-2 py-0.5 text-xs font-medium text-amber-800 dark:bg-amber-900 dark:text-amber-200">
          纯参数冲击 · 确定性
        </span>
        <button
          type="button"
          data-testid="run-stress-test"
          aria-label="运行压力测试"
          onClick={() => void onRun()}
          disabled={busy}
          className="ml-auto rounded bg-slate-900 px-3 py-1.5 text-xs text-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500 disabled:opacity-40 dark:bg-slate-100 dark:text-slate-900"
        >
          {busy ? "计算中…" : "运行压力测试"}
        </button>
      </div>

      {error && (
        <p data-testid="stress-error" className="mb-2 text-xs text-red-600 dark:text-red-400">
          {error}
        </p>
      )}

      {busy && !data && (
        <div data-testid="stress-skeleton" className="space-y-2">
          <div className="h-24 animate-pulse rounded-lg border border-slate-200 bg-slate-100 dark:border-white/10 dark:bg-white/[0.04]" />
          <div className="h-10 animate-pulse rounded-lg border border-slate-200 bg-slate-100 dark:border-white/10 dark:bg-white/[0.04]" />
        </div>
      )}

      {!data && !busy && (
        <p data-testid="stress-empty" className="rounded-lg border border-dashed border-slate-200 p-3 text-sm text-slate-500 dark:border-white/10">
          点击「运行压力测试」查看 4 类情景下的抗压能力与回撤来源。
        </p>
      )}

      {data && (
        <>
          <div className="overflow-x-auto rounded-lg border border-slate-200 dark:border-white/10">
            <table data-testid="stress-table" className="w-full text-xs">
              <thead className="text-slate-500">
                <tr>
                  <th className="px-2 py-1 text-left">情景</th>
                  <th className="px-2 py-1 text-right">总收益(前→后)</th>
                  <th className="px-2 py-1 text-right">夏普(前→后)</th>
                  <th className="px-2 py-1 text-right">最大回撤(前→后)</th>
                  <th
                    className="px-2 py-1 text-right"
                    title="VaR95：日收益左尾 5% 分位；CVaR95：尾部平均损失（通常 CVaR ≤ VaR，负值表示损失）"
                  >
                    VaR95→CVaR95(后)
                  </th>
                </tr>
              </thead>
              <tbody className="tabular-nums">
                {data.scenarios.map((s) => (
                  <tr key={s.scenario} className="border-t border-slate-100 dark:border-white/5">
                    <td className="px-2 py-1">
                      {s.label} <span className="text-slate-500">{s.scenario}</span>
                    </td>
                    <td className="px-2 py-1 text-right">
                      {fmtPct(s.before.total_return_pct)} → {fmtPct(s.after.total_return_pct)}
                    </td>
                    <td className="px-2 py-1 text-right">
                      {fmtRatio(s.before.sharpe_ratio)} → {fmtRatio(s.after.sharpe_ratio)}
                    </td>
                    <td className="px-2 py-1 text-right">
                      {fmtPct(s.before.max_drawdown_pct)} → {fmtPct(s.after.max_drawdown_pct)}
                    </td>
                    <td className="px-2 py-1 text-right">
                      {fmtPct(s.after.var_95)} → {fmtPct(s.after.cvar_95)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <h3 className="mb-1 mt-4 text-sm font-medium">Top 5 回撤区间</h3>
          <div data-testid="stress-drawdowns" className="space-y-1">
            {data.top_drawdowns.map((ep, idx) => (
              <div key={idx} className="flex items-center gap-2 text-xs">
                <span className="w-20 tabular-nums text-slate-500">{fmtPct(ep.depth_pct)}</span>
                <div className="h-2 flex-1 rounded bg-slate-100 dark:bg-white/10">
                  <div
                    className="h-2 rounded bg-red-400"
                    style={{ width: `${Math.min(100, ep.depth_pct * 2)}%` }}
                  />
                </div>
                <span className="text-slate-500">
                  {ep.start_date}→{ep.trough_date}
                  {ep.recovered ? ` · 修复 ${ep.recovery_days} 日` : " · 未修复"}
                </span>
              </div>
            ))}
          </div>

          {data.rolling.length > 0 && (
            <div className="mt-4">
              <h3 className="mb-1 text-sm font-medium">滚动风险（窗口 {data.window}）</h3>
              <RollingChart points={data.rolling.map((p) => p.rolling_sharpe)} label="滚动夏普" />
            </div>
          )}

          <p className="mt-2 text-[11px] text-slate-500">{data.notice}</p>
        </>
      )}
    </section>
  );
}

function RollingChart({ points, label }: { points: number[]; label: string }) {
  const width = 620;
  const height = 128;
  const pad = 20;
  if (points.length < 2) return null;
  const minV = Math.min(...points);
  const maxV = Math.max(...points);
  const span = maxV - minV || 1;
  const stepX = (width - pad * 2) / (points.length - 1);
  const path = points
    .map((v, i) => {
      const x = pad + i * stepX;
      const y = height - pad - ((v - minV) / span) * (height - pad * 2);
      return `${i === 0 ? "M" : "L"}${x.toFixed(1)},${y.toFixed(1)}`;
    })
    .join(" ");
  return (
    <div data-testid="stress-rolling-chart" className="rounded-lg border border-slate-200 p-2 dark:border-white/10">
      <svg viewBox={`0 0 ${width} ${height}`} className="w-full" role="img" aria-label={label}>
        <path d={path} fill="none" stroke="#2563eb" strokeWidth={2} />
      </svg>
    </div>
  );
}

