"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import RegimeRibbonCard from "@/components/RegimeRibbonCard";
import BacktestBookmarks, { type BacktestBookmark } from "@/components/BacktestBookmarks";
import BacktestComparePanel from "@/components/BacktestComparePanel";
import { DataSourceBanner } from "@/components/DataSourceBanner";
import { EquityCurveChart } from "@/components/EquityCurveChart";
import { GridHeatmap } from "@/components/GridHeatmap";
import PortfolioBacktestPanel from "@/components/PortfolioBacktestPanel";
import ParameterHeatmapPanel from "@/components/ParameterHeatmapPanel";
import RobustnessPanel from "@/components/RobustnessPanel";
import StrategyCombinePanel from "@/components/StrategyCombinePanel";
import StrategyComparePanel from "@/components/StrategyComparePanel";
import StrategyBlendPanel from "@/components/StrategyBlendPanel";
import StrategyMixPanel from "@/components/StrategyMixPanel";
import ReturnDistributionChart from "@/components/ReturnDistributionChart";
import TopDrawdownsTable from "@/components/TopDrawdownsTable";
import LiquidStepper from "@/components/LiquidStepper";
import { EmptyState, ErrorState } from "@/components/StateViews";
import {
  ApiError,
  createBacktestRun,
  createStrategyPreset,
  deleteStrategyPreset,
  exportBacktestCsv,
  exportBacktestReportMd,
  exportExecutionFillsCsv,
  fetchBacktestComparison,
  fetchBacktestRuns,
  fetchBacktestStrategies,
  fetchDataHealth,
  fetchSecurities,
  fetchStrategyPresets,
  runBacktestGridSearch,
  type BacktestCompareResponse,
  type BacktestRun,
  type BacktestStrategy,
  type GridSearchResponse,
  type SecuritySummary,
  type StrategyDefinition,
  type StrategyPreset,
} from "@/lib/api";
import { formatDateTime, formatMoney } from "@/lib/format";
import {
  buildBacktestPayload,
  buildGridSearchPayload,
  buildStrategyParams,
  formatMetricPct,
  initialBacktestForm,
  initialBacktestGridForm,
  validateBacktestForm,
  validateBacktestGridForm,
  type BacktestFormErrors,
  type BacktestFormValues,
  type BacktestGridErrors,
  type BacktestGridFormValues,
} from "@/lib/backtest-form";

type LoadState = "loading" | "ok" | "error";

function errText(err: unknown): string {
  return err instanceof ApiError ? `${err.code}: ${err.message}` : "unknown error";
}

export default function BacktestPage() {
  const [state, setState] = useState<LoadState>("loading");
  const [tab, setTab] = useState<
    "single" | "portfolio" | "robustness" | "combine" | "heatmap" | "compare" | "mix" | "blend"
  >("single");
  const [error, setError] = useState<string | null>(null);
  const [strategies, setStrategies] = useState<StrategyDefinition[]>([]);
  const [securities, setSecurities] = useState<SecuritySummary[]>([]);
  const [runs, setRuns] = useState<BacktestRun[]>([]);
  const [current, setCurrent] = useState<BacktestRun | null>(null);
  const [mode, setMode] = useState("mock");
  const [form, setForm] = useState<BacktestFormValues>(() => initialBacktestForm());
  const [errors, setErrors] = useState<BacktestFormErrors>({});
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [gridForm, setGridForm] = useState<BacktestGridFormValues>(() => initialBacktestGridForm());
  const [gridErrors, setGridErrors] = useState<BacktestGridErrors>({});
  const [gridResult, setGridResult] = useState<GridSearchResponse | null>(null);
  const [gridBusy, setGridBusy] = useState(false);
  const [gridNotice, setGridNotice] = useState<string | null>(null);
  // Phase P: saved presets + URL prefill (screener -> backtest).
  const [presets, setPresets] = useState<StrategyPreset[]>([]);
  const [presetId, setPresetId] = useState("");
  const [presetName, setPresetName] = useState("");
  const [presetNotice, setPresetNotice] = useState<string | null>(null);
  const [presetBusy, setPresetBusy] = useState(false);
  const [initialSymbols, setInitialSymbols] = useState<number[]>([]);
  // Phase P: structured research-note draft built from the backtest result.
  const [noteDraft, setNoteDraft] = useState<string | null>(null);
  const [noteCopied, setNoteCopied] = useState(false);
  // Phase S: multi-select saved runs (2~4) for side-by-side comparison.
  const [compareIds, setCompareIds] = useState<number[]>([]);
  const [compareBusy, setCompareBusy] = useState(false);
  const [compareError, setCompareError] = useState<string | null>(null);
  const [compareResult, setCompareResult] = useState<BacktestCompareResponse | null>(null);

  function toggleCompare(id: number) {
    setCompareError(null);
    setCompareIds((prev) => {
      if (prev.includes(id)) return prev.filter((v) => v !== id);
      if (prev.length >= 4) return prev;
      return [...prev, id];
    });
  }

  async function onCompareRuns() {
    if (compareIds.length < 2 || compareIds.length > 4) {
      setCompareError("请选择 2~4 条回测记录进行对比");
      return;
    }
    setCompareBusy(true);
    setCompareError(null);
    try {
      setCompareResult(await fetchBacktestComparison(compareIds));
    } catch (err) {
      setCompareError(errText(err));
    } finally {
      setCompareBusy(false);
    }
  }

  const load = useCallback(async () => {
    setState("loading");
    setError(null);
    try {
      const [strats, secs, history, health] = await Promise.all([
        fetchBacktestStrategies(),
        fetchSecurities({ limit: 200 }),
        fetchBacktestRuns({ limit: 20 }),
        fetchDataHealth().catch(() => null),
      ]);
      setStrategies(strats);
      setSecurities(secs.items);
      setRuns(history);
      setMode(health?.active_provider_mode ?? "mock");
      setForm((prev) => ({ ...prev, security_id: prev.security_id || (secs.items[0] ? String(secs.items[0].security_id) : "") }));
      setPresets(
        await fetchStrategyPresets()
          .then((list) => (Array.isArray(list) ? list : []))
          .catch(() => [] as StrategyPreset[]),
      );
      setState("ok");
    } catch (err) {
      setError(errText(err));
      setState("error");
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  // Phase P: prefill from the screener links (`?mode=portfolio&symbols=1,2` or `?symbol=3`).
  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const modeParam = params.get("mode");
    if (modeParam === "portfolio") setTab("portfolio");
    if (modeParam === "robustness") setTab("robustness");
    if (modeParam === "combine") setTab("combine");
    if (modeParam === "heatmap") setTab("heatmap");
    const symbolsParam = params.get("symbols");
    if (symbolsParam) {
      const ids = symbolsParam
        .split(",")
        .map((s) => Number(s.trim()))
        .filter((n) => Number.isInteger(n) && n > 0)
        .slice(0, 10);
      if (ids.length > 0) setInitialSymbols(ids);
    }
    const symbolParam = params.get("symbol");
    if (symbolParam && /^\d+$/.test(symbolParam)) {
      setTab("single");
      setForm((prev) => ({ ...prev, security_id: symbolParam }));
    }
    // F06: deep-link from latest signal capsules (`?symbol=1&strategy=MA_CROSS`).
    const strategyParam = params.get("strategy");
    const strategyWhitelist: BacktestStrategy[] = [
      "MA_CROSS",
      "MOMENTUM",
      "bollinger_reversion",
      "turtle_breakout",
      "rsi_reversion",
    ];
    if (strategyParam && strategyWhitelist.includes(strategyParam as BacktestStrategy)) {
      setForm((prev) => ({ ...prev, strategy: strategyParam as BacktestStrategy }));
    }
  }, []);

  function currentPresetPayload(): {
    mode: "single" | "portfolio";
    strategy_type: BacktestStrategy;
    params_json: Record<string, number>;
    symbols_json: number[];
  } {
    const params: Record<string, number> = buildStrategyParams(form);
    return {
      mode: tab === "portfolio" ? "portfolio" : "single",
      strategy_type: form.strategy,
      params_json: params,
      symbols_json:
        tab === "portfolio"
          ? initialSymbols
          : form.security_id
            ? [Number(form.security_id)]
            : [],
    };
  }

  async function onSavePreset() {
    const payload = currentPresetPayload();
    if (!presetName.trim()) {
      setPresetNotice("请填写预设名称");
      return;
    }
    if (payload.mode === "portfolio" && (payload.symbols_json.length < 2 || payload.symbols_json.length > 10)) {
      setPresetNotice("组合预设需要先在筛选中勾选 2~10 只标的（通过「一键带入多标的组合回测」进入）");
      return;
    }
    setPresetBusy(true);
    setPresetNotice(null);
    try {
      const created = await createStrategyPreset({ name: presetName.trim(), ...payload });
      setPresetName("");
      setPresetNotice(`预设已保存：#${created.id} ${created.name}`);
      setPresets(await fetchStrategyPresets());
    } catch (err) {
      setPresetNotice(errText(err));
    } finally {
      setPresetBusy(false);
    }
  }

  function onLoadPreset() {
    const preset = presets.find((p) => String(p.id) === presetId);
    if (!preset) {
      setPresetNotice("请选择预设");
      return;
    }
    setPresetNotice(null);
    setTab(preset.mode === "portfolio" ? "portfolio" : "single");
    setForm((prev) => ({
      ...prev,
      strategy: preset.strategy_type,
      fast_window: preset.params_json.fast_window !== undefined ? String(preset.params_json.fast_window) : prev.fast_window,
      slow_window: preset.params_json.slow_window !== undefined ? String(preset.params_json.slow_window) : prev.slow_window,
      lookback_window:
        preset.params_json.lookback_window !== undefined
          ? String(preset.params_json.lookback_window)
          : prev.lookback_window,
      threshold_pct:
        preset.params_json.threshold_pct !== undefined
          ? String(preset.params_json.threshold_pct)
          : prev.threshold_pct,
      bollinger_window:
        preset.params_json.window !== undefined
          ? String(preset.params_json.window)
          : prev.bollinger_window,
      num_std:
        preset.params_json.num_std !== undefined
          ? String(preset.params_json.num_std)
          : prev.num_std,
      entry_window:
        preset.params_json.entry_window !== undefined
          ? String(preset.params_json.entry_window)
          : prev.entry_window,
      exit_window:
        preset.params_json.exit_window !== undefined
          ? String(preset.params_json.exit_window)
          : prev.exit_window,
      rsi_window:
        preset.params_json.rsi_window !== undefined
          ? String(preset.params_json.rsi_window)
          : prev.rsi_window,
      oversold:
        preset.params_json.oversold !== undefined
          ? String(preset.params_json.oversold)
          : prev.oversold,
      overbought:
        preset.params_json.overbought !== undefined
          ? String(preset.params_json.overbought)
          : prev.overbought,
      security_id:
        preset.mode === "single" && preset.symbols_json.length > 0
          ? String(preset.symbols_json[0])
          : prev.security_id,
    }));
    if (preset.mode === "portfolio" && preset.symbols_json.length > 0) {
      setInitialSymbols(preset.symbols_json);
    }
    setPresetNotice(`已加载预设：${preset.name}（可调整参数后重新执行）`);
  }

  async function onDeletePreset() {
    if (!presetId) {
      setPresetNotice("请选择要删除的预设");
      return;
    }
    setPresetBusy(true);
    setPresetNotice(null);
    try {
      await deleteStrategyPreset(Number(presetId));
      setPresetId("");
      setPresets(await fetchStrategyPresets());
      setPresetNotice("预设已删除");
    } catch (err) {
      setPresetNotice(errText(err));
    } finally {
      setPresetBusy(false);
    }
  }

  // Phase P: turn the current backtest result into a structured research-note draft
  // (title, strategy/params, key metrics) that the user can copy into their notes.
  function onBuildNoteDraft() {
    if (!current) return;
    const m = current.metrics;
    const metricsLines = [
      `- 总收益率: ${formatMetricPct(m.total_return_pct)}`,
      `- 年化收益率: ${formatMetricPct(m.annualized_return_pct)}`,
      `- 最大回撤: ${formatMetricPct(-Math.abs(m.max_drawdown_pct))}`,
      `- 夏普比率: ${formatRatio(m.sharpe_ratio)}`,
      `- 卡玛比率: ${formatRatio(m.calmar_ratio)}`,
      `- 胜率: ${formatMetricPct(m.win_rate_pct)}`,
      `- 交易次数: ${m.trade_count}`,
    ];
    const lines = [
      `# 回测笔记 · ${current.strategy_name} · ${current.code} ${current.name}`,
      "",
      `- 回测 ID: #${current.id}`,
      `- 区间: ${current.start_date} ~ ${current.end_date}`,
      `- 参数: ${JSON.stringify(current.params)}`,
      `- 初始资金: ${formatMoney(current.initial_cash)} · 费率 ${current.fee_rate} · 滑点 ${current.slippage_bps}bps`,
      "",
      "## 核心指标",
      ...metricsLines,
      "",
      "> 仅为历史模拟结果，不构成投资建议；如需完整证据链请在个股详情生成 AI 证据简报。",
    ];
    setNoteDraft(lines.join("\n"));
    setNoteCopied(false);
  }

  async function onCopyNoteDraft() {
    if (!noteDraft) return;
    try {
      if (typeof navigator !== "undefined" && navigator.clipboard) {
        await navigator.clipboard.writeText(noteDraft);
      }
      setNoteCopied(true);
    } catch {
      setNoteCopied(false);
    }
  }

  function setField<K extends keyof BacktestFormValues>(key: K, value: BacktestFormValues[K]) {
    setForm((prev) => ({ ...prev, [key]: value }));
    setErrors((prev) => ({ ...prev, [key]: undefined }));
  }

  function onApplyBookmark(bm: BacktestBookmark) {
    const p = bm.params;
    setTab("single");
    setForm((prev) => ({
      ...prev,
      strategy: bm.strategy,
      execution_model: bm.execution_model,
      fast_window: p.fast_window !== undefined ? String(p.fast_window) : prev.fast_window,
      slow_window: p.slow_window !== undefined ? String(p.slow_window) : prev.slow_window,
      lookback_window: p.lookback_window !== undefined ? String(p.lookback_window) : prev.lookback_window,
      threshold_pct: p.threshold_pct !== undefined ? String(p.threshold_pct) : prev.threshold_pct,
      bollinger_window: p.window !== undefined ? String(p.window) : prev.bollinger_window,
      num_std: p.num_std !== undefined ? String(p.num_std) : prev.num_std,
      entry_window: p.entry_window !== undefined ? String(p.entry_window) : prev.entry_window,
      exit_window: p.exit_window !== undefined ? String(p.exit_window) : prev.exit_window,
      rsi_window: p.rsi_window !== undefined ? String(p.rsi_window) : prev.rsi_window,
      oversold: p.oversold !== undefined ? String(p.oversold) : prev.oversold,
      overbought: p.overbought !== undefined ? String(p.overbought) : prev.overbought,
    }));
    setNotice(`已回填书签「${bm.name}」。`);
  }

  async function onSubmit() {
    const validation = validateBacktestForm(form);
    if (Object.keys(validation).length > 0) {
      setErrors(validation);
      setNotice(null);
      return;
    }
    setBusy(true);
    setErrors({});
    setNotice(null);
    try {
      const created = await createBacktestRun(buildBacktestPayload(form));
      setCurrent(created);
      await load();
      setNotice("回测完成（历史模拟，不构成投资建议）。");
    } catch (err) {
      setNotice(errText(err));
    } finally {
      setBusy(false);
    }
  }


  async function onRunGrid() {
    const validation = validateBacktestGridForm(gridForm, form.strategy, form.split_date);
    if (Object.keys(validation).length > 0) {
      setGridErrors(validation);
      setGridNotice(null);
      return;
    }
    setGridBusy(true);
    setGridErrors({});
    setGridNotice(null);
    try {
      const res = await runBacktestGridSearch(buildGridSearchPayload(gridForm, form));
      setGridResult(res);
      setGridNotice(
        `共评估 ${res.evaluated} 组（总 ${res.total_combinations}，非法过滤 ${res.skipped_invalid}）；` +
          `按 ${res.sort_by} 排序（严禁按 OOS 选参）。`,
      );
    } catch (err) {
      setGridNotice(errText(err));
    } finally {
      setGridBusy(false);
    }
  }

  function setGridField<K extends keyof BacktestGridFormValues>(
    key: K,
    value: BacktestGridFormValues[K],
  ) {
    setGridForm((prev) => ({ ...prev, [key]: value }));
    setGridErrors((prev) => ({ ...prev, [key]: undefined }));
  }

  function onBackfill(row: GridSearchResponse["rows"][number]) {
    setForm((prev) => {
      const next = { ...prev };
      const p = row.params;
      if (prev.strategy === "MA_CROSS") {
        next.fast_window = String(p.fast_window ?? prev.fast_window);
        next.slow_window = String(p.slow_window ?? prev.slow_window);
      } else if (prev.strategy === "MOMENTUM") {
        next.lookback_window = String(p.lookback_window ?? prev.lookback_window);
        next.threshold_pct = String(p.threshold_pct ?? prev.threshold_pct);
      } else if (prev.strategy === "bollinger_reversion") {
        next.bollinger_window = String(p.window ?? prev.bollinger_window);
        next.num_std = String(p.num_std ?? prev.num_std);
      } else if (prev.strategy === "turtle_breakout") {
        next.entry_window = String(p.entry_window ?? prev.entry_window);
        next.exit_window = String(p.exit_window ?? prev.exit_window);
      } else {
        next.rsi_window = String(p.rsi_window ?? prev.rsi_window);
        next.oversold = String(p.oversold ?? prev.oversold);
        next.overbought = String(p.overbought ?? prev.overbought);
      }
      return next;
    });
    setNotice(`已将参数 ${JSON.stringify(row.params)} 回填到主表单，点击「执行回测」生成完整报告。`);
  }

  async function onExportReport() {
    if (!form.security_id) {
      setNotice("请先选择标的再导出研究报告。");
      return;
    }
    setBusy(true);
    try {
      await exportBacktestReportMd({
        symbol: Number(form.security_id),
        start_date: form.start_date || undefined,
        end_date: form.end_date || undefined,
        execution_mode: form.execution_model,
      });
      setNotice("研究报告 Markdown 已导出。");
    } catch (err) {
      setError(errText(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="mx-auto max-w-[1400px] p-4 sm:p-6 lg:p-7">
      <RegimeRibbonCard />
      <div className="mb-4 flex flex-wrap items-center gap-3">
        <h1 className="text-xl font-semibold">策略回测</h1>
        <span className="rounded bg-amber-100 px-2 py-0.5 text-xs font-medium text-amber-800 dark:bg-amber-900 dark:text-amber-200">
          Simulation / {mode === "mock" ? "Mock 离线数据" : "AKShare 实盘研究"}
        </span>
        <div className="no-print ml-auto flex items-center gap-2">
          <button
            type="button"
            data-testid="export-report-md"
            onClick={() => void onExportReport()}
            disabled={busy}
            className="rounded border border-slate-300 px-3 py-1 text-xs hover:bg-slate-100 disabled:opacity-40 dark:border-white/10 dark:hover:bg-white/[0.06]"
          >
            导出研究报告 (.md)
          </button>
          <button
            type="button"
            data-testid="print-report"
            onClick={() => window.print()}
            className="rounded border border-slate-300 px-3 py-1 text-xs hover:bg-slate-100 dark:border-white/10 dark:hover:bg-white/[0.06]"
          >
            打印报告
          </button>
        </div>
      </div>
      <DataSourceBanner compact onSynced={() => void load()} />
      <p className="mb-4 text-xs text-slate-500">
        T 日收盘产生信号、T+1 日开盘价成交，计入手续费与滑点；按 disclosed_at 防未来函数，跳过质量异常 bar。仅历史模拟，不构成投资建议，不写真实账本、不接入券商交易。
      </p>

      {state === "loading" && (
        <LiquidStepper
          status="running"
          label="正在加载回测策略与历史记录…"
          steps={[
            { key: "strategies", label: "读取策略白名单", state: "done" },
            { key: "runs", label: "汇总历史回测", state: "active" },
          ]}
          data-testid="backtest-stepper"
          className="mb-4"
        />
      )}
      {state === "error" && <ErrorState message={error ?? "unknown"} onRetry={() => void load()} />}

      {state === "ok" && (
        <div role="tablist" aria-label="回测模式" className="mb-4 flex gap-2">
          <button
            type="button"
            role="tab"
            aria-selected={tab === "single"}
            data-testid="tab-single"
            onClick={() => setTab("single")}
            className={`rounded px-3 py-1.5 text-sm ${
              tab === "single"
                ? "bg-slate-900 text-white dark:bg-slate-100 dark:text-slate-900"
                : "border border-slate-300 dark:border-white/10"
            }`}
          >
            单标的回测
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={tab === "portfolio"}
            data-testid="tab-portfolio"
            onClick={() => setTab("portfolio")}
            className={`rounded px-3 py-1.5 text-sm ${
              tab === "portfolio"
                ? "bg-slate-900 text-white dark:bg-slate-100 dark:text-slate-900"
                : "border border-slate-300 dark:border-white/10"
            }`}
          >
            多标的等权组合
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={tab === "robustness"}
            data-testid="tab-robustness"
            onClick={() => setTab("robustness")}
            className={`rounded px-3 py-1.5 text-sm ${
              tab === "robustness"
                ? "bg-slate-900 text-white dark:bg-slate-100 dark:text-slate-900"
                : "border border-slate-300 dark:border-white/10"
            }`}
          >
            稳健性检验
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={tab === "combine"}
            data-testid="tab-combine"
            onClick={() => setTab("combine")}
            className={`rounded px-3 py-1.5 text-sm ${
              tab === "combine"
                ? "bg-slate-900 text-white dark:bg-slate-100 dark:text-slate-900"
                : "border border-slate-300 dark:border-white/10"
            }`}
          >
            组合合成
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={tab === "heatmap"}
            data-testid="tab-heatmap"
            onClick={() => setTab("heatmap")}
            className={`rounded px-3 py-1.5 text-sm ${
              tab === "heatmap"
                ? "bg-slate-900 text-white dark:bg-slate-100 dark:text-slate-900"
                : "border border-slate-300 dark:border-white/10"
            }`}
          >
            参数热力图
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={tab === "compare"}
            data-testid="tab-compare"
            onClick={() => setTab("compare")}
            className={`rounded px-3 py-1.5 text-sm ${
              tab === "compare"
                ? "bg-slate-900 text-white dark:bg-slate-100 dark:text-slate-900"
                : "border border-slate-300 dark:border-white/10"
            }`}
          >
            多策略对比
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={tab === "mix"}
            data-testid="tab-mix"
            onClick={() => setTab("mix")}
            className={`rounded px-3 py-1.5 text-sm ${
              tab === "mix"
                ? "bg-slate-900 text-white dark:bg-slate-100 dark:text-slate-900"
                : "border border-slate-300 dark:border-white/10"
            }`}
          >
            组合微调
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={tab === "blend"}
            data-testid="tab-blend"
            onClick={() => setTab("blend")}
            className={`rounded px-3 py-1.5 text-sm ${
              tab === "blend"
                ? "bg-slate-900 text-white dark:bg-slate-100 dark:text-slate-900"
                : "border border-slate-300 dark:border-white/10"
            }`}
          >
            权重叠加
          </button>
        </div>
      )}

      {state === "ok" && (
        <section
          data-testid="preset-panel"
          className="mb-4 rounded-xl border border-slate-200 p-3 text-xs dark:border-white/10"
        >
          <div className="mb-2 flex flex-wrap items-center gap-2">
            <span className="font-medium">策略预设</span>
            <span className="text-slate-500">（保存/加载常用回测参数，一键复跑；仅结构化参数，不写账本）</span>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <select
              data-testid="preset-select"
              value={presetId}
              onChange={(e) => setPresetId(e.target.value)}
              className="rounded border border-slate-300 px-2 py-1 dark:border-white/10 dark:bg-white/[0.04]"
            >
              <option value="">选择已存预设…</option>
              {presets.map((p) => (
                <option key={p.id} value={p.id}>
                  #{p.id} {p.name} ({p.mode === "portfolio" ? "组合" : "单标的"}·{p.strategy_type})
                </option>
              ))}
            </select>
            <button
              type="button"
              data-testid="preset-load"
              onClick={() => onLoadPreset()}
              disabled={presetBusy || !presetId}
              className="rounded border border-slate-300 px-3 py-1 hover:bg-slate-100 disabled:opacity-40 dark:border-white/10 dark:hover:bg-white/[0.06]"
            >
              加载预设
            </button>
            <button
              type="button"
              data-testid="preset-delete"
              onClick={() => void onDeletePreset()}
              disabled={presetBusy || !presetId}
              className="rounded border border-red-400 px-3 py-1 text-red-700 hover:bg-red-50 disabled:opacity-40 dark:text-red-300"
            >
              删除预设
            </button>
            <span className="mx-1 text-slate-300">|</span>
            <input
              data-testid="preset-name"
              value={presetName}
              onChange={(e) => setPresetName(e.target.value)}
              placeholder="预设名称，如 MA20 默认"
              className="w-44 rounded border border-slate-300 px-2 py-1 dark:border-white/10 dark:bg-white/[0.04]"
            />
            <button
              type="button"
              data-testid="preset-save"
              onClick={() => void onSavePreset()}
              disabled={presetBusy}
              className="rounded bg-slate-900 px-3 py-1 text-white hover:opacity-90 disabled:opacity-40 dark:bg-slate-100 dark:text-slate-900"
            >
              保存当前参数为预设
            </button>
            {presetNotice && (
              <span data-testid="preset-notice" className="text-amber-600 dark:text-amber-400">
                {presetNotice}
              </span>
            )}
          </div>
        </section>
      )}

      {state === "ok" && tab === "portfolio" && (
        <PortfolioBacktestPanel securities={securities} initialSelected={initialSymbols} />
      )}

      {state === "ok" && tab === "robustness" && (
        <RobustnessPanel securities={securities} runs={runs} />
      )}

      {state === "ok" && tab === "combine" && <StrategyCombinePanel runs={runs} />}

      {state === "ok" && tab === "heatmap" && (
        <ParameterHeatmapPanel securities={securities} />
      )}

      {state === "ok" && tab === "compare" && (
        <StrategyComparePanel
          securities={securities}
          onPickStrategy={(strategy, securityId) => {
            setForm((prev) => ({
              ...prev,
              strategy,
              security_id: String(securityId),
            }));
            setNotice(`已预填 ${strategy}（标的 ${securityId}）至主回测表单。`);
            setTab("single");
          }}
        />
      )}

      {state === "ok" && tab === "mix" && <StrategyMixPanel runs={runs} />}

      {state === "ok" && tab === "blend" && <StrategyBlendPanel securities={securities} />}

      {state === "ok" && tab === "single" && (
        <>
          <BacktestBookmarks
            current={{
              strategy: form.strategy,
              params: buildStrategyParams(form),
              execution_model: form.execution_model,
            }}
            onApply={onApplyBookmark}
          />
          <form
            data-testid="backtest-form"
            onSubmit={(e) => {
              e.preventDefault();
              void onSubmit();
            }}
            className="mb-6 rounded-xl border border-slate-200 p-4 dark:border-white/10"
          >
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-4">
              <Field label="标的" error={errors.security_id}>
                <select
                  value={form.security_id}
                  onChange={(e) => setField("security_id", e.target.value)}
                  className="w-full rounded border border-slate-300 px-2 py-1.5 text-sm dark:border-white/10 dark:bg-white/[0.04]"
                >
                  <option value="">选择标的…</option>
                  {securities.map((s) => (
                    <option key={s.security_id} value={s.security_id}>
                      {s.code} {s.name}
                    </option>
                  ))}
                </select>
              </Field>
              <Field label="内置策略">
                <select
                  data-testid="strategy-select"
                  value={form.strategy}
                  onChange={(e) => setField("strategy", e.target.value as BacktestStrategy)}
                  className="w-full rounded border border-slate-300 px-2 py-1.5 text-sm dark:border-white/10 dark:bg-white/[0.04]"
                >
                  {strategies.map((s) => (
                    <option key={s.name} value={s.name}>
                      {s.label ? `${s.label}（${s.name}）` : s.name}
                    </option>
                  ))}
                </select>
              </Field>
              {form.strategy === "MA_CROSS" ? (
                <>
                  <Field label="快线窗口" error={errors.fast_window}>
                    <input inputMode="numeric" value={form.fast_window} onChange={(e) => setField("fast_window", e.target.value)} className="w-full rounded border border-slate-300 px-2 py-1.5 text-sm dark:border-white/10 dark:bg-white/[0.04]" />
                  </Field>
                  <Field label="慢线窗口" error={errors.slow_window}>
                    <input inputMode="numeric" value={form.slow_window} onChange={(e) => setField("slow_window", e.target.value)} className="w-full rounded border border-slate-300 px-2 py-1.5 text-sm dark:border-white/10 dark:bg-white/[0.04]" />
                  </Field>
                </>
              ) : form.strategy === "MOMENTUM" ? (
                <>
                  <Field label="回看窗口(日)" error={errors.lookback_window}>
                    <input inputMode="numeric" value={form.lookback_window} onChange={(e) => setField("lookback_window", e.target.value)} className="w-full rounded border border-slate-300 px-2 py-1.5 text-sm dark:border-white/10 dark:bg-white/[0.04]" />
                  </Field>
                  <Field label="动量阈值(%)" error={errors.threshold_pct}>
                    <input inputMode="decimal" value={form.threshold_pct} onChange={(e) => setField("threshold_pct", e.target.value)} className="w-full rounded border border-slate-300 px-2 py-1.5 text-sm dark:border-white/10 dark:bg-white/[0.04]" />
                  </Field>
                </>
              ) : form.strategy === "bollinger_reversion" ? (
                <>
                  <Field label="布林窗口(日)" error={errors.bollinger_window}>
                    <input inputMode="numeric" value={form.bollinger_window} onChange={(e) => setField("bollinger_window", e.target.value)} className="w-full rounded border border-slate-300 px-2 py-1.5 text-sm dark:border-white/10 dark:bg-white/[0.04]" />
                  </Field>
                  <Field label="标准差倍数" error={errors.num_std}>
                    <input inputMode="decimal" value={form.num_std} onChange={(e) => setField("num_std", e.target.value)} className="w-full rounded border border-slate-300 px-2 py-1.5 text-sm dark:border-white/10 dark:bg-white/[0.04]" />
                  </Field>
                </>
              ) : form.strategy === "turtle_breakout" ? (
                <>
                  <Field label="入场窗口(日)" error={errors.entry_window}>
                    <input inputMode="numeric" value={form.entry_window} onChange={(e) => setField("entry_window", e.target.value)} className="w-full rounded border border-slate-300 px-2 py-1.5 text-sm dark:border-white/10 dark:bg-white/[0.04]" />
                  </Field>
                  <Field label="离场窗口(日)" error={errors.exit_window}>
                    <input inputMode="numeric" value={form.exit_window} onChange={(e) => setField("exit_window", e.target.value)} className="w-full rounded border border-slate-300 px-2 py-1.5 text-sm dark:border-white/10 dark:bg-white/[0.04]" />
                  </Field>
                </>
              ) : (
                <>
                  <Field label="RSI 窗口(日)" error={errors.rsi_window}>
                    <input inputMode="numeric" value={form.rsi_window} onChange={(e) => setField("rsi_window", e.target.value)} className="w-full rounded border border-slate-300 px-2 py-1.5 text-sm dark:border-white/10 dark:bg-white/[0.04]" />
                  </Field>
                  <Field label="超卖阈值" error={errors.oversold}>
                    <input inputMode="decimal" value={form.oversold} onChange={(e) => setField("oversold", e.target.value)} className="w-full rounded border border-slate-300 px-2 py-1.5 text-sm dark:border-white/10 dark:bg-white/[0.04]" />
                  </Field>
                  <Field label="超买阈值" error={errors.overbought}>
                    <input inputMode="decimal" value={form.overbought} onChange={(e) => setField("overbought", e.target.value)} className="w-full rounded border border-slate-300 px-2 py-1.5 text-sm dark:border-white/10 dark:bg-white/[0.04]" />
                  </Field>
                </>
              )}
              <Field label="执行模式">
                <select
                  data-testid="execution-model-select"
                  value={form.execution_model}
                  onChange={(e) =>
                    setField(
                      "execution_model",
                      e.target.value as "stateless_target_weight" | "stateful_event",
                    )
                  }
                  className="w-full rounded border border-slate-300 px-2 py-1.5 text-sm dark:border-white/10 dark:bg-white/[0.04]"
                >
                  <option value="stateless_target_weight">无状态目标仓位（默认）</option>
                  <option value="stateful_event">严格状态机（逐 bar 持仓）</option>
                </select>
              </Field>
              <Field label="开始日期">
                <input type="date" value={form.start_date} onChange={(e) => setField("start_date", e.target.value)} className="w-full rounded border border-slate-300 px-2 py-1.5 text-sm dark:border-white/10 dark:bg-white/[0.04]" />
              </Field>
              <Field label="结束日期" error={errors.end_date}>
                <input type="date" value={form.end_date} onChange={(e) => setField("end_date", e.target.value)} className="w-full rounded border border-slate-300 px-2 py-1.5 text-sm dark:border-white/10 dark:bg-white/[0.04]" />
              </Field>
              <Field label="初始资金" error={errors.initial_cash}>
                <input inputMode="decimal" value={form.initial_cash} onChange={(e) => setField("initial_cash", e.target.value)} className="w-full rounded border border-slate-300 px-2 py-1.5 text-sm dark:border-white/10 dark:bg-white/[0.04]" />
              </Field>
              <Field label="手续费率" error={errors.fee_rate}>
                <input inputMode="decimal" value={form.fee_rate} onChange={(e) => setField("fee_rate", e.target.value)} className="w-full rounded border border-slate-300 px-2 py-1.5 text-sm dark:border-white/10 dark:bg-white/[0.04]" />
              </Field>
              <Field label="滑点(bps)" error={errors.slippage_bps}>
                <input inputMode="decimal" value={form.slippage_bps} onChange={(e) => setField("slippage_bps", e.target.value)} className="w-full rounded border border-slate-300 px-2 py-1.5 text-sm dark:border-white/10 dark:bg-white/[0.04]" />
              </Field>
              <Field label="基准指数(可选)">
                <select
                  value={form.benchmark_security_id}
                  onChange={(e) => setField("benchmark_security_id", e.target.value)}
                  className="w-full rounded border border-slate-300 px-2 py-1.5 text-sm dark:border-white/10 dark:bg-white/[0.04]"
                >
                  <option value="">不对比基准</option>
                  {securities.filter((s) => s.security_type === "index").map((s) => (
                    <option key={s.security_id} value={s.security_id}>
                      {s.code} {s.name}
                    </option>
                  ))}
                </select>
              </Field>
              <Field label="样本外切分日期" error={errors.split_date}>
                <input type="date" value={form.split_date} onChange={(e) => setField("split_date", e.target.value)} className="w-full rounded border border-slate-300 px-2 py-1.5 text-sm dark:border-white/10 dark:bg-white/[0.04]" />
              </Field>
            </div>

            <details className="mt-3 rounded border border-slate-200 p-3 dark:border-white/10">
              <summary className="cursor-pointer text-xs font-medium">A 股规则与费用模型（默认主板口径）</summary>
              <div className="mt-3 grid grid-cols-2 gap-3 sm:grid-cols-4">
                <label className="flex items-center gap-2 text-xs">
                  <input type="checkbox" checked={form.enable_t_plus_one} onChange={(e) => setField("enable_t_plus_one", e.target.checked)} />
                  启用 T+1 卖出限制
                </label>
                <label className="flex items-center gap-2 text-xs">
                  <input type="checkbox" checked={form.enable_price_limits} onChange={(e) => setField("enable_price_limits", e.target.checked)} />
                  启用涨跌停约束
                </label>
                <label className="flex items-center gap-2 text-xs">
                  <input type="checkbox" checked={form.auto_board_limits} onChange={(e) => setField("auto_board_limits", e.target.checked)} />
                  自动识别板块涨跌停（主板10%/科创创业20%/北交所30%）
                </label>
                <Field label="涨停阈值(%)" error={errors.limit_up_pct}>
                  <input inputMode="decimal" value={form.limit_up_pct} disabled={!form.enable_price_limits || form.auto_board_limits} onChange={(e) => setField("limit_up_pct", e.target.value)} className="w-full rounded border border-slate-300 px-2 py-1.5 text-sm disabled:opacity-40 dark:border-white/10 dark:bg-white/[0.04]" />
                </Field>
                <Field label="跌停阈值(%)" error={errors.limit_down_pct}>
                  <input inputMode="decimal" value={form.limit_down_pct} disabled={!form.enable_price_limits || form.auto_board_limits} onChange={(e) => setField("limit_down_pct", e.target.value)} className="w-full rounded border border-slate-300 px-2 py-1.5 text-sm disabled:opacity-40 dark:border-white/10 dark:bg-white/[0.04]" />
                </Field>
                <Field label="最低佣金(元)" error={errors.min_commission}>
                  <input inputMode="decimal" value={form.min_commission} onChange={(e) => setField("min_commission", e.target.value)} className="w-full rounded border border-slate-300 px-2 py-1.5 text-sm dark:border-white/10 dark:bg-white/[0.04]" />
                </Field>
                <Field label="卖出印花税率" error={errors.stamp_tax_rate}>
                  <input inputMode="decimal" value={form.stamp_tax_rate} onChange={(e) => setField("stamp_tax_rate", e.target.value)} className="w-full rounded border border-slate-300 px-2 py-1.5 text-sm dark:border-white/10 dark:bg-white/[0.04]" />
                </Field>
                <Field label="双向过户费率" error={errors.transfer_fee_rate}>
                  <input inputMode="decimal" value={form.transfer_fee_rate} onChange={(e) => setField("transfer_fee_rate", e.target.value)} className="w-full rounded border border-slate-300 px-2 py-1.5 text-sm dark:border-white/10 dark:bg-white/[0.04]" />
                </Field>
              </div>
              <p className="mt-2 text-[11px] text-slate-500">
                佣金=max(成交额×佣金率, 最低佣金)；卖出另计印花税；双向过户费；滑点按 bps 计入成交价。涨跌停/停牌/T+1 违规将记入被拦截信号。
              </p>
            </details>
            <div className="mt-3 flex flex-wrap items-center gap-3">
              <button
                type="submit"
                disabled={busy}
                className="rounded bg-slate-900 px-4 py-1.5 text-sm text-white disabled:opacity-40 dark:bg-slate-100 dark:text-slate-900"
              >
                {busy ? "运行中…" : "执行回测"}
              </button>
              {notice && <span data-testid="backtest-notice" className="text-xs text-amber-600 dark:text-amber-400">{notice}</span>}
            </div>
          </form>



          {current ? (
            <section data-testid="backtest-result" className="mb-6">
              <div className="mb-2 flex flex-wrap items-center gap-2">
                <h2 className="text-lg font-medium">
                  回测结果 #{current.id} · {current.strategy_name} · {current.code} {current.name}
                </h2>
                <span
                  data-testid="execution-model-badge"
                  title={
                    current.execution_model === "stateful_event"
                      ? "严格状态机：逐 bar 维护真实持仓状态，持仓期不被滑窗提前踢出"
                      : "无状态目标仓位：每 bar 依据可见滑窗独立重算目标仓位"
                  }
                  className={`rounded px-2 py-0.5 text-xs font-medium ${
                    current.execution_model === "stateful_event"
                      ? "bg-emerald-100 text-emerald-800 dark:bg-emerald-900 dark:text-emerald-200"
                      : "bg-slate-100 text-slate-600 dark:bg-white/10 dark:text-slate-300"
                  }`}
                >
                  {current.execution_model === "stateful_event" ? "严格状态机" : "无状态目标仓位"}
                </span>
                <button
                  type="button"
                  data-testid="export-backtest-csv"
                  onClick={() =>
                    void exportBacktestCsv(current.id)
                      .then(() => setNotice("回测 CSV 已导出（净值 + 交易明细）。"))
                      .catch((err) => setNotice(errText(err)))
                  }
                  className="rounded border border-slate-300 px-3 py-1 text-xs hover:bg-slate-100 dark:border-white/10 dark:hover:bg-white/[0.06]"
                >
                  导出回测 CSV
                </button>
                <button
                  type="button"
                  data-testid="note-draft-btn"
                  onClick={() => onBuildNoteDraft()}
                  className="ml-auto rounded border border-slate-300 px-3 py-1 text-xs hover:bg-slate-100 dark:border-white/10 dark:hover:bg-white/[0.06]"
                >
                  沉淀为研究笔记
                </button>
              </div>
              {current.execution_model === "stateful_event" && (
                <div data-testid="stateful-execution-panel" className="mb-4 rounded-xl border border-slate-200 p-3 dark:border-white/10">
                  <div className="mb-2 flex flex-wrap items-center gap-2">
                    <h3 className="text-sm font-medium">严格状态机 · 执行统计</h3>
                    <span className="rounded bg-emerald-100 px-2 py-0.5 text-xs font-medium text-emerald-800 dark:bg-emerald-900 dark:text-emerald-200">
                      stateful_event
                    </span>
                    <button
                      type="button"
                      data-testid="export-execution-fills-csv"
                      onClick={() =>
                        void exportExecutionFillsCsv(buildBacktestPayload(form))
                          .then(() => setNotice("成交明细 CSV 已导出（完整，不截断）。"))
                          .catch((err) => setNotice(errText(err)))
                      }
                      className="ml-auto rounded border border-slate-300 px-3 py-1 text-xs hover:bg-slate-100 dark:border-white/10 dark:hover:bg-white/[0.06]"
                    >
                      导出完整成交明细 CSV
                    </button>
                  </div>
                  <div className="mb-3 grid grid-cols-2 gap-2 text-xs sm:grid-cols-4">
                    <div className="rounded-lg border border-slate-200 p-2 dark:border-white/10">
                      <div className="text-slate-500">平均持仓天数</div>
                      <div className="font-semibold tabular-nums">
                        {current.execution_stats?.avg_holding_days ?? "—"}
                      </div>
                    </div>
                    <div className="rounded-lg border border-slate-200 p-2 dark:border-white/10">
                      <div className="text-slate-500">盈亏比(PF)</div>
                      <div className="font-semibold tabular-nums">
                        {current.execution_stats?.profit_factor ?? "—"}
                      </div>
                    </div>
                    <div className="rounded-lg border border-slate-200 p-2 dark:border-white/10">
                      <div className="text-slate-500">期望值(元)</div>
                      <div className="font-semibold tabular-nums">
                        {current.execution_stats?.expectancy ?? "—"}
                      </div>
                    </div>
                    <div className="rounded-lg border border-slate-200 p-2 dark:border-white/10">
                      <div className="text-slate-500">最长连亏</div>
                      <div className="font-semibold tabular-nums">
                        {current.execution_stats?.max_consecutive_losses ?? "—"}
                      </div>
                    </div>
                  </div>
                  {(current.simulated_fills ?? []).length > 0 ? (
                    <div className="overflow-x-auto rounded-lg border border-slate-200 dark:border-white/10">
                      <table data-testid="execution-fills-table" className="w-full text-xs tabular-nums">
                        <thead className="text-slate-500">
                          <tr>
                            <th className="px-2 py-1 text-left">日期</th>
                            <th className="px-2 py-1 text-left">方向</th>
                            <th className="px-2 py-1 text-right">价格</th>
                            <th className="px-2 py-1 text-right">数量</th>
                            <th className="px-2 py-1 text-left">原因码</th>
                            <th className="px-2 py-1 text-right">持仓天数</th>
                            <th className="px-2 py-1 text-right">已实现盈亏</th>
                          </tr>
                        </thead>
                        <tbody>
                          {(current.simulated_fills ?? []).map((f, idx) => (
                            <tr
                              key={`${f.date}-${idx}`}
                              className="border-t border-slate-100 dark:border-white/5"
                            >
                              <td className="px-2 py-1 whitespace-nowrap">{f.date}</td>
                              <td className="px-2 py-1 font-medium">{f.side}</td>
                              <td className="px-2 py-1 text-right">{f.price.toFixed(2)}</td>
                              <td className="px-2 py-1 text-right">{f.quantity}</td>
                              <td className="px-2 py-1">
                                <span className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[11px] text-slate-600 dark:bg-white/10 dark:text-slate-300">
                                  {f.reason}
                                </span>
                              </td>
                              <td className="px-2 py-1 text-right">{f.holding_days ?? "—"}</td>
                              <td className="px-2 py-1 text-right">
                                {f.realized_pnl === null ? "—" : f.realized_pnl.toFixed(2)}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  ) : (
                    <p data-testid="execution-fills-empty" className="rounded-lg border border-dashed border-slate-200 p-3 text-xs text-slate-500 dark:border-white/10">
                      区间内暂无严格状态机成交；可调整参数或扩大回测区间后重跑。
                    </p>
                  )}
                  {current.simulated_fills_truncated && (
                    <p className="mt-1 text-[11px] text-slate-500">成交明细已截断至 200 条，导出 CSV 获取完整记录。</p>
                  )}
                </div>
              )}
              {noteDraft && (
                <div
                  data-testid="note-draft-panel"
                  className="mb-4 rounded-xl border border-slate-200 p-2 dark:border-white/10"
                >
                  <div className="mb-1 flex items-center gap-2 text-xs">
                    <span className="font-medium">研究笔记草稿（可复制到笔记）</span>
                    <button
                      type="button"
                      data-testid="note-draft-copy"
                      onClick={() => void onCopyNoteDraft()}
                      className="ml-auto rounded border border-slate-300 px-2 py-0.5 hover:bg-slate-100 dark:border-white/10 dark:hover:bg-white/[0.06]"
                    >
                      {noteCopied ? "已复制" : "复制草稿"}
                    </button>
                    <button
                      type="button"
                      data-testid="note-draft-close"
                      onClick={() => setNoteDraft(null)}
                      className="rounded border border-slate-300 px-2 py-0.5 hover:bg-slate-100 dark:border-white/10 dark:hover:bg-white/[0.06]"
                    >
                      关闭
                    </button>
                  </div>
                  <textarea
                    data-testid="note-draft-text"
                    readOnly
                    value={noteDraft}
                    rows={10}
                    className="w-full rounded border border-slate-200 p-2 font-mono text-[11px] dark:border-white/10 dark:bg-[#131722]"
                  />
                </div>
              )}
              <div className="mb-4 grid grid-cols-2 gap-3 sm:grid-cols-4 lg:grid-cols-8">
                <MetricCard label="总收益率" value={formatMetricPct(current.metrics.total_return_pct)} />
                <MetricCard label="年化收益率" value={formatMetricPct(current.metrics.annualized_return_pct)} />
                <MetricCard label="最大回撤" value={formatMetricPct(-Math.abs(current.metrics.max_drawdown_pct))} />
                <MetricCard label="夏普比率" value={formatRatio(current.metrics.sharpe_ratio)} />
                <MetricCard label="卡玛比率" value={formatRatio(current.metrics.calmar_ratio)} />
                <MetricCard label="胜率" value={formatMetricPct(current.metrics.win_rate_pct)} />
                <MetricCard label="交易次数" value={String(current.metrics.trade_count)} />
                {current.benchmark_metrics && current.benchmark_metrics.excess_return_pct !== undefined && (
                  <MetricCard label="超额收益(相对基准)" value={formatMetricPct(current.benchmark_metrics.excess_return_pct)} />
                )}
              </div>
              {(current.in_sample_metrics && Object.keys(current.in_sample_metrics).length > 0 ||
                current.oos_metrics && Object.keys(current.oos_metrics).length > 0) && (
                <div data-testid="is-oos-comparison" className="mb-4 grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <div className="rounded border border-slate-200 p-3 text-xs dark:border-white/10">
                    <div className="font-semibold">样本内 (IS)</div>
                    <div className="mt-1">
                      收益 {formatMetricPct(current.in_sample_metrics?.total_return_pct)} · 夏普{" "}
                      {formatRatio(current.in_sample_metrics?.sharpe_ratio)} · 卡玛{" "}
                      {formatRatio(current.in_sample_metrics?.calmar_ratio)} · 回撤{" "}
                      {formatMetricPct(current.in_sample_metrics?.max_drawdown_pct)} · 胜率{" "}
                      {formatMetricPct(current.in_sample_metrics?.win_rate_pct)} · 交易{" "}
                      {current.in_sample_metrics?.trade_count ?? 0}
                    </div>
                  </div>
                  <div className="rounded border border-slate-200 p-3 text-xs dark:border-white/10">
                    <div className="font-semibold">样本外 (OOS)</div>
                    <div className="mt-1">
                      收益 {formatMetricPct(current.oos_metrics?.total_return_pct)} · 夏普{" "}
                      {formatRatio(current.oos_metrics?.sharpe_ratio)} · 卡玛{" "}
                      {formatRatio(current.oos_metrics?.calmar_ratio)} · 回撤{" "}
                      {formatMetricPct(current.oos_metrics?.max_drawdown_pct)} · 胜率{" "}
                      {formatMetricPct(current.oos_metrics?.win_rate_pct)} · 交易{" "}
                      {current.oos_metrics?.trade_count ?? 0}
                    </div>
                  </div>
                </div>
              )}
              <p className="mb-2 text-xs text-slate-500">
                期末资金 {formatMoney(current.metrics.final_cash)} · 有效 bar {current.metrics.bar_count} ·
                质量跳过 {current.metrics.skipped_quality_bars} · 被拦截信号 {current.metrics.blocked_count} ·
                手续费率 {current.fee_rate} · 滑点 {current.slippage_bps} bps ·
                {current.notice}
              </p>
              <div className="mb-4 rounded-xl border border-slate-200 p-2 dark:border-white/10">
                <EquityCurveChart
                  points={current.equity_curve}
                  benchmark={current.benchmark_curve}
                  splitDate={typeof current.split_config?.split_date === "string" ? current.split_config.split_date : undefined}
                />
              </div>

              {current.analytics && (
                <section data-testid="single-analytics" className="mb-4">
                  <h3 className="mb-2 text-base font-medium">回测诊断</h3>
                  <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                    <div
                      data-testid="single-return-distribution"
                      className="rounded border border-slate-200 p-2 dark:border-white/10"
                    >
                      <div className="mb-1 text-xs font-medium">日收益率分布</div>
                      <ReturnDistributionChart
                        distribution={current.analytics.return_distribution}
                      />
                    </div>
                    <div
                      data-testid="single-top-drawdowns"
                      className="rounded border border-slate-200 p-2 dark:border-white/10"
                    >
                      <div className="mb-1 text-xs font-medium">Top 3 回撤区间</div>
                      <TopDrawdownsTable drawdowns={current.analytics.top_drawdowns} />
                    </div>
                  </div>
                  {current.analytics.rolling.length > 0 ? (
                    <p data-testid="single-rolling-summary" className="mt-2 text-xs text-slate-500">
                      滚动 {current.analytics.rolling_window} 日最新：夏普{" "}
                      {current.analytics.rolling[
                        current.analytics.rolling.length - 1
                      ].sharpe.toFixed(2)}{" "}
                      · 年化波动{" "}
                      {current.analytics.rolling[
                        current.analytics.rolling.length - 1
                      ].annualized_volatility_pct.toFixed(2)}
                      %（序列共 {current.analytics.rolling.length} 个点）
                    </p>
                  ) : (
                    <p data-testid="single-rolling-summary" className="mt-2 text-xs text-slate-500">
                      滚动 {current.analytics.rolling_window} 日指标：数据不足（需至少{" "}
                      {current.analytics.rolling_window + 1} 个交易日）
                    </p>
                  )}
                </section>
              )}

              {current.blocked_signals && current.blocked_signals.length > 0 && (
                <div data-testid="blocked-signals" className="mb-4 rounded border border-amber-200 p-3 text-xs dark:border-amber-800">
                  <div className="font-semibold">被拦截信号 / 原因（{current.blocked_signals.length}）</div>
                  <ul className="mt-1 list-disc pl-5">
                    {current.blocked_signals.slice(0, 10).map((b, idx) => (
                      <li key={`${b.fill_date}-${b.reason}-${idx}`}>
                        {b.fill_date} {b.side} · {b.reason} · {b.detail}
                      </li>
                    ))}
                  </ul>
                </div>
              )}

              <h3 className="mb-2 text-base font-medium">模拟成交记录</h3>
              {current.trades.length === 0 ? (
                <EmptyState message="本次回测无模拟成交" />
              ) : (
                <div className="mb-6 overflow-x-auto rounded-xl border border-slate-200 dark:border-white/10">
                  <table className="w-full text-sm tabular-nums">
                    <thead className="bg-slate-50 text-left text-slate-500 dark:bg-white/[0.04]">
                      <tr>
                        <th className="px-3 py-2">方向</th>
                        <th className="px-3 py-2">信号日</th>
                        <th className="px-3 py-2">成交日</th>
                        <th className="px-3 py-2 text-right">成交价</th>
                        <th className="px-3 py-2 text-right">股数</th>
                        <th className="px-3 py-2 text-right">费用</th>
                        <th className="px-3 py-2 text-right">费用拆解 (佣金/印花/过户)</th>
                        <th className="px-3 py-2 text-right">滑点</th>
                        <th className="px-3 py-2 text-right">已实现盈亏</th>
                      </tr>
                    </thead>
                    <tbody>
                      {current.trades.map((t, idx) => (
                        <tr key={`${t.fill_date}-${idx}`} className="border-t border-slate-100 dark:border-white/[0.06]">
                          <td className="px-3 py-2">{t.side}</td>
                          <td className="px-3 py-2">{t.signal_date}</td>
                          <td className="px-3 py-2">{t.fill_date}</td>
                          <td className="px-3 py-2 text-right">{formatMoney(t.fill_price)}</td>
                          <td className="px-3 py-2 text-right">{t.quantity}</td>
                          <td className="px-3 py-2 text-right">{formatMoney(t.fee)}</td>
                          <td className="px-3 py-2 text-right text-xs text-slate-500">
                            {formatMoney(t.commission)} / {formatMoney(t.stamp_tax)} / {formatMoney(t.transfer_fee)}
                          </td>
                          <td className="px-3 py-2 text-right">{formatMoney(t.slippage_cost)}</td>
                          <td className="px-3 py-2 text-right">{t.realized_pnl === null ? "--" : formatMoney(t.realized_pnl, true)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </section>
          ) : (
            <EmptyState message="尚未执行回测" hint="填写参数并点击「执行回测」生成历史模拟结果。" />
          )}

          <section data-testid="backtest-grid" className="mb-6 rounded-xl border border-slate-200 p-4 dark:border-white/10">
            <h2 className="mb-1 text-lg font-medium">参数网格扫描（防过拟合：仅按样本内指标排序）</h2>
            <p className="mb-3 text-xs text-slate-500">
              对白名单策略做确定性网格扫描（单次最多 25 组，非法组合自动过滤）；必须填写样本外切分日期；结果严格按样本内（IS）总收益 / 夏普 / 卡玛排序，绝不按样本外（OOS）挑参，并标注过拟合退化值（IS−OOS）。
            </p>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-5">
              {form.strategy === "MA_CROSS" ? (
                <>
                  <Field label="快线候选（逗号分隔）" error={gridErrors.fast_windows}>
                    <input value={gridForm.fast_windows} onChange={(e) => setGridField("fast_windows", e.target.value)} className="w-full rounded border border-slate-300 px-2 py-1.5 text-sm dark:border-white/10 dark:bg-white/[0.04]" />
                  </Field>
                  <Field label="慢线候选（逗号分隔）" error={gridErrors.slow_windows}>
                    <input value={gridForm.slow_windows} onChange={(e) => setGridField("slow_windows", e.target.value)} className="w-full rounded border border-slate-300 px-2 py-1.5 text-sm dark:border-white/10 dark:bg-white/[0.04]" />
                  </Field>
                </>
              ) : (
                <>
                  <Field label="回看窗口候选（逗号分隔）" error={gridErrors.lookback_windows}>
                    <input value={gridForm.lookback_windows} onChange={(e) => setGridField("lookback_windows", e.target.value)} className="w-full rounded border border-slate-300 px-2 py-1.5 text-sm dark:border-white/10 dark:bg-white/[0.04]" />
                  </Field>
                  <Field label="动量阈值候选（逗号分隔）" error={gridErrors.threshold_pcts}>
                    <input value={gridForm.threshold_pcts} onChange={(e) => setGridField("threshold_pcts", e.target.value)} className="w-full rounded border border-slate-300 px-2 py-1.5 text-sm dark:border-white/10 dark:bg-white/[0.04]" />
                  </Field>
                </>
              )}
              <Field label="排序依据（仅样本内）" error={gridErrors.sort_by}>
                <select
                  aria-label="排序依据（仅样本内）"
                  value={gridForm.sort_by}
                  onChange={(e) => setGridField("sort_by", e.target.value as BacktestGridFormValues["sort_by"])}
                  className="w-full rounded border border-slate-300 px-2 py-1.5 text-sm dark:border-white/10 dark:bg-white/[0.04]"
                >
                  <option value="in_sample_total_return">IS 总收益</option>
                  <option value="in_sample_sharpe">IS 夏普比率</option>
                  <option value="in_sample_calmar">IS 卡玛比率</option>
                </select>
              </Field>
              <Field label="样本外切分日期（复用主表单）" error={gridErrors.split_date}>
                <input type="date" aria-label="网格样本外切分日期" value={form.split_date} onChange={(e) => setField("split_date", e.target.value)} className="w-full rounded border border-slate-300 px-2 py-1.5 text-sm dark:border-white/10 dark:bg-white/[0.04]" />
              </Field>
              <div className="flex items-end">
                <button
                  type="button"
                  onClick={() => void onRunGrid()}
                  disabled={gridBusy}
                  className="w-full rounded bg-slate-900 px-3 py-1.5 text-sm text-white disabled:opacity-40 dark:bg-slate-100 dark:text-slate-900"
                >
                  {gridBusy ? "扫描中…" : "运行网格扫描"}
                </button>
              </div>
            </div>
            {gridNotice && <p data-testid="grid-notice" className="mt-2 text-xs text-amber-600 dark:text-amber-400">{gridNotice}</p>}

            {gridResult && (
              <div data-testid="grid-result" className="mt-3 overflow-x-auto rounded-xl border border-slate-200 dark:border-white/10">
                <table className="w-full text-sm tabular-nums">
                  <thead className="bg-slate-50 text-left text-slate-500 dark:bg-white/[0.04]">
                    <tr>
                      <th className="px-3 py-2">排名(按IS)</th>
                      <th className="px-3 py-2">参数组合</th>
                      <th className="px-3 py-2 text-right">IS 总收益</th>
                      <th className="px-3 py-2 text-right">IS 夏普</th>
                      <th className="px-3 py-2 text-right">IS 卡玛</th>
                      <th className="px-3 py-2 text-right">IS 最大回撤</th>
                      <th className="px-3 py-2 text-right">OOS 总收益</th>
                      <th className="px-3 py-2 text-right">OOS 最大回撤</th>
                      <th className="px-3 py-2 text-right">过拟合退化(IS−OOS)</th>
                      <th className="px-3 py-2">操作</th>
                    </tr>
                  </thead>
                  <tbody>
                    {gridResult.rows.map((row) => (
                      <tr key={`${row.rank}-${JSON.stringify(row.params)}`} className="border-t border-slate-100 dark:border-white/[0.06]">
                        <td className="px-3 py-2">#{row.rank}</td>
                        <td className="px-3 py-2 font-mono text-xs">
                          {Object.entries(row.params)
                            .map(([k, v]) => `${k}=${v}`)
                            .join(", ")}
                        </td>
                        <td className="px-3 py-2 text-right">{formatMetricPct(row.in_sample_metrics.total_return_pct)}</td>
                        <td className="px-3 py-2 text-right">{formatRatio(row.in_sample_metrics.sharpe_ratio)}</td>
                        <td className="px-3 py-2 text-right">{formatRatio(row.in_sample_metrics.calmar_ratio)}</td>
                        <td className="px-3 py-2 text-right">{formatMetricPct(-Math.abs(row.in_sample_metrics.max_drawdown_pct))}</td>
                        <td className="px-3 py-2 text-right">{formatMetricPct(row.oos_metrics.total_return_pct)}</td>
                        <td className="px-3 py-2 text-right">{formatMetricPct(-Math.abs(row.oos_metrics.max_drawdown_pct))}</td>
                        <td className="px-3 py-2 text-right">{formatMetricPct(row.oos_degradation)}</td>
                        <td className="px-3 py-2">
                          <button
                            type="button"
                            onClick={() => onBackfill(row)}
                            className="rounded border border-slate-300 px-2 py-0.5 text-xs hover:bg-slate-100 dark:border-white/10 dark:hover:bg-white/[0.06]"
                          >
                            回填参数
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            {gridResult && <GridHeatmap rows={gridResult.rows} strategy={gridResult.strategy} />}
          </section>

          <div className="mb-2 flex flex-wrap items-center gap-2">
            <h2 className="text-lg font-medium">历史回测记录</h2>
            <button
              type="button"
              data-testid="compare-submit"
              onClick={() => void onCompareRuns()}
              disabled={compareBusy || compareIds.length < 2 || compareIds.length > 4}
              className="rounded-lg border border-slate-300 px-3 py-1 text-xs hover:bg-slate-100 disabled:opacity-40 dark:border-white/10 dark:hover:bg-white/[0.06]"
            >
              {compareBusy ? "对比中…" : `对比策略（${compareIds.length}/4）`}
            </button>
            {compareError && (
              <span data-testid="compare-error" className="text-xs text-red-600 dark:text-red-400">
                {compareError}
              </span>
            )}
          </div>
          {runs.length === 0 ? (
            <EmptyState message="暂无历史回测记录" />
          ) : (
            <div className="overflow-x-auto rounded-xl border border-slate-200 dark:border-white/10">
              <table className="w-full text-sm tabular-nums">
                <thead className="bg-slate-50 text-left text-slate-500 dark:bg-white/[0.04]">
                  <tr>
                    <th className="px-2 py-2">选择</th>
                    <th className="px-3 py-2">ID</th>
                    <th className="px-3 py-2">策略</th>
                    <th className="px-3 py-2">标的</th>
                    <th className="px-3 py-2 text-right">总收益</th>
                    <th className="px-3 py-2 text-right">最大回撤</th>
                    <th className="px-3 py-2 text-right">交易次数</th>
                    <th className="px-3 py-2">数据源</th>
                    <th className="px-3 py-2">创建时间</th>
                    <th className="px-3 py-2">查看</th>
                  </tr>
                </thead>
                <tbody>
                  {runs.map((r) => (
                    <tr key={r.id} className="border-t border-slate-100 dark:border-white/[0.06]">
                      <td className="px-2 py-2">
                        <input
                          type="checkbox"
                          aria-label={`选择回测记录 #${r.id} 进行对比`}
                          data-testid={`compare-checkbox-${r.id}`}
                          checked={compareIds.includes(r.id)}
                          onChange={() => toggleCompare(r.id)}
                        />
                      </td>
                      <td className="px-3 py-2">#{r.id}</td>
                      <td className="px-3 py-2">{r.strategy_name}</td>
                      <td className="px-3 py-2">
                        <Link href={`/securities/${r.security_id}`} className="hover:underline">
                          {r.code} {r.name}
                        </Link>
                      </td>
                      <td className="px-3 py-2 text-right">{formatMetricPct(r.metrics.total_return_pct)}</td>
                      <td className="px-3 py-2 text-right">{formatMetricPct(-Math.abs(r.metrics.max_drawdown_pct))}</td>
                      <td className="px-3 py-2 text-right">{r.metrics.trade_count}</td>
                      <td className="px-3 py-2">{r.data_source}</td>
                      <td className="px-3 py-2">{formatDateTime(r.captured_at)}</td>
                      <td className="px-3 py-2">
                        <button
                          type="button"
                          onClick={() => setCurrent(r)}
                          className="rounded border border-slate-300 px-2 py-0.5 text-xs hover:bg-slate-100 disabled:opacity-40 dark:border-white/10 dark:hover:bg-white/[0.06]"
                        >
                          加载
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          {compareResult && <BacktestComparePanel comparison={compareResult} />}
        </>
      )}
    </main>
  );
}

function Field({ label, error, children }: { label: string; error?: string; children: React.ReactNode }) {
  return (
    <label className="block text-xs text-slate-600 dark:text-slate-300">
      <span className="mb-1 block">{label}</span>
      {children}
      {error && <span className="mt-1 block text-red-600 dark:text-red-400">{error}</span>}
    </label>
  );
}

function MetricCard({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-xl border border-slate-200 p-3 dark:border-white/10">
      <div className="text-xs text-slate-500">{label}</div>
      <div className="mt-1 font-semibold tabular-nums">{value}</div>
    </div>
  );
}

function formatRatio(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "--";
  return value.toFixed(2);
}

