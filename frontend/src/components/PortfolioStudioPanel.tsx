"use client";

import MonteCarloFanChart from "@/components/MonteCarloFanChart";
import useUserPreferences from "@/hooks/useUserPreferences";
import useGuestLock from "@/hooks/useGuestLock";
import PortfolioArenaChart from "@/components/PortfolioArenaChart";
import Link from "next/link";
import RegimeRibbon, { regimeLabel } from "@/components/RegimeRibbon";

import { useCallback, useEffect, useState } from "react";
import {
  ApiError,
  exportPortfolioReportMd,
  exportPortfolioRebalanceCsv,
  exportRebalancePlanCsv,
  exportSensitivityCsv,
  fetchSecurities,
  fetchWatchlists,
  postPortfolioBacktest,
  postPortfolioStressTest,
  postPortfolioWalkForward,
  postRebalancePlan,
  postRegimeAnalyze,
  postSensitivity,
  postCorrelationRisk,
  postBlackLitterman,
  postPortfolioMonteCarlo,
  postPortfolioCompare,
  postNotificationDispatch,
  type PortfolioStudioBacktestResponse,
  type PortfolioStudioStressResponse,
  type PortfolioStudioWalkForwardResponse,
  type PortfolioStudioPayload,
  type RebalancePlanPayload,
  type RebalancePlanResponse,
  type RegimeAnalyzeResponse,
  type CorrelationRiskResponse,
  type SensitivityResponse,
  type BLViewInput,
  type BlackLittermanResponse,
  type MonteCarloResponse,
  type PortfolioCompareResponse,
  type SecuritySummary,
} from "@/lib/api";

const STORAGE_KEY = "alphapilot.portfolio_studio.presets";

type Config = {
  symbols: number[];
  rebalance_freq: "daily" | "weekly" | "monthly" | "quarterly" | "buy_and_hold";
  allocation_method: "equal_weight" | "inverse_vol" | "min_variance" | "custom_weights" | "erc";
  max_weight: number;
  lookback_days: number;
  fee_bps: number;
  slippage_bps: number;
  start_date: string;
  end_date: string;
  custom_weights: Record<string, number>;
};

const DEFAULT_CONFIG: Config = {
  symbols: [],
  rebalance_freq: "monthly",
  allocation_method: "equal_weight",
  max_weight: 1.0,
  lookback_days: 60,
  fee_bps: 10,
  slippage_bps: 5,
  start_date: "",
  end_date: "",
  custom_weights: {},
};

interface SavedPreset {
  name: string;
  config: Config;
}

function errText(err: unknown): string {
  return err instanceof ApiError ? `${err.code}: ${err.message}` : "unknown error";
}

function EquityChart({
  curve,
  benchmark,
  visible,
  onToggle,
}: {
  curve: number[];
  benchmark: number[];
  visible: [boolean, boolean];
  onToggle: (idx: 0 | 1) => void;
}) {
  const [hover, setHover] = useState<number | null>(null);
  if (curve.length < 2) return <p className="text-xs text-slate-500">暂无净值曲线</p>;
  const all = [...(visible[0] ? curve : []), ...(visible[1] ? benchmark : [])];
  const min = Math.min(...all);
  const max = Math.max(...all);
  const span = max - min || 1;
  const y = (v: number) => 170 - (v - min) / span * 150;
  const x = (i: number) => 10 + i / (curve.length - 1) * 640;
  const build = (vals: number[]) => vals.map((v, i) => `${i === 0 ? "M" : "L"} ${x(i)} ${y(v)}`).join(" ");
  return (
    <div data-testid="portfolio-equity-chart" className="relative">
      <div className="mb-1 flex gap-2 text-[11px]">
        <button
          type="button"
          data-testid="legend-portfolio"
          onClick={() => onToggle(0)}
          className={visible[0] ? "text-blue-600 dark:text-blue-400" : "text-slate-400 line-through"}
        >
          ● 组合净值
        </button>
        <button
          type="button"
          data-testid="legend-benchmark"
          onClick={() => onToggle(1)}
          className={visible[1] ? "text-slate-600 dark:text-slate-300" : "text-slate-400 line-through"}
        >
          ● 等权基准
        </button>
        {hover !== null && (
          <span className="ml-auto tabular-nums text-slate-500">
            {hover + 1}/{curve.length} · {curve[hover].toFixed(0)} vs {benchmark[hover]?.toFixed(0)}
          </span>
        )}
      </div>
      <svg
        viewBox="0 0 660 180"
        role="img"
        aria-label="组合净值与等权基准对比曲线"
        className="h-44 w-full"
        onMouseLeave={() => setHover(null)}
        onMouseMove={(e) => {
          const rect = e.currentTarget.getBoundingClientRect();
          const idx = Math.round(((e.clientX - rect.left) / rect.width) * 660 - 10);
          const ratio = (idx - 10) / 640;
          setHover(Math.max(0, Math.min(curve.length - 1, Math.round(ratio * (curve.length - 1)))));
        }}
      >
        {visible[1] && <path d={build(benchmark)} fill="none" stroke="#94a3b8" strokeWidth="1.5" strokeDasharray="4 3" />}
        {visible[0] && <path d={build(curve)} fill="none" stroke="#2563eb" strokeWidth="2" />}
        {hover !== null && (
          <line x1={x(hover)} x2={x(hover)} y1="10" y2="175" stroke="#64748b" strokeDasharray="2 2" />
        )}
      </svg>
    </div>
  );
}

function DrawdownChart({ dates, curve }: { dates: string[]; curve: number[] }) {
  if (curve.length < 2) return <p className="text-xs text-slate-500">暂无回撤曲线</p>;
  let peak = curve[0];
  const dd = curve.map((v) => {
    peak = Math.max(peak, v);
    return peak > 0 ? -(peak - v) / peak * 100 : 0;
  });
  const worst = Math.min(...dd) || -1;
  const path = dd
    .map((v, i) => `${i === 0 ? "M" : "L"} ${10 + i / (dd.length - 1) * 640} ${12 + (v / worst) * 140}`)
    .join(" ");
  return (
    <div data-testid="portfolio-drawdown-chart" className="mt-3">
      <p className="mb-1 text-[11px] text-slate-500">
        水下回撤曲线 · 最深 {worst.toFixed(2)}% · {dates[0]} ~ {dates[dates.length - 1]}
      </p>
      <svg viewBox="0 0 660 165" role="img" aria-label="水下回撤曲线" className="h-32 w-full">
        <line x1="10" x2="650" y1="12" y2="12" stroke="#cbd5e1" strokeWidth="1" />
        <path d={path} fill="none" stroke="#e11d48" strokeWidth="1.5" />
      </svg>
    </div>
  );
}


/** U11: interactive multi-asset portfolio rebalance & walk-forward studio (read-only). */
export default function PortfolioStudioPanel() {
  const [config, setConfig] = useState<Config>({ ...DEFAULT_CONFIG });
  const [watchlist, setWatchlist] = useState<{ security_id: number; tags?: string[] }[]>([]);
  const [securities, setSecurities] = useState<SecuritySummary[]>([]);
  const [tab, setTab] = useState<"backtest" | "walk-forward" | "stress" | "rebalance" | "regime" | "correlation" | "sensitivity" | "black_litterman" | "monte_carlo" | "arena">("backtest");
  const [trainDays, setTrainDays] = useState(90);
  const [testDays, setTestDays] = useState(30);
  const [legend, setLegend] = useState<[boolean, boolean]>([true, true]);
  const [backtest, setBacktest] = useState<PortfolioStudioBacktestResponse | null>(null);
  const [walkForward, setWalkForward] = useState<PortfolioStudioWalkForwardResponse | null>(null);
  const [stress, setStress] = useState<PortfolioStudioStressResponse | null>(null);
  const [rebalancePlan, setRebalancePlan] = useState<RebalancePlanResponse | null>(null);
  const [planPositions, setPlanPositions] = useState<Record<string, number>>({});
  const [cashBalance, setCashBalance] = useState(100000);
  const [driftThreshold, setDriftThreshold] = useState(0.02);
  const [minTradeAmount, setMinTradeAmount] = useState(100);
  const [lotSize, setLotSize] = useState(100);
  const [regimeData, setRegimeData] = useState<RegimeAnalyzeResponse | null>(null);
  const [highVolCashRatio, setHighVolCashRatio] = useState(0.5);
  const [corrWindow, setCorrWindow] = useState<30 | 60 | 120 | 250>(120);
  const [corrRisk, setCorrRisk] = useState<CorrelationRiskResponse | null>(null);
  const [sensitivityResult, setSensitivityResult] = useState<SensitivityResponse | null>(null);
  const [sensitivityDimension, setSensitivityDimension] = useState<"freq" | "max_weight">("freq");
  const [sensitivityMetric, setSensitivityMetric] = useState<"sharpe" | "total_return" | "max_drawdown" | "robustness_score">("robustness_score");
  const [blResult, setBlResult] = useState<BlackLittermanResponse | null>(null);
  const [blViews, setBlViews] = useState<BLViewInput[]>([]);
  const [blKind, setBlKind] = useState<"absolute" | "relative">("absolute");
  const [blSymbol, setBlSymbol] = useState("");
  const [blOut, setBlOut] = useState("");
  const [blUnder, setBlUnder] = useState("");
  const [blReturn, setBlReturn] = useState(10);
  const [blConfidence, setBlConfidence] = useState(0.5);
  const [blPrior, setBlPrior] = useState<"equal_weight" | "inverse_vol" | "erc">("equal_weight");
  const [mcResult, setMcResult] = useState<MonteCarloResponse | null>(null);
  const [mcHorizon, setMcHorizon] = useState<60 | 120 | 252>(120);
  const [mcPaths, setMcPaths] = useState<200 | 500 | 1000>(500);
  const [mcMode, setMcMode] = useState<"bootstrap" | "normal">("bootstrap");
  const [arenaResult, setArenaResult] = useState<PortfolioCompareResponse | null>(null);
  const prefs = useUserPreferences();
  const { locked } = useGuestLock();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [presets, setPresets] = useState<SavedPreset[]>([]);
  const [presetName, setPresetName] = useState("");

  useEffect(() => {
    if (!prefs) return;
    const t = prefs.trading_defaults;
    setConfig((p) => ({
      ...p,
      fee_bps: t.fee_bps,
      slippage_bps: t.slippage_bps,
      max_weight: t.max_weight,
      lookback_days: t.lookback_days,
    }));
    setDriftThreshold(t.drift_threshold);
    setLotSize(t.lot_size);
  }, [prefs]);

  useEffect(() => {
    if (locked !== false) return;
    fetchSecurities({ limit: 200 })
      .then((r) => setSecurities(r.items ?? []))
      .catch(() => setSecurities([]));
    fetchWatchlists()
      .then((lists) => {
        const first = lists[0];
        if (first?.items) setWatchlist(first.items);
      })
      .catch(() => setWatchlist([]));
    try {
      const raw = window.localStorage?.getItem(STORAGE_KEY);
      if (raw) {
        const parsed = JSON.parse(raw);
        if (Array.isArray(parsed)) setPresets(parsed);
      }
    } catch {
      /* ignore */
    }
  }, [locked]);

  const payload = useCallback(
    (): PortfolioStudioPayload => ({
      symbols: config.symbols,
      rebalance_freq: config.rebalance_freq,
      allocation_method: config.allocation_method,
      lookback_days: config.lookback_days,
      max_weight: config.max_weight,
      fee_bps: config.fee_bps,
      slippage_bps: config.slippage_bps,
      start_date: config.start_date || undefined,
      end_date: config.end_date || undefined,
      custom_weights: config.allocation_method === "custom_weights" ? config.custom_weights : undefined,
      train_days: trainDays,
      test_days: testDays,
    }),
    [config, trainDays, testDays],
  );

  const planPayload = useCallback(
    (): RebalancePlanPayload => ({
      ...payload(),
      positions: Object.entries(planPositions).map(([symbol, shares]) => ({ symbol, shares })),
      cash_balance: cashBalance,
      drift_threshold: driftThreshold,
      min_trade_amount: minTradeAmount,
      lot_size: lotSize,
    }),
    [payload, planPositions, cashBalance, driftThreshold, minTradeAmount, lotSize],
  );

  const sensitivityPayload = useCallback(
    () => ({
      symbols: config.symbols,
      x_param: "lookback_days" as const,
      x_values: [20, 40, 60, 90],
      y_param: (sensitivityDimension === "freq" ? "rebalance_freq" : "max_weight") as
        | "rebalance_freq"
        | "max_weight",
      y_values: sensitivityDimension === "freq" ? ["monthly", "quarterly"] : [0.4, 0.6, 1.0],
    }),
    [config.symbols, sensitivityDimension],
  );

  const run = useCallback(
    async (
      targetTab: "backtest" | "walk-forward" | "stress" | "rebalance" | "regime" | "correlation" | "sensitivity" | "black_litterman" | "monte_carlo" | "arena" = tab,
    ) => {
      if (locked === true) return;
      if (config.symbols.length < 2 || config.symbols.length > 20) {
        setError("请选择 2~20 只标的");
        return;
      }
      setBusy(true);
      setError(null);
      try {
        const p = payload();
        if (targetTab === "backtest") {
          setBacktest(await postPortfolioBacktest(p));
        } else if (targetTab === "walk-forward") {
          setWalkForward(await postPortfolioWalkForward(p));
        } else if (targetTab === "rebalance") {
          setRebalancePlan(await postRebalancePlan(planPayload()));
        } else if (targetTab === "regime") {
          setRegimeData(await postRegimeAnalyze({ ...payload(), high_vol_cash_ratio: highVolCashRatio }));
        } else if (targetTab === "correlation") {
          setCorrRisk(
            await postCorrelationRisk({
              ...payload(),
              window: corrWindow,
              allocation_method: config.allocation_method === "custom_weights" ? "erc" : config.allocation_method,
            }),
          );
        } else if (targetTab === "sensitivity") {
          setSensitivityResult(await postSensitivity(sensitivityPayload()));
        } else if (targetTab === "black_litterman") {
          setBlResult(
            await postBlackLitterman({
              ...payload(),
              prior_method: blPrior,
              views: blViews,
            }),
          );
        } else if (targetTab === "monte_carlo") {
          setMcResult(
            await postPortfolioMonteCarlo({
              ...payload(),
              horizon_days: mcHorizon,
              num_paths: mcPaths,
              mode: mcMode,
              seed: 42,
            }),
          );
        } else if (targetTab === "arena") {
          setArenaResult(
            await postPortfolioCompare({
              ...payload(),
              strategies: [
                { name: "等权", allocation_method: "equal_weight" },
                { name: "逆波动", allocation_method: "inverse_vol" },
                { name: "最小方差", allocation_method: "min_variance" },
                { name: "风险平价", allocation_method: "erc" },
              ],
            }),
          );
        } else {
          const [stressRes, backtestRes] = await Promise.all([
            postPortfolioStressTest(p),
            backtest ? Promise.resolve(backtest) : postPortfolioBacktest(p),
          ]);
          setStress(stressRes);
          setBacktest(backtestRes);
        }
      } catch (err) {
        setError(errText(err));
      } finally {
        setBusy(false);
      }
    },
    [backtest, blPrior, blViews, config.allocation_method, config.symbols.length, corrWindow, highVolCashRatio, mcHorizon, mcMode, mcPaths, payload, planPayload, sensitivityPayload, tab],
  );

  useEffect(() => {
    if (tab === "correlation") void run("correlation");
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [corrWindow]);

  useEffect(() => {
    if (tab === "sensitivity") void run("sensitivity");
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [sensitivityDimension]);

  function toggleSymbol(id: number) {
    setConfig((prev) => ({
      ...prev,
      symbols: prev.symbols.includes(id)
        ? prev.symbols.filter((s) => s !== id)
        : prev.symbols.length < 20
          ? [...prev.symbols, id]
          : prev.symbols,
    }));
  }

  function importByTag(tag: string) {
    const norm = tag.trim();
    const matched = watchlist
      .filter((item) => (item.tags ?? []).some((t) => t.toLowerCase() === norm.toLowerCase()))
      .map((item) => item.security_id)
      .slice(0, 20);
    if (matched.length >= 2) setConfig((prev) => ({ ...prev, symbols: matched }));
    else setNotice(`标签「${tag}」匹配不足 2 只标的`);
  }

  function savePreset() {
    const name = presetName.trim() || `组合 ${presets.length + 1}`;
    const next = [...presets.filter((p) => p.name !== name), { name, config: { ...config } }].slice(-8);
    setPresets(next);
    setNotice(`已保存本地组合预设：${name}`);
    setPresetName("");
    try {
      window.localStorage?.setItem(STORAGE_KEY, JSON.stringify(next));
    } catch {
      /* ignore */
    }
  }

  function deletePreset(name: string) {
    const next = presets.filter((p) => p.name !== name);
    setPresets(next);
    try {
      window.localStorage?.setItem(STORAGE_KEY, JSON.stringify(next));
    } catch {
      /* ignore */
    }
  }

  async function onExport(type: "md" | "csv") {
    setError(null);
    try {
      if (type === "md") await exportPortfolioReportMd(payload());
      else await exportPortfolioRebalanceCsv(payload());
      setNotice(type === "md" ? "研究报告 .md 已下载" : "调仓台账 .csv 已下载");
    } catch (err) {
      setError(errText(err));
    }
  }


  return (
    <section
      data-testid="portfolio-studio-panel"
      className="mb-6 rounded-xl border border-slate-200 p-4 dark:border-white/10"
    >
      {locked === true && (
        <p data-testid="portfolio-guest-notice" className="mb-3 rounded-lg bg-amber-500/10 p-2 text-xs text-amber-700 dark:text-amber-300">
          <Link href="/login?next=/portfolio?view=studio" className="underline">登录以解锁</Link> 组合工作室与所有模拟/导出操作。
        </p>
      )}
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <h2 className="text-lg font-medium">组合工作室</h2>
        <span className="text-xs text-slate-500">多资产漂移再平衡 · 滚动样本外优化 · 纯研究模拟</span>
        {regimeData?.has_regime && (
          <span
            data-testid="portfolio-regime-badge"
            className="rounded-full border border-slate-200 px-2 py-0.5 text-[11px] text-slate-600 dark:border-white/10 dark:text-slate-300"
          >
            当前环境：{regimeLabel(regimeData.current_regime)}
          </span>
        )}
        <button
          type="button"
          data-testid="portfolio-studio-run"
          onClick={() => void run()}
          disabled={busy}
          className="ml-auto rounded bg-slate-900 px-3 py-1 text-xs text-white disabled:opacity-40 dark:bg-slate-100 dark:text-slate-900"
        >
          {busy ? "计算中…" : "运行分析"}
        </button>
      </div>

      <div className="mb-3" data-testid="portfolio-symbol-picker">
        <div className="mb-1 flex flex-wrap items-center gap-1.5 text-xs">
          <span className="text-slate-500">
            资产池（{config.symbols.length}/20）：
            {config.symbols.map((id) => securities.find((s) => s.security_id === id)?.code ?? id).join(" · ") || "未选择"}
          </span>
          <input
            data-testid="portfolio-tag-import"
            aria-label="按自选标签导入"
            placeholder="标签一键导入"
            className="w-28 rounded border border-slate-300 px-2 py-0.5 text-xs dark:border-white/10 dark:bg-white/[0.04]"
            onKeyDown={(e) => {
              if (e.key === "Enter") importByTag((e.target as HTMLInputElement).value);
            }}
          />
          <button
            type="button"
            data-testid="portfolio-import-watchlist"
            onClick={() => {
              const ids = watchlist.map((i) => i.security_id).slice(0, 20);
              if (ids.length >= 2) setConfig((prev) => ({ ...prev, symbols: ids }));
            }}
            className="rounded border border-slate-300 px-2 py-0.5 text-[11px] dark:border-white/10"
          >
            导入自选
          </button>
        </div>
        <div className="flex max-h-20 flex-wrap gap-1 overflow-y-auto">
          {securities
            .filter((s) => s.security_type === "stock")
            .slice(0, 40)
            .map((sec) => {
              const active = config.symbols.includes(sec.security_id);
              return (
                <button
                  key={sec.security_id}
                  type="button"
                  data-testid={`portfolio-symbol-${sec.security_id}`}
                  aria-pressed={active}
                  onClick={() => toggleSymbol(sec.security_id)}
                  className={`rounded-full border px-2 py-0.5 text-[11px] ${
                    active
                      ? "border-blue-400 bg-blue-50 text-blue-700 dark:border-blue-500/40 dark:bg-blue-500/10 dark:text-blue-300"
                      : "border-slate-200 text-slate-500 dark:border-white/10"
                  }`}
                >
                  {sec.code} {sec.name}
                </button>
              );
            })}
        </div>
      </div>


      <div className="mb-3 grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-6">
        <label className="text-xs">
          <span className="mb-1 block text-slate-500">再平衡频率</span>
          <select
            data-testid="portfolio-rebalance-freq"
            value={config.rebalance_freq}
            onChange={(e) => setConfig((p) => ({ ...p, rebalance_freq: e.target.value as Config["rebalance_freq"] }))}
            className="w-full rounded border border-slate-300 px-2 py-1 dark:border-white/10 dark:bg-white/[0.04]"
          >
            <option value="monthly">月度</option>
            <option value="weekly">周度</option>
            <option value="quarterly">季度</option>
            <option value="daily">每日</option>
            <option value="buy_and_hold">买入持有</option>
          </select>
        </label>
        <label className="text-xs">
          <span className="mb-1 block text-slate-500">权重优化方法</span>
          <select
            data-testid="portfolio-allocation-method"
            value={config.allocation_method}
            onChange={(e) => setConfig((p) => ({ ...p, allocation_method: e.target.value as Config["allocation_method"] }))}
            className="w-full rounded border border-slate-300 px-2 py-1 dark:border-white/10 dark:bg-white/[0.04]"
          >
            <option value="equal_weight">等权</option>
            <option value="inverse_vol">逆波动率</option>
            <option value="min_variance">最小方差</option>
            <option value="erc">风险平价 (ERC)</option>
            <option value="custom_weights">自定义</option>
          </select>
        </label>
        <label className="text-xs tabular-nums">
          <span className="mb-1 flex justify-between text-slate-500">
            <span>单资产上限</span>
            <span>{config.max_weight.toFixed(2)}</span>
          </span>
          <input
            type="range"
            data-testid="portfolio-max-weight"
            min={0.1}
            max={1}
            step={0.05}
            value={config.max_weight}
            onChange={(e) => setConfig((p) => ({ ...p, max_weight: Number(e.target.value) }))}
            className="w-full accent-blue-600"
          />
        </label>
        <label className="text-xs">
          <span className="mb-1 block text-slate-500">回看窗口(日)</span>
          <input
            type="number"
            data-testid="portfolio-lookback"
            min={2}
            max={500}
            value={config.lookback_days}
            onChange={(e) => setConfig((p) => ({ ...p, lookback_days: Number(e.target.value) }))}
            className="w-full rounded border border-slate-300 px-2 py-1 tabular-nums dark:border-white/10 dark:bg-white/[0.04]"
          />
        </label>
        <label className="text-xs">
          <span className="mb-1 block text-slate-500">手续费 / 滑点 (bps)</span>
          <span className="flex gap-1">
            <input
              type="number"
              data-testid="portfolio-fee-bps"
              min={0}
              max={500}
              value={config.fee_bps}
              onChange={(e) => setConfig((p) => ({ ...p, fee_bps: Number(e.target.value) }))}
              className="w-1/2 rounded border border-slate-300 px-1 py-1 tabular-nums dark:border-white/10 dark:bg-white/[0.04]"
            />
            <input
              type="number"
              data-testid="portfolio-slippage-bps"
              min={0}
              max={500}
              value={config.slippage_bps}
              onChange={(e) => setConfig((p) => ({ ...p, slippage_bps: Number(e.target.value) }))}
              className="w-1/2 rounded border border-slate-300 px-1 py-1 tabular-nums dark:border-white/10 dark:bg-white/[0.04]"
            />
          </span>
        </label>
        <label className="text-xs">
          <span className="mb-1 block text-slate-500">区间（可选）</span>
          <span className="flex gap-1">
            <input
              type="date"
              data-testid="portfolio-start-date"
              value={config.start_date}
              onChange={(e) => setConfig((p) => ({ ...p, start_date: e.target.value }))}
              className="w-1/2 rounded border border-slate-300 px-1 py-1 text-[10px] dark:border-white/10 dark:bg-white/[0.04]"
            />
            <input
              type="date"
              data-testid="portfolio-end-date"
              value={config.end_date}
              onChange={(e) => setConfig((p) => ({ ...p, end_date: e.target.value }))}
              className="w-1/2 rounded border border-slate-300 px-1 py-1 text-[10px] dark:border-white/10 dark:bg-white/[0.04]"
            />
          </span>
        </label>
      </div>

      {config.allocation_method === "custom_weights" && (
        <div className="mb-3 flex flex-wrap gap-2 text-xs">
          {config.symbols.map((id) => (
            <label key={id} className="tabular-nums">
              <span className="mr-1 text-slate-500">{id}:</span>
              <input
                type="number"
                min={0}
                step={0.1}
                value={config.custom_weights[String(id)] ?? 1}
                onChange={(e) =>
                  setConfig((p) => ({
                    ...p,
                    custom_weights: { ...p.custom_weights, [String(id)]: Number(e.target.value) },
                  }))
                }
                className="w-16 rounded border border-slate-300 px-1 py-0.5 dark:border-white/10 dark:bg-white/[0.04]"
              />
            </label>
          ))}
        </div>
      )}


      <div className="mb-3 flex gap-2" role="tablist" aria-label="组合工作室视图">
        {(
          [
            ["backtest", "回测与净值曲线", "portfolio-tab-backtest"],
            ["walk-forward", "滚动 Walk-Forward", "portfolio-tab-walk-forward"],
            ["stress", "压力测试与导出", "portfolio-tab-stress"],
            ["rebalance", "调仓计划", "portfolio-tab-rebalance"],
            ["regime", "市场状态", "portfolio-tab-regime"],
            ["correlation", "相关性与风险平价", "portfolio-tab-correlation"],
            ["sensitivity", "参数高原", "portfolio-tab-sensitivity"],
            ["black_litterman", "BL 观点融合", "portfolio-tab-black-litterman"],
            ["monte_carlo", "蒙特卡洛模拟", "portfolio-tab-monte-carlo"],
            ["arena", "对比擂台", "portfolio-tab-arena"],
          ] as const
        ).map(([key, label, testId]) => (
          <button
            key={key}
            type="button"
            role="tab"
            aria-selected={tab === key}
            data-testid={testId}
            onClick={() => {
              setTab(key);
              void run(key);
            }}
            className={`rounded px-3 py-1.5 text-xs ${
              tab === key
                ? "bg-slate-900 text-white dark:bg-slate-100 dark:text-slate-900"
                : "border border-slate-300 dark:border-white/10"
            }`}
          >
            {label}
          </button>
        ))}
      </div>

      {error && <p data-testid="portfolio-studio-error" className="mb-2 text-xs text-red-600 dark:text-red-400">{error}</p>}
      {notice && <p data-testid="portfolio-studio-notice" className="mb-2 text-xs text-emerald-600 dark:text-emerald-400">{notice}</p>}

      {tab === "backtest" && (
        <div data-testid="portfolio-backtest-view">
          {backtest ? (
            <>
              <div className="mb-3 grid grid-cols-2 gap-2 sm:grid-cols-4">
                {[
                  ["组合总收益", `${backtest.metrics.total_return_pct.toFixed(2)}%`, "portfolio-kpi-return"],
                  ["年化夏普", backtest.metrics.sharpe_ratio.toFixed(3), "portfolio-kpi-sharpe"],
                  ["最大回撤", `${backtest.metrics.max_drawdown_pct.toFixed(2)}%`, "portfolio-kpi-drawdown"],
                  ["总换手 / 成本", `${backtest.total_turnover.toFixed(2)} / ${backtest.total_cost_pct.toFixed(2)}%`, "portfolio-kpi-turnover"],
                ].map(([label, val, testId]) => (
                  <div key={testId} data-testid={testId} className="rounded-lg border border-slate-200 p-2 dark:border-white/10">
                    <div className="text-[11px] text-slate-500">{label}</div>
                    <div className="text-base font-semibold tabular-nums">{val}</div>
                  </div>
                ))}
              </div>
              <EquityChart
                curve={backtest.portfolio_curve}
                benchmark={backtest.benchmark_equal_weight_curve}
                visible={legend}
                onToggle={(i) => setLegend((p) => (i === 0 ? [!p[0], p[1]] : [p[0], !p[1]]))}
              />
              <DrawdownChart dates={backtest.dates} curve={backtest.portfolio_curve} />
            </>
          ) : (
            <p className="text-xs text-slate-500">请选择资产池并运行回测。</p>
          )}
        </div>
      )}


      {tab === "backtest" && backtest && (
        <>
          <div data-testid="portfolio-weights" className="mt-3">
            <p className="mb-1 text-xs text-slate-500">最新目标权重</p>
            {Object.entries(backtest.rebalance_events.at(-1)?.target_weights ?? {}).map(([sym, w]) => (
              <div key={sym} className="mb-1 flex items-center gap-2 text-xs tabular-nums">
                <span className="w-16 text-slate-500">{sym}</span>
                <div className="h-2 flex-1 overflow-hidden rounded bg-slate-100 dark:bg-white/[0.06]">
                  <div className="h-full rounded bg-blue-500/70" style={{ width: `${Math.max(0, Math.min(100, w * 100))}%` }} />
                </div>
                <span className="w-12 text-right">{(w * 100).toFixed(1)}%</span>
              </div>
            ))}
          </div>
          <div className="mt-3 overflow-x-auto">
            <table data-testid="portfolio-drawdowns-table" className="w-full text-xs tabular-nums">
              <thead className="text-slate-500">
                <tr><th className="px-2 py-1 text-left">Top 3 回撤区间</th><th className="px-2 py-1 text-right">峰值→谷值</th><th className="px-2 py-1 text-right">恢复日</th><th className="px-2 py-1 text-right">深度</th></tr>
              </thead>
              <tbody>
                {backtest.drawdowns.map((ep, i) => (
                  <tr key={i} className="border-t border-slate-100 dark:border-white/5">
                    <td className="px-2 py-1">{ep.start_date}</td>
                    <td className="px-2 py-1 text-right">{ep.trough_date}</td>
                    <td className="px-2 py-1 text-right">{ep.recovery_date ?? "未恢复"}</td>
                    <td className="px-2 py-1 text-right text-rose-600 dark:text-rose-400">{ep.depth_pct.toFixed(2)}%</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="mt-3 overflow-x-auto">
            <table data-testid="portfolio-rebalance-table" className="w-full text-xs tabular-nums">
              <thead className="text-slate-500">
                <tr><th className="px-2 py-1 text-left">调仓日期</th><th className="px-2 py-1 text-right">换手率</th><th className="px-2 py-1 text-right">成本%</th><th className="px-2 py-1 text-left">目标权重</th></tr>
              </thead>
              <tbody>
                {backtest.rebalance_events.slice(-12).reverse().map((ev) => (
                  <tr key={ev.date} className="border-t border-slate-100 dark:border-white/5">
                    <td className="px-2 py-1">{ev.date}</td>
                    <td className="px-2 py-1 text-right">{(ev.turnover * 100).toFixed(2)}%</td>
                    <td className="px-2 py-1 text-right">{ev.cost_pct.toFixed(3)}</td>
                    <td className="px-2 py-1 text-[11px] text-slate-500">
                      {Object.entries(ev.target_weights).map(([s, w]) => `${s}:${(w * 100).toFixed(0)}%`).join(" ")}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}



      {tab === "walk-forward" && (
        <div data-testid="portfolio-walk-forward-view">
          <div className="mb-3 flex flex-wrap gap-4 text-xs tabular-nums">
            <label className="flex items-center gap-2">
              <span className="text-slate-500">训练窗口 {trainDays} 日</span>
              <input
                type="range"
                data-testid="portfolio-train-days"
                min={30}
                max={500}
                step={10}
                value={trainDays}
                onChange={(e) => setTrainDays(Number(e.target.value))}
                className="w-32 accent-blue-600"
              />
            </label>
            <label className="flex items-center gap-2">
              <span className="text-slate-500">测试窗口 {testDays} 日</span>
              <input
                type="range"
                data-testid="portfolio-test-days"
                min={10}
                max={250}
                step={5}
                value={testDays}
                onChange={(e) => setTestDays(Number(e.target.value))}
                className="w-32 accent-blue-600"
              />
            </label>
          </div>
          {walkForward?.has_walk_forward ? (
            <>
              <div className="mb-3 grid grid-cols-2 gap-2 sm:grid-cols-3">
                <div data-testid="portfolio-wf-winrate" className="rounded-lg border border-slate-200 p-2 text-xs dark:border-white/10">
                  <span className="text-slate-500">跑赢等权胜率</span>
                  <div className="text-base font-semibold tabular-nums">
                    {((walkForward.stability.win_rate_vs_benchmark ?? 0) * 100).toFixed(1)}%
                  </div>
                </div>
                <div className="rounded-lg border border-slate-200 p-2 text-xs dark:border-white/10">
                  <span className="text-slate-500">平均折间换手</span>
                  <div className="text-base font-semibold tabular-nums">
                    {((walkForward.stability.avg_fold_turnover ?? 0) * 100).toFixed(2)}%
                  </div>
                </div>
                <div className="rounded-lg border border-slate-200 p-2 text-xs dark:border-white/10">
                  <span className="text-slate-500">样本外总收益</span>
                  <div className="text-base font-semibold tabular-nums">
                    {walkForward.oos_metrics.total_return_pct.toFixed(2)}%
                  </div>
                </div>
              </div>
              <EquityChart
                curve={walkForward.oos_curve}
                benchmark={walkForward.oos_benchmark_curve}
                visible={legend}
                onToggle={(i) => setLegend((p) => (i === 0 ? [!p[0], p[1]] : [p[0], !p[1]]))}
              />
              <div className="mt-3 overflow-x-auto">
                <table data-testid="portfolio-fold-table" className="w-full text-xs tabular-nums">
                  <thead className="text-slate-500">
                    <tr>
                      <th className="px-2 py-1 text-left">折</th>
                      <th className="px-2 py-1 text-left">测试区间</th>
                      <th className="px-2 py-1 text-right">样本外收益</th>
                      <th className="px-2 py-1 text-right">基准收益</th>
                      <th className="px-2 py-1 text-right">超额</th>
                      <th className="px-2 py-1 text-left">权重演化</th>
                    </tr>
                  </thead>
                  <tbody>
                    {walkForward.folds.map((f) => (
                      <tr key={f.fold_index} className="border-t border-slate-100 dark:border-white/5">
                        <td className="px-2 py-1">#{f.fold_index + 1}</td>
                        <td className="px-2 py-1">{f.test_range.start} ~ {f.test_range.end}</td>
                        <td className="px-2 py-1 text-right">{f.oos_return.toFixed(2)}%</td>
                        <td className="px-2 py-1 text-right">{f.benchmark_return.toFixed(2)}%</td>
                        <td className={`px-2 py-1 text-right ${f.excess_return >= 0 ? "text-emerald-600 dark:text-emerald-400" : "text-rose-600 dark:text-rose-400"}`}>
                          {f.excess_return >= 0 ? "+" : ""}{f.excess_return.toFixed(2)}%
                        </td>
                        <td className="px-2 py-1 text-[11px] text-slate-500">
                          {Object.entries(f.weights).map(([s, w]) => `${s}:${(w * 100).toFixed(0)}%`).join(" ")}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </>
          ) : (
            <p data-testid="portfolio-wf-empty" className="text-xs text-slate-500">
              {walkForward?.reason ?? "请选择资产池以执行 Walk-Forward 验证。"}
            </p>
          )}
        </div>
      )}


      {tab === "stress" && (
        <div data-testid="portfolio-stress-view">
          <div className="mb-3 grid grid-cols-2 gap-2 lg:grid-cols-4">
            {(stress?.scenarios ?? []).map((sc) => (
              <div
                key={sc.scenario}
                data-testid={`portfolio-stress-${sc.scenario}`}
                className="rounded-lg border border-slate-200 p-2 text-xs dark:border-white/10"
              >
                <div className="text-slate-500">{sc.label}</div>
                <div className="mt-1 text-base font-semibold tabular-nums text-rose-600 dark:text-rose-400">
                  {sc.estimated_return_pct !== null
                    ? `${sc.estimated_return_pct.toFixed(2)}%`
                    : `VaR95 ${(sc.spike_var_95_daily_pct ?? sc.var_95_daily_pct ?? 0).toFixed(2)}%`}
                </div>
                <div className="text-[11px] tabular-nums text-slate-500">
                  {sc.spike_annualized_vol_pct
                    ? `年化波动 ${sc.annualized_vol_pct?.toFixed(1)}% → ${sc.spike_annualized_vol_pct.toFixed(1)}%`
                    : sc.period?.start
                      ? `${sc.period.start} ~ ${sc.period.end}`
                      : "确定性情景"}
                </div>
              </div>
            ))}
          </div>
          {!stress && <p className="mb-3 text-xs text-slate-500">请选择资产池以运行压力测试。</p>}

          <div className="mb-3 flex flex-wrap items-center gap-2">
            <button
              type="button"
              data-testid="portfolio-export-md"
              onClick={() => void onExport("md")}
              className="rounded border border-slate-300 px-2.5 py-1 text-xs hover:bg-slate-100 dark:border-white/10 dark:hover:bg-white/[0.06]"
            >
              下载研究报告 .md
            </button>
            <button
              type="button"
              data-testid="portfolio-export-csv"
              onClick={() => void onExport("csv")}
              className="rounded border border-slate-300 px-2.5 py-1 text-xs hover:bg-slate-100 dark:border-white/10 dark:hover:bg-white/[0.06]"
            >
              下载调仓台账 .csv
            </button>
          </div>

          <div data-testid="portfolio-presets" className="flex flex-wrap items-center gap-1.5 text-xs">
            <input
              data-testid="portfolio-preset-name"
              value={presetName}
              onChange={(e) => setPresetName(e.target.value)}
              placeholder="本地组合预设名称"
              className="w-36 rounded border border-slate-300 px-2 py-1 dark:border-white/10 dark:bg-white/[0.04]"
            />
            <button
              type="button"
              data-testid="portfolio-preset-save"
              onClick={savePreset}
              className="rounded border border-slate-300 px-2 py-1 dark:border-white/10"
            >
              保存预设
            </button>
            {presets.map((p) => (
              <span key={p.name} className="inline-flex items-center gap-1 rounded-full border border-slate-200 px-2 py-0.5 dark:border-white/10">
                <button
                  type="button"
                  data-testid={`portfolio-preset-load-${p.name}`}
                  onClick={() => {
                    setConfig({ ...p.config });
                    setNotice(`已加载本地组合预设：${p.name}`);
                  }}
                >
                  {p.name}
                </button>
                <button
                  type="button"
                  aria-label={`删除 ${p.name}`}
                  data-testid={`portfolio-preset-delete-${p.name}`}
                  onClick={() => deletePreset(p.name)}
                  className="text-slate-400 hover:text-rose-500"
                >
                  ×
                </button>
              </span>
            ))}
          </div>
        </div>
      )}

      {tab === "rebalance" && (
        <div data-testid="portfolio-rebalance-view">
          <div className="mb-3 grid grid-cols-2 gap-2 sm:grid-cols-4">
            <label className="text-xs">
              <span className="mb-1 block text-slate-500">可用现金</span>
              <input
                type="number"
                data-testid="portfolio-cash-balance"
                min={0}
                value={cashBalance}
                onChange={(e) => setCashBalance(Number(e.target.value))}
                className="w-full rounded border border-slate-300 px-2 py-1 tabular-nums dark:border-white/10 dark:bg-white/[0.04]"
              />
            </label>
            <label className="text-xs">
              <span className="mb-1 block text-slate-500">偏离阈值</span>
              <input
                type="number"
                data-testid="portfolio-drift-threshold"
                min={0}
                max={1}
                step={0.01}
                value={driftThreshold}
                onChange={(e) => setDriftThreshold(Number(e.target.value))}
                className="w-full rounded border border-slate-300 px-2 py-1 tabular-nums dark:border-white/10 dark:bg-white/[0.04]"
              />
            </label>
            <label className="text-xs">
              <span className="mb-1 block text-slate-500">最小交易额</span>
              <input
                type="number"
                data-testid="portfolio-min-trade"
                min={0}
                value={minTradeAmount}
                onChange={(e) => setMinTradeAmount(Number(e.target.value))}
                className="w-full rounded border border-slate-300 px-2 py-1 tabular-nums dark:border-white/10 dark:bg-white/[0.04]"
              />
            </label>
            <label className="text-xs">
              <span className="mb-1 block text-slate-500">整手数</span>
              <input
                type="number"
                data-testid="portfolio-lot-size"
                min={1}
                value={lotSize}
                onChange={(e) => setLotSize(Number(e.target.value))}
                className="w-full rounded border border-slate-300 px-2 py-1 tabular-nums dark:border-white/10 dark:bg-white/[0.04]"
              />
            </label>
          </div>

          <div data-testid="portfolio-plan-positions" className="mb-3 flex flex-wrap gap-2 text-xs">
            <button
              type="button"
              data-testid="portfolio-fill-positions"
              onClick={() => {
                const next: Record<string, number> = {};
                config.symbols.forEach((id, idx) => {
                  next[String(id)] = idx === 0 ? 200 : 100;
                });
                setPlanPositions(next);
              }}
              className="rounded border border-slate-300 px-2 py-1 dark:border-white/10"
            >
              从资产池填充持仓
            </button>
            {config.symbols.map((id) => (
              <label key={id} className="tabular-nums">
                <span className="mr-1 text-slate-500">{id} 股数:</span>
                <input
                  type="number"
                  min={0}
                  data-testid={`portfolio-position-${id}`}
                  value={planPositions[String(id)] ?? 0}
                  onChange={(e) =>
                    setPlanPositions((p) => ({ ...p, [String(id)]: Number(e.target.value) }))
                  }
                  className="w-20 rounded border border-slate-300 px-1 py-0.5 dark:border-white/10 dark:bg-white/[0.04]"
                />
              </label>
            ))}
          </div>

          {rebalancePlan ? (
            <>
              <div data-testid="portfolio-plan-balance" className="mb-3">
                <p className="mb-1 text-xs text-slate-500 tabular-nums">
                  买入 {rebalancePlan.summary.total_buy_amount.toFixed(0)} · 卖出{" "}
                  {rebalancePlan.summary.total_sell_amount.toFixed(0)} · 预计费用{" "}
                  {rebalancePlan.summary.total_estimated_cost.toFixed(2)} · 预计剩余现金{" "}
                  {rebalancePlan.summary.projected_cash.toFixed(2)}
                </p>
                <div className="flex h-2 overflow-hidden rounded bg-slate-100 dark:bg-white/[0.06]">
                  <div
                    className="bg-emerald-500/60"
                    style={{
                      width: `${Math.min(100, rebalancePlan.summary.total_buy_amount / (rebalancePlan.summary.total_buy_amount + rebalancePlan.summary.total_sell_amount || 1) * 100)}%`,
                    }}
                  />
                  <div className="flex-1 bg-rose-500/50" />
                </div>
              </div>
              <div className="mb-3 overflow-x-auto">
                <table data-testid="portfolio-plan-table" className="w-full text-xs tabular-nums">
                  <thead className="text-slate-500">
                    <tr>
                      <th className="px-2 py-1 text-left">标的</th>
                      <th className="px-2 py-1 text-left">动作</th>
                      <th className="px-2 py-1 text-right">股数</th>
                      <th className="px-2 py-1 text-right">偏离</th>
                      <th className="px-2 py-1 text-right">预估金额</th>
                      <th className="px-2 py-1 text-right">费用</th>
                    </tr>
                  </thead>
                  <tbody>
                    {rebalancePlan.orders.map((o) => (
                      <tr key={o.symbol} className="border-t border-slate-100 dark:border-white/5">
                        <td className="px-2 py-1">{o.symbol}</td>
                        <td className="px-2 py-1">
                          <span
                            className={
                              o.side === "BUY"
                                ? "text-emerald-600 dark:text-emerald-400"
                                : o.side === "SELL"
                                  ? "text-rose-600 dark:text-rose-400"
                                  : "text-slate-400"
                            }
                          >
                            {o.side}
                          </span>
                        </td>
                        <td className="px-2 py-1 text-right">{o.trade_shares}</td>
                        <td className="px-2 py-1 text-right">{(o.drift_pct * 100).toFixed(2)}%</td>
                        <td className="px-2 py-1 text-right">{o.estimated_amount.toFixed(2)}</td>
                        <td className="px-2 py-1 text-right">{o.total_cost.toFixed(2)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <div className="mt-2 flex flex-wrap items-center gap-2">
                <button
                  type="button"
                  data-testid="portfolio-plan-export-csv"
                  onClick={() =>
                    void exportRebalancePlanCsv(planPayload())
                      .then(() => setNotice("调仓计划 CSV 已导出。"))
                      .catch((err) => setError(errText(err)))
                  }
                  className="rounded border border-slate-300 px-2.5 py-1 text-xs hover:bg-slate-100 dark:border-white/10 dark:hover:bg-white/[0.06]"
                >
                  导出调仓 CSV
                </button>
                <button
                  type="button"
                  data-testid="portfolio-push-rebalance"
                  onClick={() =>
                    void postNotificationDispatch({
                      kind: "rebalance",
                      channels: [],
                      symbols: config.symbols,
                      positions: Object.entries(planPositions).map(([symbol, shares]) => ({ symbol, shares })),
                    })
                      .then(() => setNotice("调仓计划已推送至已启用渠道。"))
                      .catch((err) => setError(errText(err)))
                  }
                  className="rounded border border-slate-300 px-2.5 py-1 text-xs hover:bg-slate-100 dark:border-white/10 dark:hover:bg-white/[0.06]"
                >
                  推送到…
                </button>
                <Link href="/diagnostics" className="text-[11px] text-slate-500 underline">
                  管理推送渠道
                </Link>
              </div>
            </>
          ) : (
            <p className="text-xs text-slate-500">填写持仓与参数后点击「运行分析」生成调仓计划。</p>
          )}
        </div>
      )}

      {tab === "regime" && (
        <div data-testid="portfolio-regime-view">
          <label className="mb-3 flex items-center gap-2 text-xs tabular-nums">
            <span className="text-slate-500">高波状态现金比例 {(highVolCashRatio * 100).toFixed(0)}%</span>
            <input
              type="range"
              data-testid="portfolio-high-vol-cash"
              min={0}
              max={0.9}
              step={0.1}
              value={highVolCashRatio}
              onChange={(e) => setHighVolCashRatio(Number(e.target.value))}
              className="w-40 accent-blue-600"
            />
          </label>
          <RegimeRibbon data={regimeData} />
        </div>
      )}

      {tab === "correlation" && (
        <div data-testid="portfolio-correlation-view">
          <div className="mb-3 flex flex-wrap items-center gap-2 text-xs">
            <span className="text-slate-500">相关窗口：</span>
            {([30, 60, 120, 250] as const).map((w) => (
              <button
                key={w}
                type="button"
                data-testid={`portfolio-corr-window-${w}`}
                aria-pressed={corrWindow === w}
                onClick={() => setCorrWindow(w)}
                className={`rounded-full border px-2.5 py-0.5 tabular-nums ${
                  corrWindow === w
                    ? "border-blue-400 bg-blue-50 text-blue-700 dark:border-blue-500/40 dark:bg-blue-500/10 dark:text-blue-300"
                    : "border-slate-200 text-slate-500 dark:border-white/10"
                }`}
              >
                {w} 日
              </button>
            ))}
          </div>
          {corrRisk ? (
            <>
              <div className="mb-2 text-[11px] tabular-nums text-slate-500">
                年化波动率 {corrRisk.portfolio_volatility.toFixed(2)}% · 分散化比率{" "}
                {corrRisk.diversification_ratio.toFixed(3)}
              </div>
              <div className="overflow-x-auto">
                <table data-testid="portfolio-correlation-matrix" className="w-full text-xs tabular-nums">
                  <thead className="text-slate-500">
                    <tr>
                      <th className="px-2 py-1 text-left">标的</th>
                      {corrRisk.symbols.map((s) => (
                        <th key={s} className="px-2 py-1 text-right">{s}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {corrRisk.correlation_matrix.map((row, i) => (
                      <tr key={corrRisk.symbols[i]} className="border-t border-slate-100 dark:border-white/5">
                        <td className="px-2 py-1 text-slate-500">{corrRisk.symbols[i]}</td>
                        {row.map((v, j) => (
                          <td
                            key={j}
                            className={`px-2 py-1 text-right ${
                              v >= 0.5
                                ? "bg-rose-500/10 text-rose-700 dark:text-rose-300"
                                : v <= -0.3
                                  ? "bg-blue-500/10 text-blue-700 dark:text-blue-300"
                                  : "bg-slate-500/5 text-slate-600 dark:text-slate-300"
                            }`}
                          >
                            {v.toFixed(2)}
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <div data-testid="portfolio-weight-vs-risk" className="mt-3">
                <p className="mb-1 text-xs text-slate-500">资金权重 vs 风险贡献占比</p>
                {corrRisk.risk_contributions.map((item) => (
                  <div key={item.symbol} className="mb-1.5 text-xs tabular-nums">
                    <div className="flex justify-between text-slate-500">
                      <span>{item.symbol}</span>
                      <span>
                        资金 {(item.weight * 100).toFixed(1)}% · 风险 {(item.rc_pct * 100).toFixed(1)}%
                      </span>
                    </div>
                    <div className="mt-0.5 flex h-2 gap-0.5">
                      <div className="rounded bg-blue-500/60" style={{ width: `${Math.max(0, Math.min(100, item.weight * 100))}%` }} />
                      <div className="rounded bg-emerald-500/60" style={{ width: `${Math.max(0, Math.min(100, item.rc_pct * 100))}%` }} />
                    </div>
                  </div>
                ))}
              </div>
            </>
          ) : (
            <p className="text-xs text-slate-500">请选择资产池后运行相关性风险分析。</p>
          )}
        </div>
      )}

      {tab === "sensitivity" && (
        <div data-testid="portfolio-sensitivity-view">
          <div className="mb-3 flex flex-wrap items-center gap-2 text-xs">
            <select
              data-testid="portfolio-sensitivity-dimension"
              aria-label="扫描维度"
              value={sensitivityDimension}
              onChange={(e) => setSensitivityDimension(e.target.value as "freq" | "max_weight")}
              className="rounded border border-slate-300 px-2 py-1 dark:border-white/10 dark:bg-white/[0.04]"
            >
              <option value="freq">回看窗口 × 调仓频率</option>
              <option value="max_weight">回看窗口 × 单资产上限</option>
            </select>
            <select
              data-testid="portfolio-sensitivity-metric"
              aria-label="热力指标"
              value={sensitivityMetric}
              onChange={(e) =>
                setSensitivityMetric(
                  e.target.value as "sharpe" | "total_return" | "max_drawdown" | "robustness_score",
                )
              }
              className="rounded border border-slate-300 px-2 py-1 dark:border-white/10 dark:bg-white/[0.04]"
            >
              <option value="robustness_score">稳健分</option>
              <option value="sharpe">夏普</option>
              <option value="total_return">总收益</option>
              <option value="max_drawdown">最大回撤</option>
            </select>
          </div>
          {sensitivityResult ? (
            <>
              <div className="mb-2 flex flex-wrap items-center gap-2 text-[11px] tabular-nums text-slate-500">
                <span>
                  最稳健高原中心：{String(sensitivityResult.most_robust_cell.x_value)} ×{" "}
                  {String(sensitivityResult.most_robust_cell.y_value)}（稳健分{" "}
                  {sensitivityResult.most_robust_cell.robustness_score.toFixed(3)}）
                </span>
                <span>
                  最高夏普：{String(sensitivityResult.best_cell.x_value)} ×{" "}
                  {String(sensitivityResult.best_cell.y_value)}（{sensitivityResult.best_cell.sharpe.toFixed(3)}）
                </span>
              </div>
              <div className="overflow-x-auto">
                <table data-testid="portfolio-sensitivity-matrix" className="w-full text-xs tabular-nums">
                  <thead className="text-slate-500">
                    <tr>
                      <th className="px-2 py-1 text-left">{sensitivityResult.x_param} \\ {sensitivityResult.y_param}</th>
                      {sensitivityResult.y_values.map((yv) => (
                        <th key={String(yv)} className="px-2 py-1 text-right">{String(yv)}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {sensitivityResult.x_values.map((xv, i) => (
                      <tr key={String(xv)} className="border-t border-slate-100 dark:border-white/5">
                        <td className="px-2 py-1 text-slate-500">{String(xv)}</td>
                        {sensitivityResult.y_values.map((yv, j) => {
                          const cell = sensitivityResult.cells.find(
                            (c) => String(c.x_value) === String(xv) && String(c.y_value) === String(yv),
                          );
                          const val = cell ? Number(cell[sensitivityMetric]) : 0;
                          const isRobust =
                            String(sensitivityResult.most_robust_cell.x_value) === String(xv) &&
                            String(sensitivityResult.most_robust_cell.y_value) === String(yv);
                          const isBest =
                            String(sensitivityResult.best_cell.x_value) === String(xv) &&
                            String(sensitivityResult.best_cell.y_value) === String(yv);
                          return (
                            <td
                              key={String(yv)}
                              className={`px-2 py-1 text-right ${
                                isRobust
                                  ? "bg-emerald-500/20 font-semibold text-emerald-700 dark:text-emerald-300"
                                  : isBest
                                    ? "bg-blue-500/15 text-blue-700 dark:text-blue-300"
                                    : "bg-slate-500/[0.04]"
                              }`}
                            >
                              {val.toFixed(3)}
                              {isRobust ? " ★" : isBest ? " ▲" : ""}
                            </td>
                          );
                        })}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <button
                type="button"
                data-testid="portfolio-sensitivity-export"
                onClick={() =>
                  void exportSensitivityCsv(sensitivityPayload())
                    .then(() => setNotice("参数网格 CSV 已导出。"))
                    .catch((err) => setError(errText(err)))
                }
                className="mt-2 rounded border border-slate-300 px-2.5 py-1 text-xs hover:bg-slate-100 dark:border-white/10 dark:hover:bg-white/[0.06]"
              >
                导出网格 CSV
              </button>
            </>
          ) : (
            <p className="text-xs text-slate-500">请选择资产池后扫描参数高原。</p>
          )}
        </div>
      )}

      {tab === "black_litterman" && (
        <div data-testid="portfolio-bl-view">
          <div className="mb-3 flex flex-wrap items-center gap-2 text-xs">
            <select
              data-testid="bl-prior-method"
              aria-label="先验权重方法"
              value={blPrior}
              onChange={(e) => setBlPrior(e.target.value as "equal_weight" | "inverse_vol" | "erc")}
              className="rounded border border-slate-300 px-2 py-1 dark:border-white/10 dark:bg-white/[0.04]"
            >
              <option value="equal_weight">等权先验</option>
              <option value="inverse_vol">逆波动率先验</option>
              <option value="erc">风险平价先验</option>
            </select>
            <span className="text-slate-500 tabular-nums">已添加观点 {blViews.length}/10</span>
          </div>

          <div className="mb-3 rounded-lg border border-slate-200 p-2 text-xs dark:border-white/10">
            <div className="mb-2 flex flex-wrap items-center gap-2">
              <select
                data-testid="bl-view-kind"
                aria-label="观点类型"
                value={blKind}
                onChange={(e) => setBlKind(e.target.value as "absolute" | "relative")}
                className="rounded border border-slate-300 px-2 py-1 dark:border-white/10 dark:bg-white/[0.04]"
              >
                <option value="absolute">绝对观点</option>
                <option value="relative">相对观点</option>
              </select>
              {blKind === "absolute" ? (
                <select
                  data-testid="bl-view-symbol"
                  aria-label="观点标的"
                  value={blSymbol}
                  onChange={(e) => setBlSymbol(e.target.value)}
                  className="rounded border border-slate-300 px-2 py-1 dark:border-white/10 dark:bg-white/[0.04]"
                >
                  <option value="">选择标的</option>
                  {config.symbols.map((id) => (
                    <option key={id} value={String(id)}>{String(id)}</option>
                  ))}
                </select>
              ) : (
                <>
                  <select
                    data-testid="bl-view-outperform"
                    aria-label="跑赢标的"
                    value={blOut}
                    onChange={(e) => setBlOut(e.target.value)}
                    className="rounded border border-slate-300 px-2 py-1 dark:border-white/10 dark:bg-white/[0.04]"
                  >
                    <option value="">跑赢标的</option>
                    {config.symbols.map((id) => (
                      <option key={id} value={String(id)}>{String(id)}</option>
                    ))}
                  </select>
                  <select
                    data-testid="bl-view-underperform"
                    aria-label="跑输标的"
                    value={blUnder}
                    onChange={(e) => setBlUnder(e.target.value)}
                    className="rounded border border-slate-300 px-2 py-1 dark:border-white/10 dark:bg-white/[0.04]"
                  >
                    <option value="">跑输标的</option>
                    {config.symbols.map((id) => (
                      <option key={id} value={String(id)}>{String(id)}</option>
                    ))}
                  </select>
                </>
              )}
              <label className="tabular-nums">
                预期 {blKind === "relative" ? "差值" : "收益"}{" "}
                <input
                  type="number"
                  data-testid="bl-view-return"
                  value={blReturn}
                  onChange={(e) => setBlReturn(Number(e.target.value))}
                  className="w-16 rounded border border-slate-300 px-1 py-0.5 dark:border-white/10 dark:bg-white/[0.04]"
                />
                %
              </label>
              <label className="tabular-nums">
                置信度 {(blConfidence * 100).toFixed(0)}%
                <input
                  type="range"
                  data-testid="bl-view-confidence"
                  min={0.05}
                  max={0.99}
                  step={0.05}
                  value={blConfidence}
                  onChange={(e) => setBlConfidence(Number(e.target.value))}
                  className="ml-1 w-24 accent-blue-600"
                />
              </label>
              <button type="button" data-testid="bl-view-add" onClick={() => {
                if (blKind === "absolute" && blSymbol) {
                  setBlViews((v) => [...v, { kind: "absolute", symbol: blSymbol, expected_return: blReturn, confidence: blConfidence }]);
                } else if (blKind === "relative" && blOut && blUnder && blOut !== blUnder) {
                  setBlViews((v) => [...v, { kind: "relative", outperform: blOut, underperform: blUnder, expected_return: blReturn, confidence: blConfidence }]);
                }
              }} className="rounded border border-slate-300 px-2 py-0.5 dark:border-white/10">添加观点</button>
              <button type="button" data-testid="bl-view-clear" onClick={() => setBlViews([])} className="rounded border border-slate-300 px-2 py-0.5 text-slate-500 dark:border-white/10">清空</button>
            </div>
            {blViews.length > 0 && (
              <ul data-testid="bl-view-list" className="space-y-0.5 text-[11px] tabular-nums text-slate-500">
                {blViews.map((v, idx) => (
                  <li key={idx}>
                    {v.kind === "absolute" ? `绝对 ${v.symbol}` : `相对 ${v.outperform} > ${v.underperform}`}：{v.expected_return.toFixed(1)}%（置信度 {(v.confidence * 100).toFixed(0)}%）
                  </li>
                ))}
              </ul>
            )}
          </div>


          {blResult ? (
            <div data-testid="portfolio-bl-result">
              <p className="mb-2 text-[11px] tabular-nums text-slate-500">
                后验预期收益 {blResult.expected_return.toFixed(2)}% · 预期波动率 {blResult.expected_volatility.toFixed(2)}%
              </p>
              <table className="w-full text-xs tabular-nums">
                <thead className="text-slate-500">
                  <tr>
                    <th className="px-2 py-1 text-left">标的</th>
                    <th className="px-2 py-1 text-right">先验均衡</th>
                    <th className="px-2 py-1 text-right">BL 后验</th>
                    <th className="px-2 py-1 text-right">权重变化</th>
                  </tr>
                </thead>
                <tbody>
                  {blResult.symbols.map((s) => (
                    <tr key={s} className="border-t border-slate-100 dark:border-white/5">
                      <td className="px-2 py-1">{s}</td>
                      <td className="px-2 py-1 text-right">{blResult.implied_returns[s]?.toFixed(2)}%</td>
                      <td className="px-2 py-1 text-right">{blResult.posterior_returns[s]?.toFixed(2)}%</td>
                      <td
                        className={`px-2 py-1 text-right ${
                          (blResult.weight_deltas[s] ?? 0) > 0
                            ? "text-emerald-600 dark:text-emerald-400"
                            : (blResult.weight_deltas[s] ?? 0) < 0
                              ? "text-rose-600 dark:text-rose-400"
                              : "text-slate-400"
                        }`}
                      >
                        {((blResult.weight_deltas[s] ?? 0) * 100 >= 0 ? "+" : "")}
                        {((blResult.weight_deltas[s] ?? 0) * 100).toFixed(1)}%
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <p className="text-xs text-slate-500">添加观点并点击「运行分析」查看先验均衡 vs BL 后验。</p>
          )}
        </div>
      )}


      {tab === "monte_carlo" && (
        <div data-testid="portfolio-monte-carlo-view">
          <div className="mb-3 flex flex-wrap items-center gap-2 text-xs">
            <select
              data-testid="mc-horizon"
              aria-label="预测天数"
              value={mcHorizon}
              onChange={(e) => setMcHorizon(Number(e.target.value) as 60 | 120 | 252)}
              className="rounded border border-slate-300 px-2 py-1 tabular-nums dark:border-white/10 dark:bg-white/[0.04]"
            >
              <option value={60}>60 日</option>
              <option value={120}>120 日</option>
              <option value={252}>252 日</option>
            </select>
            <select
              data-testid="mc-paths"
              aria-label="模拟路径数"
              value={mcPaths}
              onChange={(e) => setMcPaths(Number(e.target.value) as 200 | 500 | 1000)}
              className="rounded border border-slate-300 px-2 py-1 tabular-nums dark:border-white/10 dark:bg-white/[0.04]"
            >
              <option value={200}>200 路径</option>
              <option value={500}>500 路径</option>
              <option value={1000}>1000 路径</option>
            </select>
            <select
              data-testid="mc-mode"
              aria-label="采样模式"
              value={mcMode}
              onChange={(e) => setMcMode(e.target.value as "bootstrap" | "normal")}
              className="rounded border border-slate-300 px-2 py-1 dark:border-white/10 dark:bg-white/[0.04]"
            >
              <option value="bootstrap">Bootstrap（保留肥尾）</option>
              <option value="normal">正态参数模拟</option>
            </select>
            <span className="text-[11px] text-slate-500 tabular-nums">seed=42 可复现</span>
          </div>
          {mcResult ? (
            <>
              <MonteCarloFanChart data={mcResult} />
              <div data-testid="mc-tail-cards" className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-4">
                {[
                  { label: "期末亏损概率", value: `${(mcResult.prob_loss * 100).toFixed(1)}%` },
                  { label: "回撤超 10%", value: `${(mcResult.prob_drawdown_10 * 100).toFixed(1)}%` },
                  { label: "回撤超 20%", value: `${(mcResult.prob_drawdown_20 * 100).toFixed(1)}%` },
                  { label: "95% VaR / CVaR", value: `${mcResult.var_95.toFixed(1)}% / ${mcResult.cvar_95.toFixed(1)}%` },
                ].map((card) => (
                  <div key={card.label} className="rounded-lg border border-slate-200 p-2 text-xs dark:border-white/10">
                    <span className="block text-[10px] text-slate-500">{card.label}</span>
                    <span className="block font-medium tabular-nums">{card.value}</span>
                  </div>
                ))}
              </div>
            </>
          ) : (
            <p className="text-xs text-slate-500">选择参数后点击「运行分析」生成置信锥与尾部风险。</p>
          )}
        </div>
      )}
      {tab === "arena" && (
        <div data-testid="portfolio-arena-view">
          {arenaResult ? (
            <PortfolioArenaChart data={arenaResult} />
          ) : (
            <p className="text-xs text-slate-500">点击「运行分析」一键同屏对比等权 / 逆波动 / 最小方差 / 风险平价。</p>
          )}
        </div>
      )}
    </section>
  );
}

