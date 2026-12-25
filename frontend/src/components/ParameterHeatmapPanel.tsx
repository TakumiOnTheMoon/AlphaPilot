"use client";

import { useMemo, useState } from "react";
import ParameterHeatmap from "@/components/ParameterHeatmap";
import {
  ApiError,
  exportHeatmapCsv,
  runParamHeatmap,
  type BacktestStrategy,
  type HeatmapMetric,
  type ParamHeatmapResponse,
  type SecuritySummary,
} from "@/lib/api";

function errText(err: unknown): string {
  return err instanceof ApiError ? `${err.code}: ${err.message}` : "unknown error";
}

export function parseNumberList(raw: string): number[] {
  return raw
    .split(",")
    .map((part) => part.trim())
    .filter(Boolean)
    .map(Number)
    .filter((n) => Number.isFinite(n));
}

/** Phase U Stage 4: two-parameter grid form + native SVG parameter heatmap. */
export default function ParameterHeatmapPanel({ securities }: { securities: SecuritySummary[] }) {
  const initialSecurity = useMemo(
    () =>
      String(
        (securities.find((s) => s.security_type === "stock") ?? securities[0])?.security_id ?? "",
      ),
    [securities],
  );
  const [securityId, setSecurityId] = useState(initialSecurity);
  const [strategy, setStrategy] = useState<BacktestStrategy>("MA_CROSS");
  const [xParam, setXParam] = useState("fast_window");
  const [yParam, setYParam] = useState("slow_window");
  const [xValues, setXValues] = useState("3,5,8");
  const [yValues, setYValues] = useState("10,20,30");
  const [metric, setMetric] = useState<HeatmapMetric>("sharpe");
  const [data, setData] = useState<ParamHeatmapResponse | null>(null);
  const [busy, setBusy] = useState(false);
  const [exportBusy, setExportBusy] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  function changeStrategy(next: BacktestStrategy) {
    setStrategy(next);
    setData(null);
    setError(null);
    if (next === "MA_CROSS") {
      setXParam("fast_window");
      setYParam("slow_window");
      setXValues("3,5,8");
      setYValues("10,20,30");
    } else if (next === "MOMENTUM") {
      setXParam("lookback_window");
      setYParam("threshold_pct");
      setXValues("5,10,15");
      setYValues("1,2,3");
    } else if (next === "bollinger_reversion") {
      setXParam("window");
      setYParam("num_std");
      setXValues("10,20,30");
      setYValues("1.5,2,2.5");
    } else if (next === "turtle_breakout") {
      setXParam("entry_window");
      setYParam("exit_window");
      setXValues("10,20,30");
      setYValues("5,10,15");
    } else {
      setXParam("rsi_window");
      setYParam("oversold");
      setXValues("6,14,21");
      setYValues("20,30,40");
    }
  }

  async function onRun() {
    setError(null);
    const xs = parseNumberList(xValues);
    const ys = parseNumberList(yValues);
    if (!securityId) {
      setError("请选择标的");
      return;
    }
    if (xs.length < 2 || xs.length > 6 || ys.length < 2 || ys.length > 6) {
      setError("两个参数维度各需 2~6 个候选值（逗号分隔）");
      return;
    }
    setBusy(true);
    try {
      setData(
        await runParamHeatmap({
          security_id: Number(securityId),
          strategy,
          x_param: xParam,
          x_values: xs,
          y_param: yParam,
          y_values: ys,
          metric,
        }),
      );
    } catch (err) {
      setError(errText(err));
    } finally {
      setBusy(false);
    }
  }

  async function onExport() {
    const xs = parseNumberList(xValues);
    const ys = parseNumberList(yValues);
    if (!securityId || xs.length < 2 || xs.length > 6 || ys.length < 2 || ys.length > 6) {
      setError("请有效生成热力图后再导出 CSV");
      return;
    }
    setExportBusy(true);
    setError(null);
    try {
      await exportHeatmapCsv({
        security_id: Number(securityId),
        strategy,
        x_param: xParam,
        x_values: xs,
        y_param: yParam,
        y_values: ys,
        metric,
      });
      setNotice("网格 CSV 已导出（UTF-8 BOM + 公式注入防护）。");
    } catch (err) {
      setError(errText(err));
    } finally {
      setExportBusy(false);
    }
  }

  const inputClass =
    "w-full rounded border border-slate-300 px-2 py-1.5 dark:border-white/10 dark:bg-white/[0.04]";

  return (
    <section data-testid="param-heatmap-panel" className="mb-6 rounded-xl border border-slate-200 p-4 dark:border-white/10">
      <h2 className="mb-1 text-lg font-medium">双参数敏感性热力图（稳定参数高原 vs 孤立尖峰）</h2>
      <p className="mb-3 text-xs text-slate-500">
        对白名单策略两个参数维度逐格确定性回测（每轴 2~6，最多 6×6=36 格）；切换指标查看夏普 / 年化 / 最大回撤。仅历史模拟，不构成投资建议。
      </p>
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-3 lg:grid-cols-6">
        <label className="text-xs">
          <span className="mb-1 block text-slate-500">标的</span>
          <select data-testid="heatmap-security" value={securityId} onChange={(e) => setSecurityId(e.target.value)} className={inputClass}>
            <option value="">选择标的…</option>
            {securities.map((s) => (
              <option key={s.security_id} value={s.security_id}>{s.code} {s.name}</option>
            ))}
          </select>
        </label>
        <label className="text-xs">
          <span className="mb-1 block text-slate-500">策略</span>
          <select data-testid="heatmap-strategy" value={strategy} onChange={(e) => changeStrategy(e.target.value as BacktestStrategy)} className={inputClass}>
            <option value="MA_CROSS">MA_CROSS · 双均线交叉</option>
            <option value="MOMENTUM">MOMENTUM · N 日动量突破</option>
            <option value="bollinger_reversion">bollinger_reversion · 布林带均值回归</option>
            <option value="turtle_breakout">turtle_breakout · 海龟通道突破</option>
            <option value="rsi_reversion">rsi_reversion · RSI 超买超卖</option>
          </select>
        </label>
        <label className="text-xs">
          <span className="mb-1 block text-slate-500">X 参数名</span>
          <input data-testid="heatmap-x-param" value={xParam} onChange={(e) => setXParam(e.target.value)} className={`${inputClass} font-mono`} />
        </label>
        <label className="text-xs">
          <span className="mb-1 block text-slate-500">X 候选值（逗号分隔）</span>
          <input data-testid="heatmap-x-values" value={xValues} onChange={(e) => setXValues(e.target.value)} className={`${inputClass} tabular-nums`} />
        </label>
        <label className="text-xs">
          <span className="mb-1 block text-slate-500">Y 参数名</span>
          <input data-testid="heatmap-y-param" value={yParam} onChange={(e) => setYParam(e.target.value)} className={`${inputClass} font-mono`} />
        </label>
        <label className="text-xs">
          <span className="mb-1 block text-slate-500">Y 候选值（逗号分隔）</span>
          <input data-testid="heatmap-y-values" value={yValues} onChange={(e) => setYValues(e.target.value)} className={`${inputClass} tabular-nums`} />
        </label>
      </div>
      <div className="mt-3 flex flex-wrap items-center gap-2">
        <select
          data-testid="heatmap-initial-metric"
          value={metric}
          onChange={(e) => setMetric(e.target.value as HeatmapMetric)}
          className="rounded border border-slate-300 px-2 py-1.5 text-xs dark:border-white/10 dark:bg-white/[0.04]"
        >
          <option value="sharpe">默认指标：夏普</option>
          <option value="annualized">默认指标：年化</option>
          <option value="max_drawdown">默认指标：最大回撤</option>
        </select>
        <button
          type="button"
          data-testid="param-heatmap-run"
          onClick={() => void onRun()}
          disabled={busy}
          className="rounded bg-slate-900 px-3 py-1.5 text-sm text-white disabled:opacity-40 dark:bg-slate-100 dark:text-slate-900"
        >
          {busy ? "计算中…" : "生成热力图"}
        </button>
        <button
          type="button"
          data-testid="heatmap-export-csv"
          aria-label="导出网格 CSV"
          onClick={() => void onExport()}
          disabled={exportBusy}
          className="rounded border border-slate-300 px-3 py-1.5 text-sm hover:bg-slate-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500 disabled:opacity-40 dark:border-white/10 dark:hover:bg-white/[0.06]"
        >
          {exportBusy ? "导出中…" : "导出网格 CSV"}
        </button>
        {notice && (
          <span data-testid="heatmap-notice" className="text-xs text-emerald-600 dark:text-emerald-400">
            {notice}
          </span>
        )}
        {error && (
          <span data-testid="param-heatmap-error" className="text-xs text-red-600 dark:text-red-400">
            {error}
          </span>
        )}
      </div>
      {data && <ParameterHeatmap data={data} />}
    </section>
  );
}

