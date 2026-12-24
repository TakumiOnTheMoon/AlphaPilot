"use client";

import { useEffect, useMemo, useState } from "react";
import CorrelationMatrixChart from "@/components/CorrelationMatrixChart";
import { EquityCurveChart } from "@/components/EquityCurveChart";
import {
  ApiError,
  combineBacktestRuns,
  type BacktestRun,
  type PortfolioCombineResponse,
} from "@/lib/api";
import { formatMoney } from "@/lib/format";

function errText(err: unknown): string {
  return err instanceof ApiError ? `${err.code}: ${err.message}` : "unknown error";
}

function fmtPct(value: number | null | undefined, signed = false): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "--";
  const prefix = signed && value > 0 ? "+" : "";
  return `${prefix}${value.toFixed(2)}%`;
}

function fmtRatio(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "--";
  return value.toFixed(2);
}

/** Phase U Stage 4: weighted combination of 2~5 saved runs with live auto-refresh. */
export default function StrategyCombinePanel({ runs }: { runs: BacktestRun[] }) {
  const [selectedIds, setSelectedIds] = useState<number[]>(() =>
    runs.slice(0, 2).map((r) => r.id),
  );
  const [weights, setWeights] = useState<Record<number, number>>(() =>
    Object.fromEntries(runs.map((r) => [r.id, 50])),
  );
  const [result, setResult] = useState<PortfolioCombineResponse | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [reloadNonce, setReloadNonce] = useState(0);

  const selectedRuns = useMemo(
    () => runs.filter((r) => selectedIds.includes(r.id)),
    [runs, selectedIds],
  );
  const weightSum = selectedRuns.reduce((sum, r) => sum + (weights[r.id] ?? 0), 0);

  function toggleRun(id: number, checked: boolean) {
    setNotice(null);
    setSelectedIds((prev) => {
      if (checked) {
        if (prev.includes(id)) return prev;
        if (prev.length >= 5) {
          setNotice("组合合成最多选择 5 条回测记录");
          return prev;
        }
        return [...prev, id];
      }
      return prev.filter((v) => v !== id);
    });
  }

  function setWeight(id: number, value: number) {
    setNotice(null);
    setWeights((prev) => ({ ...prev, [id]: Number.isFinite(value) ? value : 1 }));
  }

  useEffect(() => {
    if (selectedRuns.length < 2) {
      setResult(null);
      setError(null);
      setBusy(false);
      return;
    }
    let cancelled = false;
    setBusy(true);
    setError(null);
    const timer = window.setTimeout(() => {
      combineBacktestRuns(
        selectedRuns.map((r) => ({
          run_id: r.id,
          weight: Math.max(1, weights[r.id] ?? 50),
        })),
      )
        .then((res) => {
          if (!cancelled) setResult(res);
        })
        .catch((err) => {
          if (!cancelled) {
            setError(errText(err));
            setResult(null);
          }
        })
        .finally(() => {
          if (!cancelled) setBusy(false);
        });
    }, 180);
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [selectedRuns, weights, reloadNonce]);

  const symbols = useMemo(
    () =>
      (result?.components ?? []).map((c) => ({
        security_id: c.run_id,
        code: c.code,
        name: c.name,
      })),
    [result],
  );

  return (
    <section
      data-testid="combine-panel"
      className="mb-6 rounded-xl border border-slate-200 p-4 dark:border-white/10"
    >
      <div className="mb-1 flex flex-wrap items-center gap-2">
        <h2 className="text-lg font-medium">组合策略合成（2~5 条已保存回测）</h2>
        <button
          type="button"
          data-testid="combine-refresh"
          onClick={() => setReloadNonce((n) => n + 1)}
          disabled={busy || selectedRuns.length < 2}
          className="ml-auto rounded border border-slate-300 px-3 py-1 text-xs hover:bg-slate-100 disabled:opacity-40 dark:border-white/10 dark:hover:bg-white/[0.06]"
        >
          {busy ? "合成中…" : "重新合成"}
        </button>
      </div>
      <p className="mb-3 text-xs text-slate-500">
        勾选 2~5 条回测记录并设置权重（后端自动归一化至 100%）；共同交易日对齐、各子策略净值归一化后合成，180ms 自动重算。仅历史模拟，不构成投资建议。
      </p>
      {runs.length < 2 && (
        <p data-testid="combine-need-runs" className="text-xs text-amber-600 dark:text-amber-400">
          至少需要 2 条已保存回测记录。
        </p>
      )}
      <div className="mb-3 grid grid-cols-1 gap-2 md:grid-cols-2">
        {runs.map((run) => {
          const checked = selectedIds.includes(run.id);
          const weight = weights[run.id] ?? 50;
          const normalized = checked && weightSum > 0 ? (weight / weightSum) * 100 : null;
          return (
            <div
              key={run.id}
              data-testid={`combine-run-${run.id}`}
              className={`rounded-lg border p-2 text-xs ${
                checked
                  ? "border-blue-300 bg-blue-50/50 dark:border-blue-500/40 dark:bg-blue-500/10"
                  : "border-slate-200 dark:border-white/10"
              }`}
            >
              <label className="flex items-center gap-2">
                <input
                  type="checkbox"
                  data-testid={`combine-check-${run.id}`}
                  checked={checked}
                  onChange={(e) => toggleRun(run.id, e.target.checked)}
                />
                <span className="truncate font-medium">
                  #{run.id} {run.code} {run.name} · {run.strategy_name}
                </span>
                <span className="ml-auto shrink-0 text-slate-500 tabular-nums">
                  {run.start_date} ~ {run.end_date}
                </span>
              </label>
              {checked && (
                <div className="mt-2 flex flex-wrap items-center gap-2">
                  <input
                    type="range"
                    min={1}
                    max={100}
                    step={1}
                    data-testid={`combine-weight-slider-${run.id}`}
                    value={weight}
                    onChange={(e) => setWeight(run.id, Number(e.target.value))}
                    className="w-32"
                  />
                  <input
                    type="number"
                    min={1}
                    max={100}
                    data-testid={`combine-weight-${run.id}`}
                    value={weight}
                    onChange={(e) => setWeight(run.id, Number(e.target.value))}
                    className="w-20 rounded border border-slate-300 px-2 py-1 tabular-nums dark:border-white/10 dark:bg-white/[0.04]"
                  />
                  <span className="text-slate-500 tabular-nums">
                    归一化 {normalized === null ? "--" : `${normalized.toFixed(1)}%`}
                  </span>
                </div>
              )}
            </div>
          );
        })}
      </div>
      {notice && (
        <p data-testid="combine-notice" className="mb-2 text-xs text-amber-600 dark:text-amber-400">
          {notice}
        </p>
      )}
      {error && (
        <p data-testid="combine-error" className="mb-2 text-xs text-red-600 dark:text-red-400">
          {error}
        </p>
      )}
      {selectedRuns.length < 2 && runs.length >= 2 && (
        <p data-testid="combine-hint" className="mb-2 text-xs text-slate-500">
          请至少勾选 2 条回测记录以合成组合。
        </p>
      )}


      {busy && !result && (
        <p data-testid="combine-loading" className="text-xs text-slate-500">
          正在合成组合…
        </p>
      )}
      {result && (
        <div data-testid="combine-result">
          <div className="mb-3 grid grid-cols-2 gap-2 sm:grid-cols-4 lg:grid-cols-8">
            <Kpi label="总收益" value={fmtPct(result.metrics.total_return_pct, true)} testId="combine-total-return" />
            <Kpi label="年化收益" value={fmtPct(result.metrics.annualized_return_pct, true)} testId="combine-annualized" />
            <Kpi label="夏普比率" value={fmtRatio(result.metrics.sharpe_ratio)} testId="combine-sharpe" />
            <Kpi label="卡玛比率" value={fmtRatio(result.metrics.calmar_ratio)} testId="combine-calmar" />
            <Kpi label="最大回撤" value={fmtPct(result.metrics.max_drawdown_pct)} testId="combine-max-dd" />
            <Kpi label="年化波动率" value={fmtPct(result.metrics.annualized_volatility_pct)} testId="combine-volatility" />
            <Kpi label="共同交易日" value={String(result.metrics.bar_count)} testId="combine-bars" />
            <Kpi label="期末净值" value={formatMoney(result.metrics.final_equity)} testId="combine-final-equity" />
          </div>
          <div
            data-testid="combine-equity-chart"
            className="mb-4 rounded-xl border border-slate-200 p-2 dark:border-white/10"
          >
            <EquityCurveChart points={result.equity_curve} />
          </div>
          <div className="mb-4 overflow-x-auto rounded-xl border border-slate-200 dark:border-white/10">
            <table className="w-full text-xs tabular-nums">
              <thead className="bg-slate-50 text-left text-slate-500 dark:bg-white/[0.04]">
                <tr>
                  <th className="px-3 py-2">子策略</th>
                  <th className="px-3 py-2 text-right">归一化权重</th>
                  <th className="px-3 py-2 text-right">区间收益</th>
                  <th className="px-3 py-2 text-right">年化</th>
                  <th className="px-3 py-2 text-right">波动率</th>
                </tr>
              </thead>
              <tbody>
                {result.components.map((c) => (
                  <tr
                    key={c.run_id}
                    data-testid={`combine-component-${c.run_id}`}
                    className="border-t border-slate-100 dark:border-white/[0.06]"
                  >
                    <td className="px-3 py-2">
                      #{c.run_id} {c.code} {c.name} · {c.strategy_name}
                    </td>
                    <td className="px-3 py-2 text-right">{c.weight_pct.toFixed(2)}%</td>
                    <td className="px-3 py-2 text-right">{fmtPct(c.normalized_total_return_pct, true)}</td>
                    <td className="px-3 py-2 text-right">
                      {fmtPct(c.normalized_annualized_return_pct, true)}
                    </td>
                    <td className="px-3 py-2 text-right">{fmtPct(c.annualized_volatility_pct)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div
            data-testid="combine-correlation"
            className="rounded-xl border border-slate-200 p-3 dark:border-white/10"
          >
            <div className="mb-1 text-xs font-medium">
              子策略日收益相关系数矩阵（样本 {result.correlation.sample_size} 日）
            </div>
            <CorrelationMatrixChart
              symbols={symbols}
              matrix={result.correlation.matrix}
            />
          </div>
          <p className="mt-2 text-[11px] text-slate-500">
            {result.date_range.start} ~ {result.date_range.end} · {result.notice}
          </p>
        </div>
      )}
    </section>
  );
}

function Kpi({ label, value, testId }: { label: string; value: string; testId: string }) {
  return (
    <div className="rounded-lg border border-slate-200 p-2 dark:border-white/10">
      <div className="text-[11px] text-slate-500">{label}</div>
      <div data-testid={testId} className="mt-0.5 font-semibold tabular-nums">
        {value}
      </div>
    </div>
  );
}

