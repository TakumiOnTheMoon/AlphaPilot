"use client";

import { useState } from "react";
import { EquityCurveChart } from "@/components/EquityCurveChart";
import ReturnDistributionChart from "@/components/ReturnDistributionChart";
import TopDrawdownsTable from "@/components/TopDrawdownsTable";
import {
  ApiError,
  REBALANCE_FREQ_LABELS,
  runPortfolioBacktest,
  type BacktestStrategy,
  type EquityPoint,
  type PortfolioBacktestResponse,
  type RebalanceFreq,
  type SecuritySummary,
} from "@/lib/api";
import { formatMoney, formatPercent, pnlColorClass } from "@/lib/format";

function errText(err: unknown): string {
  return err instanceof ApiError ? `${err.code}: ${err.message}` : "unknown error";
}

function toEquityPoints(points: { date: string; equity: number }[]): EquityPoint[] {
  return points.map((p) => ({ date: p.date, equity: p.equity, cash: 0, position: 0, close: 0 }));
}

/** Multi-security equal-weight portfolio backtest panel (Phase N). */
export default function PortfolioBacktestPanel({
  securities,
  initialSelected = [],
}: {
  securities: SecuritySummary[];
  initialSelected?: number[];
}) {
  const [selected, setSelected] = useState<number[]>(initialSelected);
  const [strategy, setStrategy] = useState<BacktestStrategy>("MA_CROSS");
  const [fastWindow, setFastWindow] = useState("5");
  const [slowWindow, setSlowWindow] = useState("20");
  const [lookback, setLookback] = useState("10");
  const [threshold, setThreshold] = useState("2");
  const [initialCash, setInitialCash] = useState("100000");
  const [feeRate, setFeeRate] = useState("0.0003");
  const [slippageBps, setSlippageBps] = useState("5");
  const [benchmarkId, setBenchmarkId] = useState("");
  const [rebalanceFreq, setRebalanceFreq] = useState<RebalanceFreq>("none");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<PortfolioBacktestResponse | null>(null);

  function toggle(id: number) {
    setError(null);
    setSelected((prev) =>
      prev.includes(id) ? prev.filter((v) => v !== id) : prev.length >= 10 ? prev : [...prev, id],
    );
  }

  async function onSubmit() {
    if (selected.length < 2 || selected.length > 10) {
      setError("请选择 2~10 个标的（等权组合）");
      return;
    }
    const cash = Number(initialCash);
    const fee = Number(feeRate);
    const slip = Number(slippageBps);
    if (
      !Number.isFinite(cash) ||
      cash <= 0 ||
      !Number.isFinite(fee) ||
      fee < 0 ||
      !Number.isFinite(slip) ||
      slip < 0
    ) {
      setError("初始资金须 > 0，费率与滑点须为非负数");
      return;
    }
    const params: Record<string, number> =
      strategy === "MA_CROSS"
        ? { fast_window: Number(fastWindow), slow_window: Number(slowWindow) }
        : { lookback_window: Number(lookback), threshold_pct: Number(threshold) };
    setBusy(true);
    setError(null);
    try {
      const res = await runPortfolioBacktest({
        security_ids: selected,
        strategy,
        params,
        initial_cash: cash,
        fee_rate: fee,
        slippage_bps: slip,
        benchmark_security_id: benchmarkId ? Number(benchmarkId) : undefined,
        rebalance_freq: rebalanceFreq,
      });
      setResult(res);
    } catch (err) {
      setError(errText(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section data-testid="portfolio-backtest-panel" className="mb-6">
      <form
        data-testid="portfolio-backtest-form"
        onSubmit={(e) => {
          e.preventDefault();
          void onSubmit();
        }}
        className="rounded-xl border border-slate-200 p-4 dark:border-white/10"
      >
        <h2 className="mb-1 text-lg font-medium">多标的等权组合回测</h2>
        <p className="mb-3 text-xs text-slate-500">
          选择 2~10 个标的，按等权分配初始资金独立执行确定性回测（T+1、涨跌停含 ST ±5%、停牌跳过、完整费用模型），
          合并为组合净值曲线并显示各标的收益贡献。仅历史模拟，不写真实账本。
        </p>

        <div className="mb-3 max-h-40 overflow-y-auto rounded border border-slate-200 p-2 text-xs dark:border-white/10">
          {securities.map((s) => (
            <label key={s.security_id} className="mr-4 inline-flex items-center gap-1">
              <input
                type="checkbox"
                data-testid={`pf-sec-${s.security_id}`}
                checked={selected.includes(s.security_id)}
                onChange={() => toggle(s.security_id)}
              />
              {s.code} {s.name}
            </label>
          ))}
        </div>

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-4">
          <label className="block text-xs text-slate-600 dark:text-slate-300">
            <span className="mb-1 block">策略</span>
            <select
              data-testid="pf-strategy"
              value={strategy}
              onChange={(e) => setStrategy(e.target.value as BacktestStrategy)}
              className="w-full rounded border border-slate-300 px-2 py-1.5 text-sm dark:border-white/10 dark:bg-white/[0.04]"
            >
              <option value="MA_CROSS">MA_CROSS</option>
              <option value="MOMENTUM">MOMENTUM</option>
            </select>
          </label>
          {strategy === "MA_CROSS" ? (
            <>
              <label className="block text-xs text-slate-600 dark:text-slate-300">
                <span className="mb-1 block">快线窗口</span>
                <input inputMode="numeric" value={fastWindow} onChange={(e) => setFastWindow(e.target.value)} className="w-full rounded border border-slate-300 px-2 py-1.5 text-sm dark:border-white/10 dark:bg-white/[0.04]" />
              </label>
              <label className="block text-xs text-slate-600 dark:text-slate-300">
                <span className="mb-1 block">慢线窗口</span>
                <input inputMode="numeric" value={slowWindow} onChange={(e) => setSlowWindow(e.target.value)} className="w-full rounded border border-slate-300 px-2 py-1.5 text-sm dark:border-white/10 dark:bg-white/[0.04]" />
              </label>
            </>
          ) : (
            <>
              <label className="block text-xs text-slate-600 dark:text-slate-300">
                <span className="mb-1 block">回看窗口(日)</span>
                <input inputMode="numeric" value={lookback} onChange={(e) => setLookback(e.target.value)} className="w-full rounded border border-slate-300 px-2 py-1.5 text-sm dark:border-white/10 dark:bg-white/[0.04]" />
              </label>
              <label className="block text-xs text-slate-600 dark:text-slate-300">
                <span className="mb-1 block">动量阈值(%)</span>
                <input inputMode="decimal" value={threshold} onChange={(e) => setThreshold(e.target.value)} className="w-full rounded border border-slate-300 px-2 py-1.5 text-sm dark:border-white/10 dark:bg-white/[0.04]" />
              </label>
            </>
          )}
          <label className="block text-xs text-slate-600 dark:text-slate-300">
            <span className="mb-1 block">初始资金</span>
            <input inputMode="decimal" value={initialCash} onChange={(e) => setInitialCash(e.target.value)} className="w-full rounded border border-slate-300 px-2 py-1.5 text-sm dark:border-white/10 dark:bg-white/[0.04]" />
          </label>
          <label className="block text-xs text-slate-600 dark:text-slate-300">
            <span className="mb-1 block">手续费率</span>
            <input inputMode="decimal" value={feeRate} onChange={(e) => setFeeRate(e.target.value)} className="w-full rounded border border-slate-300 px-2 py-1.5 text-sm dark:border-white/10 dark:bg-white/[0.04]" />
          </label>
          <label className="block text-xs text-slate-600 dark:text-slate-300">
            <span className="mb-1 block">滑点(bps)</span>
            <input inputMode="decimal" value={slippageBps} onChange={(e) => setSlippageBps(e.target.value)} className="w-full rounded border border-slate-300 px-2 py-1.5 text-sm dark:border-white/10 dark:bg-white/[0.04]" />
          </label>
          <label className="block text-xs text-slate-600 dark:text-slate-300">
            <span className="mb-1 block">基准指数(可选)</span>
            <select
              data-testid="pf-benchmark"
              value={benchmarkId}
              onChange={(e) => setBenchmarkId(e.target.value)}
              className="w-full rounded border border-slate-300 px-2 py-1.5 text-sm dark:border-white/10 dark:bg-white/[0.04]"
            >
              <option value="">不对比基准</option>
              {securities.filter((s) => s.security_type === "index").map((s) => (
                <option key={s.security_id} value={s.security_id}>
                  {s.code} {s.name}
                </option>
              ))}
            </select>
          </label>
          <label className="block text-xs text-slate-600 dark:text-slate-300">
            <span className="mb-1 block">再平衡频率</span>
            <select
              data-testid="pf-rebalance-freq"
              value={rebalanceFreq}
              onChange={(e) => setRebalanceFreq(e.target.value as RebalanceFreq)}
              className="w-full rounded border border-slate-300 px-2 py-1.5 text-sm dark:border-white/10 dark:bg-white/[0.04]"
            >
              {(Object.keys(REBALANCE_FREQ_LABELS) as RebalanceFreq[]).map((freq) => (
                <option key={freq} value={freq}>
                  {REBALANCE_FREQ_LABELS[freq]}
                </option>
              ))}
            </select>
          </label>
        </div>

        <div className="mt-3 flex flex-wrap items-center gap-3">
          <button
            type="submit"
            data-testid="pf-submit"
            disabled={busy}
            className="rounded bg-slate-900 px-4 py-1.5 text-sm text-white disabled:opacity-40 dark:bg-slate-100 dark:text-slate-900"
          >
            {busy ? "运行中…" : "执行组合回测"}
          </button>
          <span data-testid="pf-selected-count" className="text-xs text-slate-500">
            已选 {selected.length}/10
          </span>
          {error && (
            <span data-testid="pf-error" className="text-xs text-red-600 dark:text-red-400">
              {error}
            </span>
          )}
        </div>
      </form>


      {result && (
        <section data-testid="pf-result" className="mt-4">
          <h3 className="mb-2 text-base font-medium">
            组合回测结果 · {result.strategy} · {result.symbols.length} 个标的等权 · 再平衡：
            {REBALANCE_FREQ_LABELS[(result.rebalance_freq as RebalanceFreq) ?? "none"] ?? "不调仓"}
          </h3>
          <div className="mb-3 grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
            <Metric
              label="组合总收益"
              value={formatPercent(result.metrics.total_return_pct)}
              valueClass={pnlColorClass(result.metrics.total_return_pct)}
            />
            <Metric label="年化收益" value={formatPercent(result.metrics.annualized_return_pct)} />
            <Metric
              label="最大回撤"
              value={formatPercent(-Math.abs(result.metrics.max_drawdown_pct))}
            />
            <Metric label="夏普比率" value={formatPercent(result.metrics.sharpe_ratio)} />
            <Metric label="卡玛比率" value={formatPercent(result.metrics.calmar_ratio)} />
            <Metric label="交易次数" value={String(result.metrics.trade_count)} />
          </div>

          <div data-testid="pf-equity-chart" className="mb-4">
            <EquityCurveChart
              points={toEquityPoints(result.equity_curve)}
              benchmark={
                result.benchmark_curve.length > 0
                  ? toEquityPoints(result.benchmark_curve)
                  : undefined
              }
            />
          </div>

          <div className="overflow-x-auto rounded border border-slate-200 dark:border-white/10">
            <table className="w-full text-xs tabular-nums">
              <thead className="bg-slate-50 text-left text-slate-500 dark:bg-white/[0.04]">
                <tr>
                  <th className="px-2 py-1">标的</th>
                  <th className="px-2 py-1 text-right">权重%</th>
                  <th className="px-2 py-1 text-right">分配资金</th>
                  <th className="px-2 py-1 text-right">期末权益</th>
                  <th className="px-2 py-1 text-right">收益率</th>
                  <th className="px-2 py-1 text-right">贡献(总组合%)</th>
                  <th className="px-2 py-1 text-right">交易次数</th>
                  <th className="px-2 py-1 text-right">涨跌停%</th>
                </tr>
              </thead>
              <tbody>
                {result.symbols.map((s) => (
                  <tr
                    key={s.security_id}
                    className="border-t border-slate-100 dark:border-white/[0.06]"
                  >
                    <td className="px-2 py-1">
                      {s.code} {s.name}
                    </td>
                    <td className="px-2 py-1 text-right">{s.weight_pct.toFixed(1)}</td>
                    <td className="px-2 py-1 text-right">{formatMoney(s.allocation)}</td>
                    <td className="px-2 py-1 text-right">{formatMoney(s.final_equity)}</td>
                    <td className={`px-2 py-1 text-right ${pnlColorClass(s.total_return_pct)}`}>
                      {formatPercent(s.total_return_pct)}
                    </td>
                    <td className={`px-2 py-1 text-right ${pnlColorClass(s.contribution_pct)}`}>
                      {formatPercent(s.contribution_pct)}
                    </td>
                    <td className="px-2 py-1 text-right">{s.trade_count}</td>
                    <td className="px-2 py-1 text-right">{s.limit_up_pct.toFixed(0)}%</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {result.analytics && (
            <section data-testid="pf-analytics" className="mb-4">
              <h4 className="mb-2 text-sm font-medium">回测诊断</h4>
              <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                <div
                  data-testid="pf-return-distribution"
                  className="rounded border border-slate-200 p-2 dark:border-white/10"
                >
                  <div className="mb-1 text-xs font-medium">日收益率分布</div>
                  <ReturnDistributionChart distribution={result.analytics.return_distribution} />
                </div>
                <div
                  data-testid="pf-top-drawdowns"
                  className="rounded border border-slate-200 p-2 dark:border-white/10"
                >
                  <div className="mb-1 text-xs font-medium">Top 3 回撤区间</div>
                  <TopDrawdownsTable drawdowns={result.analytics.top_drawdowns} />
                </div>
              </div>
              {result.analytics.rolling.length > 0 ? (
                <p data-testid="pf-rolling-summary" className="mt-2 text-xs text-slate-500">
                  滚动 {result.analytics.rolling_window} 日最新：夏普{" "}
                  {result.analytics.rolling[result.analytics.rolling.length - 1].sharpe.toFixed(2)} ·
                  年化波动{" "}
                  {result.analytics.rolling[
                    result.analytics.rolling.length - 1
                  ].annualized_volatility_pct.toFixed(2)}
                  %（序列共 {result.analytics.rolling.length} 个点）
                </p>
              ) : (
                <p data-testid="pf-rolling-summary" className="mt-2 text-xs text-slate-500">
                  滚动 {result.analytics.rolling_window} 日指标：数据不足（需至少{" "}
                  {result.analytics.rolling_window + 1} 个交易日）
                </p>
              )}
            </section>
          )}
          <p className="mt-2 text-xs text-slate-500">{result.notice}</p>
        </section>
      )}
    </section>
  );
}

function Metric({
  label,
  value,
  valueClass,
}: {
  label: string;
  value: string;
  valueClass?: string;
}) {
  return (
    <div className="rounded border border-slate-200 p-2 dark:border-white/10">
      <div className="text-[11px] text-slate-500">{label}</div>
      <div className={`mt-0.5 text-sm font-semibold tabular-nums ${valueClass ?? ""}`}>
        {value}
      </div>
    </div>
  );
}

