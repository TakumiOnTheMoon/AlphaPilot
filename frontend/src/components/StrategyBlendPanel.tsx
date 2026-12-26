"use client";

import { useMemo, useState } from "react";
import {
  ApiError,
  fetchBlendAttribution,
  runBlendStrategies,
  type BacktestStrategy,
  type BlendAttributionResponse,
  type BlendStrategiesResponse,
  type SecuritySummary,
} from "@/lib/api";

const STRATEGIES: { key: BacktestStrategy; label: string; color: string }[] = [
  { key: "MA_CROSS", label: "双均线", color: "#2563eb" },
  { key: "MOMENTUM", label: "动量", color: "#d97706" },
  { key: "bollinger_reversion", label: "布林", color: "#7c3aed" },
  { key: "turtle_breakout", label: "海龟", color: "#0891b2" },
  { key: "rsi_reversion", label: "RSI", color: "#be185d" },
];

const EQUAL_WEIGHTS: Record<string, number> = Object.fromEntries(
  STRATEGIES.map((s) => [s.key, 20]),
);

function errText(err: unknown): string {
  return err instanceof ApiError ? `${err.code}: ${err.message}` : "unknown error";
}

function fmtPct(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "--";
  return `${value.toFixed(2)}%`;
}

function curveMetrics(curve: number[], initialCash: number) {
  if (!curve.length || initialCash <= 0) return { total: 0, sharpe: 0, maxDd: 0 };
  let peak = 0;
  let maxDd = 0;
  for (const eq of curve) {
    peak = Math.max(peak, eq);
    if (peak > 0) maxDd = Math.max(maxDd, ((peak - eq) / peak) * 100);
  }
  const returns: number[] = [];
  for (let i = 1; i < curve.length; i += 1) {
    if (curve[i - 1] > 0) returns.push((curve[i] - curve[i - 1]) / curve[i - 1]);
  }
  const mean = returns.length ? returns.reduce((a, b) => a + b, 0) / returns.length : 0;
  const variance = returns.length
    ? returns.reduce((a, b) => a + (b - mean) ** 2, 0) / returns.length
    : 0;
  const sharpe = variance > 0 ? (mean / Math.sqrt(variance)) * Math.sqrt(252) : 0;
  return {
    total: ((curve[curve.length - 1] - initialCash) / initialCash) * 100,
    sharpe,
    maxDd,
  };
}

/** U08: multi-strategy weighted blend with responsive SVG multi-curve comparison. */
export default function StrategyBlendPanel({ securities }: { securities: SecuritySummary[] }) {
  const initialSecurity = useMemo(
    () =>
      String(
        (securities.find((s) => s.security_type === "stock") ?? securities[0])?.security_id ?? "",
      ),
    [securities],
  );
  const [securityId, setSecurityId] = useState(initialSecurity);
  const [weights, setWeights] = useState<Record<string, number>>({ ...EQUAL_WEIGHTS });
  const [executionMode, setExecutionMode] = useState<
    "stateless_target_weight" | "stateful_event"
  >("stateless_target_weight");
  const [data, setData] = useState<BlendStrategiesResponse | null>(null);
  const [attribution, setAttribution] = useState<BlendAttributionResponse | null>(null);
  const [visible, setVisible] = useState<Record<string, boolean>>({});
  const [hoverIdx, setHoverIdx] = useState<number | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const weightTotal = STRATEGIES.reduce((sum, s) => sum + (weights[s.key] || 0), 0);

  async function onRun() {
    if (!securityId) {
      setError("请选择标的");
      return;
    }
    if (weightTotal <= 0) {
      setError("权重总和必须大于 0");
      return;
    }
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const payload = {
        symbol: Number(securityId),
        weights,
        execution_mode: executionMode,
      };
      const res = await runBlendStrategies(payload);
      setData(res);
      setHoverIdx(null);
      const initial = res.blended_curve[0] ?? 100000;
      setNotice(
        `已合成 ${Object.keys(res.strategy_curves).length} 个策略 · 组合总收益 ${fmtPct(res.blended_metrics.total_return_pct)}（基准 ${initial.toFixed(0)}）。`,
      );
      try {
        const attr = await fetchBlendAttribution(payload);
        setAttribution(attr);
      } catch {
        setAttribution(null);
      }
    } catch (err) {
      setError(errText(err));
    } finally {
      setBusy(false);
    }
  }


  const chart = useMemo(() => {
    if (!data || data.dates.length < 2) return null;
    const allValues: number[] = [];
    if (visible.blended !== false) allValues.push(...data.blended_curve);
    for (const s of STRATEGIES) {
      if (visible[s.key] !== false && data.strategy_curves[s.key]) {
        allValues.push(...data.strategy_curves[s.key]);
      }
    }
    if (!allValues.length) return null;
    const min = Math.min(...allValues);
    const max = Math.max(...allValues);
    const pad = Math.max(1, (max - min) * 0.08);
    const lo = min - pad;
    const hi = max + pad;
    const n = data.dates.length;
    const x = (i: number) => 40 + (i / (n - 1)) * 640;
    const y = (v: number) => 210 - ((v - lo) / (hi - lo)) * 185;
    const path = (values: number[]) =>
      values.map((v, i) => `${i === 0 ? "M" : "L"}${x(i).toFixed(1)},${y(v).toFixed(1)}`).join(" ");
    return { lo, hi, n, x, y, path };
  }, [data, visible]);

  function toggleVisible(key: string) {
    setVisible((prev) => ({ ...prev, [key]: prev[key] === false ? true : false }));
  }

  const initialCash = data?.blended_curve[0] || 100000;

  return (
    <section
      data-testid="strategy-blend-panel"
      className="mb-6 rounded-xl border border-slate-200 p-4 dark:border-white/10"
    >
      <h2 className="mb-1 text-lg font-medium">多策略权重叠加 & 资金曲线对比</h2>
      <p className="mb-3 text-xs text-slate-500">
        同一标的/区间/费用下分别运行所选策略默认参数，对齐共同交易日按权重合成组合净值曲线；仅历史模拟，不构成投资建议。
      </p>

      <div className="mb-3 flex flex-wrap items-end gap-3">
        <label className="w-48 text-xs">
          <span className="mb-1 block text-slate-500">标的</span>
          <select
            data-testid="blend-security"
            value={securityId}
            onChange={(e) => setSecurityId(e.target.value)}
            className="w-full rounded border border-slate-300 px-2 py-1.5 text-sm dark:border-white/10 dark:bg-white/[0.04]"
          >
            <option value="">选择标的…</option>
            {securities.map((s) => (
              <option key={s.security_id} value={s.security_id}>
                {s.code} {s.name}
              </option>
            ))}
          </select>
        </label>
        <label className="w-44 text-xs">
          <span className="mb-1 block text-slate-500">执行口径</span>
          <select
            data-testid="blend-execution-mode"
            value={executionMode}
            onChange={(e) =>
              setExecutionMode(e.target.value as "stateless_target_weight" | "stateful_event")
            }
            className="w-full rounded border border-slate-300 px-2 py-1.5 text-sm dark:border-white/10 dark:bg-white/[0.04]"
          >
            <option value="stateless_target_weight">无状态目标仓位</option>
            <option value="stateful_event">严格状态机</option>
          </select>
        </label>
        <button
          type="button"
          data-testid="blend-equal-weights"
          onClick={() => setWeights({ ...EQUAL_WEIGHTS })}
          className="rounded border border-slate-300 px-3 py-1.5 text-xs hover:bg-slate-100 dark:border-white/10 dark:hover:bg-white/[0.06]"
        >
          一键等权
        </button>
        <button
          type="button"
          data-testid="blend-run"
          onClick={() => void onRun()}
          disabled={busy}
          className="ml-auto rounded bg-slate-900 px-3 py-1.5 text-sm text-white disabled:opacity-40 dark:bg-slate-100 dark:text-slate-900"
        >
          {busy ? "合成中…" : "运行权重叠加"}
        </button>
      </div>

      <div data-testid="blend-weights" className="mb-3 grid grid-cols-2 gap-2 sm:grid-cols-5">
        {STRATEGIES.map((s) => (
          <label key={s.key} className="text-xs">
            <span className="mb-1 flex items-center justify-between text-slate-500">
              <span>{s.label}</span>
              <span className="tabular-nums">
                {weightTotal > 0 ? `${(((weights[s.key] || 0) / weightTotal) * 100).toFixed(0)}%` : "0%"}
              </span>
            </span>
            <input
              type="number"
              min={0}
              step={1}
              data-testid={`blend-weight-${s.key}`}
              value={weights[s.key] ?? 0}
              onChange={(e) =>
                setWeights((prev) => ({
                  ...prev,
                  [s.key]: Math.max(0, Number(e.target.value) || 0),
                }))
              }
              className="w-full rounded border border-slate-300 px-2 py-1 text-xs tabular-nums dark:border-white/10 dark:bg-white/[0.04]"
            />
          </label>
        ))}
      </div>
      <p data-testid="blend-normalized-hint" className="mb-2 text-[11px] text-slate-500">
        自动归一化提示：当前权重总和 {weightTotal}，后端将按比例归一化至 100%。
      </p>



      {error && <p className="mb-2 text-xs text-red-600 dark:text-red-400">{error}</p>}
      {notice && (
        <p data-testid="blend-notice" className="mb-2 text-xs text-emerald-600 dark:text-emerald-400">
          {notice}
        </p>
      )}

      {data && chart ? (
        <>
          <div className="mb-2 flex flex-wrap items-center gap-2" data-testid="blend-legend">
            <button
              type="button"
              data-testid="blend-legend-blended"
              onClick={() => toggleVisible("blended")}
              className={`rounded-full border px-2 py-0.5 text-[11px] ${
                visible.blended === false ? "opacity-40" : "border-slate-900 dark:border-slate-200"
              }`}
            >
              <span className="mr-1 inline-block h-1.5 w-3 rounded bg-slate-900 align-middle dark:bg-slate-100" />
              组合净值
            </button>
            {STRATEGIES.filter((s) => data.strategy_curves[s.key]).map((s) => (
              <button
                key={s.key}
                type="button"
                data-testid={`blend-legend-${s.key}`}
                onClick={() => toggleVisible(s.key)}
                className={`rounded-full border border-slate-200 px-2 py-0.5 text-[11px] dark:border-white/10 ${
                  visible[s.key] === false ? "opacity-40" : ""
                }`}
              >
                <span
                  className="mr-1 inline-block h-1.5 w-3 rounded align-middle"
                  style={{ backgroundColor: s.color }}
                />
                {s.label}
              </button>
            ))}
          </div>

          <div className="overflow-x-auto rounded-lg border border-slate-200 dark:border-white/10">
            <svg
              data-testid="blend-curves-svg"
              viewBox="0 0 700 230"
              className="h-56 w-full min-w-[520px]"
              role="img"
              aria-label="多策略权重叠加净值曲线对比"
              onMouseMove={(e) => {
                const rect = e.currentTarget.getBoundingClientRect();
                const rel = ((e.clientX - rect.left) / rect.width) * 700;
                const idx = Math.round(((rel - 40) / 640) * (chart.n - 1));
                setHoverIdx(Math.max(0, Math.min(chart.n - 1, idx)));
              }}
              onMouseLeave={() => setHoverIdx(null)}
            >
              {[0, 0.25, 0.5, 0.75, 1].map((t) => (
                <line
                  key={t}
                  x1={40}
                  x2={680}
                  y1={25 + t * 185}
                  y2={25 + t * 185}
                  stroke="currentColor"
                  strokeOpacity={0.08}
                  strokeWidth={1}
                />
              ))}
              {STRATEGIES.filter((s) => data.strategy_curves[s.key] && visible[s.key] !== false).map(
                (s) => (
                  <path
                    key={s.key}
                    d={chart.path(data.strategy_curves[s.key])}
                    fill="none"
                    stroke={s.color}
                    strokeOpacity={0.45}
                    strokeWidth={1.4}
                  />
                ),
              )}
              {visible.blended !== false && (
                <path
                  d={chart.path(data.blended_curve)}
                  fill="none"
                  stroke="currentColor"
                  strokeWidth={2.4}
                  strokeLinejoin="round"
                />
              )}
              {hoverIdx !== null && (
                <line
                  x1={chart.x(hoverIdx)}
                  x2={chart.x(hoverIdx)}
                  y1={20}
                  y2={215}
                  stroke="currentColor"
                  strokeOpacity={0.3}
                  strokeDasharray="3 3"
                />
              )}
            </svg>
          </div>

          {hoverIdx !== null && (
            <p data-testid="blend-hover" className="mt-1 text-[11px] tabular-nums text-slate-500">
              {data.dates[hoverIdx]} · 组合 {data.blended_curve[hoverIdx]?.toFixed(0)} ·{" "}
              {STRATEGIES.filter((s) => data.strategy_curves[s.key])
                .map((s) => `${s.label} ${data.strategy_curves[s.key][hoverIdx]?.toFixed(0)}`)
                .join(" / ")}
            </p>
          )}

          <div className="mt-3 overflow-x-auto rounded-lg border border-slate-200 dark:border-white/10">
            <table data-testid="blend-metrics-table" className="w-full text-xs tabular-nums">
              <thead className="text-slate-500">
                <tr>
                  <th className="px-2 py-1 text-left">曲线</th>
                  <th className="px-2 py-1 text-right">归一化权重</th>
                  <th className="px-2 py-1 text-right">总收益</th>
                  <th className="px-2 py-1 text-right">夏普</th>
                  <th className="px-2 py-1 text-right">最大回撤</th>
                </tr>
              </thead>
              <tbody>
                <tr className="border-t border-slate-100 font-semibold dark:border-white/5">
                  <td className="px-2 py-1">组合净值</td>
                  <td className="px-2 py-1 text-right">100%</td>
                  <td className="px-2 py-1 text-right">{fmtPct(data.blended_metrics.total_return_pct)}</td>
                  <td className="px-2 py-1 text-right">{data.blended_metrics.sharpe_ratio.toFixed(2)}</td>
                  <td className="px-2 py-1 text-right">{fmtPct(data.blended_metrics.max_drawdown_pct)}</td>
                </tr>
                {STRATEGIES.filter((s) => data.strategy_curves[s.key]).map((s) => {
                  const m = curveMetrics(data.strategy_curves[s.key], initialCash);
                  return (
                    <tr key={s.key} className="border-t border-slate-100 dark:border-white/5">
                      <td className="px-2 py-1">{s.label}</td>
                      <td className="px-2 py-1 text-right">
                        {((data.normalized_weights[s.key] ?? 0) * 100).toFixed(0)}%
                      </td>
                      <td className="px-2 py-1 text-right">{fmtPct(m.total)}</td>
                      <td className="px-2 py-1 text-right">{m.sharpe.toFixed(2)}</td>
                      <td className="px-2 py-1 text-right">{fmtPct(m.maxDd)}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          {data.degraded_strategies.length > 0 && (
            <p className="mt-2 text-[11px] text-amber-600 dark:text-amber-400">
              日线不足已跳过：{data.degraded_strategies.join(", ")}
            </p>
          )}
        </>
      ) : (
        <p data-testid="blend-empty" className="text-xs text-slate-500">
          设置权重并运行后展示组合与各策略净值曲线。
        </p>
      )}
      {data?.notice && <p className="mt-2 text-[11px] text-slate-500">{data.notice}</p>}

      {attribution && (
        <div data-testid="blend-attribution" className="mt-5 border-t border-slate-200 pt-4 dark:border-white/10">
          <h3 className="mb-2 text-sm font-medium">组合风险归因</h3>

          <div className="mb-3">
            <p className="mb-1 text-xs text-slate-500">Top 3 回撤区间</p>
            <div className="overflow-x-auto rounded-lg border border-slate-200 dark:border-white/10">
              <table data-testid="blend-drawdowns-table" className="w-full text-xs tabular-nums">
                <thead className="text-slate-500">
                  <tr>
                    <th className="px-2 py-1 text-left">起始</th>
                    <th className="px-2 py-1 text-left">谷底</th>
                    <th className="px-2 py-1 text-left">修复</th>
                    <th className="px-2 py-1 text-right">深度</th>
                    <th className="px-2 py-1 text-right">持续天数</th>
                    <th className="px-2 py-1 text-right">修复天数</th>
                    <th className="px-2 py-1 text-left">状态</th>
                  </tr>
                </thead>
                <tbody>
                  {attribution.top_drawdowns.length === 0 ? (
                    <tr>
                      <td colSpan={7} className="px-2 py-1 text-slate-500">
                        无显著回撤
                      </td>
                    </tr>
                  ) : (
                    attribution.top_drawdowns.map((ep, idx) => (
                      <tr key={`${ep.start_date}-${idx}`} className="border-t border-slate-100 dark:border-white/5">
                        <td className="px-2 py-1">{ep.start_date}</td>
                        <td className="px-2 py-1">{ep.trough_date}</td>
                        <td className="px-2 py-1">{ep.recovery_date ?? "--"}</td>
                        <td className="px-2 py-1 text-right">{fmtPct(-Math.abs(ep.depth_pct))}</td>
                        <td className="px-2 py-1 text-right">{ep.duration_days}</td>
                        <td className="px-2 py-1 text-right">{ep.recovery_days}</td>
                        <td className="px-2 py-1">{ep.status === "recovering" ? "修复中" : "已修复"}</td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </div>

          <div className="mb-3">
            <p className="mb-1 text-xs text-slate-500">月度收益矩阵（%）</p>
            <div className="overflow-x-auto rounded-lg border border-slate-200 dark:border-white/10">
              <table data-testid="blend-monthly-matrix" className="w-full text-xs tabular-nums">
                <thead className="text-slate-500">
                  <tr>
                    <th className="px-2 py-1 text-left">年</th>
                    {attribution.monthly.months.map((m) => (
                      <th key={m} className="px-2 py-1 text-right">{m}月</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {attribution.monthly.years.map((year, yi) => (
                    <tr key={year} className="border-t border-slate-100 dark:border-white/5">
                      <td className="px-2 py-1 font-medium">{year}</td>
                      {attribution.monthly.matrix[yi]?.map((val, mi) => (
                        <td key={mi} className="px-1 py-1 text-right">
                          <span
                            className={`inline-block min-w-[3rem] rounded px-1 py-0.5 text-right ${
                              val === null || val === undefined
                                ? "text-slate-300 dark:text-slate-600"
                                : val > 0
                                  ? "bg-emerald-500/15 text-emerald-700 dark:text-emerald-300"
                                  : val < 0
                                    ? "bg-rose-500/15 text-rose-700 dark:text-rose-300"
                                    : "bg-slate-100 text-slate-500 dark:bg-white/[0.05]"
                            }`}
                          >
                            {val === null || val === undefined ? "—" : val.toFixed(1)}
                          </span>
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          <div>
            <p className="mb-1 text-xs text-slate-500">策略收益贡献度（权重 × 子策略收益）</p>
            <div data-testid="blend-contributions" className="space-y-1.5">
              {attribution.contributions.map((c) => {
                const width = Math.min(100, Math.max(0, Math.abs(c.contribution_pct) * 4));
                return (
                  <div key={c.strategy} className="flex items-center gap-2 text-xs tabular-nums">
                    <span className="w-36 shrink-0 truncate">{c.strategy}</span>
                    <div className="h-2 flex-1 overflow-hidden rounded bg-slate-100 dark:bg-white/[0.06]">
                      <div
                        className={`h-full rounded ${c.contribution_pct >= 0 ? "bg-emerald-500/60" : "bg-rose-500/60"}`}
                        style={{ width: `${width}%` }}
                      />
                    </div>
                    <span className="w-20 text-right">{fmtPct(c.contribution_pct)}</span>
                  </div>
                );
              })}
            </div>
          </div>
        </div>
      )}
    </section>
  );
}

