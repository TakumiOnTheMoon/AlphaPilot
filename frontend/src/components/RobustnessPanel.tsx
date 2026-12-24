"use client";

import { useMemo, useState } from "react";
import FanChart from "@/components/FanChart";
import WindowComparisonChart from "@/components/WindowComparisonChart";
import { Badge, EmptyHint, SectionCard, StatCard, StatGrid, inputClass, primaryButtonClass } from "@/components/Ui";
import {
  ApiError,
  runMonteCarlo,
  runWalkForward,
  type BacktestRun,
  type BacktestStrategy,
  type GridSortBy,
  type MonteCarloResponse,
  type SecuritySummary,
  type WalkForwardResponse,
} from "@/lib/api";

function errText(err: unknown): string {
  return err instanceof ApiError ? `${err.code}: ${err.message}` : "unknown error";
}
function pct(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "--";
  return `${value > 0 ? "+" : ""}${value.toFixed(2)}%`;
}
function ratio(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "--";
  return value.toFixed(2);
}

/** Phase S: Walk-Forward + Monte Carlo robustness lab (read-only). */
export default function RobustnessPanel({
  securities,
  runs,
}: {
  securities: SecuritySummary[];
  runs: BacktestRun[];
}) {
  const stocks = useMemo(() => securities.filter((s) => s.security_type !== "index"), [securities]);
  const [securityId, setSecurityId] = useState(stocks[0] ? String(stocks[0].security_id) : "");
  const [strategy, setStrategy] = useState<BacktestStrategy>("MA_CROSS");
  const [trainDays, setTrainDays] = useState("30");
  const [testDays, setTestDays] = useState("10");
  const [stepDays, setStepDays] = useState("10");
  const [sortBy, setSortBy] = useState<GridSortBy>("in_sample_total_return");
  const [wfBusy, setWfBusy] = useState(false);
  const [wfError, setWfError] = useState<string | null>(null);
  const [wf, setWf] = useState<WalkForwardResponse | null>(null);
  const [runId, setRunId] = useState(runs[0] ? String(runs[0].id) : "");
  const [paths, setPaths] = useState("500");
  const [seed, setSeed] = useState("42");
  const [mcBusy, setMcBusy] = useState(false);
  const [mcError, setMcError] = useState<string | null>(null);
  const [mc, setMc] = useState<MonteCarloResponse | null>(null);

  async function onWalkForward() {
    if (!securityId) {
      setWfError("请选择标的");
      return;
    }
    const train = Number(trainDays);
    const test = Number(testDays);
    const step = Number(stepDays);
    if (![train, test, step].every((v) => Number.isInteger(v) && v > 0)) {
      setWfError("train/test/step 必须为正整数");
      return;
    }
    setWfBusy(true);
    setWfError(null);
    try {
      setWf(
        await runWalkForward({
          security_id: Number(securityId),
          strategy,
          train_days: train,
          test_days: test,
          step_days: step,
          sort_by: sortBy,
        }),
      );
    } catch (err) {
      setWfError(errText(err));
    } finally {
      setWfBusy(false);
    }
  }

  async function onMonteCarlo() {
    if (!runId) {
      setMcError("请先选择一条已保存的回测记录");
      return;
    }
    setMcBusy(true);
    setMcError(null);
    try {
      setMc(
        await runMonteCarlo({
          run_id: Number(runId),
          n_paths: Number(paths) || 500,
          seed: Number(seed) || 42,
        }),
      );
    } catch (err) {
      setMcError(errText(err));
    } finally {
      setMcBusy(false);
    }
  }

  return (
    <div data-testid="robustness-panel" className="space-y-5">
      <SectionCard
        title="策略稳健性检验"
        subtitle="Walk-Forward 训练期寻优 + 测试期独立验证；蒙特卡洛固定种子 Bootstrap 压力测试。仅历史模拟，不写账本、不接券商。"
      >
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-3 lg:grid-cols-6">
          <label className="text-xs text-slate-500 dark:text-slate-400">
            <span className="mb-1 block">标的</span>
            <select data-testid="wf-security" value={securityId} onChange={(e) => setSecurityId(e.target.value)} className={inputClass}>
              <option value="">选择标的…</option>
              {stocks.map((s) => (
                <option key={s.security_id} value={s.security_id}>{s.code} {s.name}</option>
              ))}
            </select>
          </label>
          <label className="text-xs text-slate-500 dark:text-slate-400">
            <span className="mb-1 block">策略</span>
            <select data-testid="wf-strategy" value={strategy} onChange={(e) => setStrategy(e.target.value as BacktestStrategy)} className={inputClass}>
              <option value="MA_CROSS">MA_CROSS</option>
              <option value="MOMENTUM">MOMENTUM</option>
            </select>
          </label>
          <label className="text-xs text-slate-500 dark:text-slate-400">
            <span className="mb-1 block">训练窗口(日)</span>
            <input data-testid="wf-train-days" inputMode="numeric" value={trainDays} onChange={(e) => setTrainDays(e.target.value)} className={inputClass} />
          </label>
          <label className="text-xs text-slate-500 dark:text-slate-400">
            <span className="mb-1 block">测试窗口(日)</span>
            <input data-testid="wf-test-days" inputMode="numeric" value={testDays} onChange={(e) => setTestDays(e.target.value)} className={inputClass} />
          </label>
          <label className="text-xs text-slate-500 dark:text-slate-400">
            <span className="mb-1 block">步进(日)</span>
            <input data-testid="wf-step-days" inputMode="numeric" value={stepDays} onChange={(e) => setStepDays(e.target.value)} className={inputClass} />
          </label>
          <label className="text-xs text-slate-500 dark:text-slate-400">
            <span className="mb-1 block">样本内排序</span>
            <select data-testid="wf-sort-by" value={sortBy} onChange={(e) => setSortBy(e.target.value as GridSortBy)} className={inputClass}>
              <option value="in_sample_total_return">IS 总收益</option>
              <option value="in_sample_sharpe">IS 夏普</option>
              <option value="in_sample_calmar">IS 卡玛</option>
            </select>
          </label>
        </div>
        <div className="mt-3 flex flex-wrap items-center gap-3">
          <button type="button" data-testid="wf-submit" onClick={() => void onWalkForward()} disabled={wfBusy} className={primaryButtonClass}>
            {wfBusy ? "检验中…" : "运行 Walk-Forward"}
          </button>
          {wfError && <span data-testid="wf-error" className="text-xs text-red-600 dark:text-red-400">{wfError}</span>}
        </div>
      </SectionCard>

      {wf && (
        <section data-testid="wf-result" className="space-y-4">
          <StatGrid cols={4}>
            <StatCard label="平均 IS 收益" value={pct(wf.avg_is_return_pct)} tone={wf.avg_is_return_pct >= 0 ? "up" : "down"} />
            <StatCard label="平均 OOS 收益" value={pct(wf.avg_oos_return_pct)} tone={wf.avg_oos_return_pct >= 0 ? "up" : "down"} />
            <StatCard label="平均性能衰减" value={pct(wf.avg_degradation_pct)} hint={`相对衰减 ${ratio(wf.avg_degradation_rate_pct)}%`} />
            <StatCard label="OOS 夏普 / IS 夏普" value={`${ratio(wf.avg_oos_sharpe)} / ${ratio(wf.avg_is_sharpe)}`} />
          </StatGrid>
          <SectionCard title={`IS vs OOS 分窗对比（${wf.window_count} 窗）`} subtitle={wf.notice}>
            <WindowComparisonChart windows={wf.windows} />
            <div data-testid="wf-table" className="mt-3 overflow-x-auto rounded-xl border border-slate-200 dark:border-white/10">
              <table className="w-full text-sm tabular-nums">
                <thead className="bg-slate-50 text-left text-[11px] text-slate-500 dark:bg-white/[0.04] dark:text-slate-400">
                  <tr>
                    <th className="px-3 py-2">窗口</th>
                    <th className="px-3 py-2">训练区间</th>
                    <th className="px-3 py-2">测试区间</th>
                    <th className="px-3 py-2">最优参数</th>
                    <th className="px-3 py-2 text-right">IS 收益</th>
                    <th className="px-3 py-2 text-right">OOS 收益</th>
                    <th className="px-3 py-2 text-right">IS 夏普</th>
                    <th className="px-3 py-2 text-right">OOS 夏普</th>
                    <th className="px-3 py-2 text-right">衰减(IS-OOS)</th>
                  </tr>
                </thead>
                <tbody>
                  {wf.windows.map((w) => (
                    <tr key={w.window_index} className="border-t border-slate-100 dark:border-white/[0.06]">
                      <td className="px-3 py-2">W{w.window_index}</td>
                      <td className="px-3 py-2 whitespace-nowrap text-slate-500">{w.train_start} ~ {w.train_end}</td>
                      <td className="px-3 py-2 whitespace-nowrap text-slate-500">{w.test_start} ~ {w.test_end}</td>
                      <td className="px-3 py-2 font-mono text-xs">{Object.entries(w.best_params).map(([k, v]) => `${k}=${v}`).join(", ")}</td>
                      <td className="px-3 py-2 text-right">{pct(w.in_sample_metrics.total_return_pct)}</td>
                      <td className="px-3 py-2 text-right">{pct(w.oos_metrics.total_return_pct)}</td>
                      <td className="px-3 py-2 text-right">{ratio(w.in_sample_metrics.sharpe_ratio)}</td>
                      <td className="px-3 py-2 text-right">{ratio(w.oos_metrics.sharpe_ratio)}</td>
                      <td className="px-3 py-2 text-right">{pct(w.oos_degradation_pct)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="mt-3 flex flex-wrap gap-2 text-xs">
              <Badge tone="info">拼接 OOS 总收益 {pct(wf.oos_metrics.total_return_pct)}</Badge>
              <Badge tone="warn">OOS 最大回撤 {pct(wf.oos_metrics.max_drawdown_pct)}</Badge>
              <Badge>OOS 样本 {wf.oos_metrics.bar_count ?? 0} 日</Badge>
            </div>
          </SectionCard>
        </section>
      )}

      <SectionCard
        title="蒙特卡洛 / Bootstrap 压力测试"
        subtitle="选择已保存回测记录，按其日收益序列有放回重抽样（默认 500 路径、seed=42、只读）。"
      >
        {runs.length === 0 ? (
          <EmptyHint>暂无已保存回测记录，请先在「单标的回测」执行一次回测并生成记录。</EmptyHint>
        ) : (
          <>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-4">
              <label className="text-xs text-slate-500 dark:text-slate-400 sm:col-span-2">
                <span className="mb-1 block">回测记录</span>
                <select data-testid="mc-run-id" value={runId} onChange={(e) => setRunId(e.target.value)} className={inputClass}>
                  {runs.map((r) => (
                    <option key={r.id} value={r.id}>
                      #{r.id} {r.code} {r.name} · {r.strategy_name} · {r.start_date}~{r.end_date}
                    </option>
                  ))}
                </select>
              </label>
              <label className="text-xs text-slate-500 dark:text-slate-400">
                <span className="mb-1 block">路径数</span>
                <input data-testid="mc-paths" inputMode="numeric" value={paths} onChange={(e) => setPaths(e.target.value)} className={inputClass} />
              </label>
              <label className="text-xs text-slate-500 dark:text-slate-400">
                <span className="mb-1 block">随机种子</span>
                <input data-testid="mc-seed" inputMode="numeric" value={seed} onChange={(e) => setSeed(e.target.value)} className={inputClass} />
              </label>
            </div>
            <div className="mt-3 flex flex-wrap items-center gap-3">
              <button type="button" data-testid="mc-submit" onClick={() => void onMonteCarlo()} disabled={mcBusy} className={primaryButtonClass}>
                {mcBusy ? "模拟中…" : "运行蒙特卡洛"}
              </button>
              {mcError && <span data-testid="mc-error" className="text-xs text-red-600 dark:text-red-400">{mcError}</span>}
            </div>
          </>
        )}
      </SectionCard>
      {mc && (
        <section data-testid="mc-result" className="space-y-4">
          <StatGrid cols={4}>
            <StatCard label="95% 极端最大回撤" value={pct(-Math.abs(mc.extreme_max_drawdown_pct))} tone="down" />
            <StatCard label="尾部生存概率" value={`${(mc.tail_survival_probability * 100).toFixed(2)}%`} />
            <StatCard label="终值中位数" value={mc.terminal_percentiles.p50?.toFixed(2) ?? "--"} hint={`初始 ${mc.initial_equity.toFixed(0)}`} />
            <StatCard label="终值 5% / 95%" value={`${mc.terminal_percentiles.p5?.toFixed(2) ?? "--"} / ${mc.terminal_percentiles.p95?.toFixed(2) ?? "--"}`} />
          </StatGrid>
          <SectionCard
            title={`蒙特卡洛分位路径（${mc.n_paths} 路径 · seed=${mc.seed} · ${mc.horizon} 步）`}
            subtitle={mc.notice}
          >
            <FanChart points={mc.fan_curve} initialEquity={mc.initial_equity} terminal={mc.terminal_percentiles} />
          </SectionCard>
        </section>
      )}

    </div>
  );
}
