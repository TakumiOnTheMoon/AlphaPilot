"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import {
  ApiError,
  postCorrelationRisk,
  postDigestPreview,
  postNotificationDispatch,
  postRebalancePlan,
  postRegimeAnalyze,
  type CorrelationRiskResponse,
  type DigestPreviewData,
  type RegimeAnalyzeResponse,
  type RebalancePlanResponse,
} from "@/lib/api";
import { regimeLabel } from "@/components/RegimeRibbon";
import LiquidStepper, { type LiquidStep } from "@/components/LiquidStepper";
import RollingNumber from "@/components/RollingNumber";
import SplitFlapValue from "@/components/SplitFlapValue";
import useUserPreferences from "@/hooks/useUserPreferences";
import useGuestLock from "@/hooks/useGuestLock";
import { DURATIONS_MS } from "@/lib/motion";

const PRESET_KEY = "alphapilot.portfolio_studio.presets";
const DEEP_LINK_CLASS = "text-[11px] text-slate-500 underline hover:text-slate-700 dark:hover:text-slate-300";
const CARD_CLASS = "rounded-xl border border-slate-200 p-4 dark:border-white/10";
const COCKPIT_STEPS: Array<{ key: "regime" | "plan" | "risk" | "digest"; label: string }> = [
  { key: "regime", label: "市场环境分析" },
  { key: "plan", label: "调仓计划计算" },
  { key: "risk", label: "风险集中度评估" },
  { key: "digest", label: "巡检摘要汇总" },
];

interface PresetInfo {
  name: string;
  symbols: number[];
  allocation_method?: "equal_weight" | "inverse_vol" | "min_variance" | "custom_weights" | "erc";
}

function readLatestPreset(): PresetInfo | null {
  try {
    const raw = window.localStorage?.getItem(PRESET_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw);
    if (!Array.isArray(parsed)) return null;
    for (let i = parsed.length - 1; i >= 0; i -= 1) {
      const item = parsed[i];
      const cfg = item?.config;
      if (Array.isArray(cfg?.symbols) && cfg.symbols.length >= 2) {
        return {
          name: String(item.name ?? `组合 ${i + 1}`),
          symbols: cfg.symbols.map((v: unknown) => Number(v)).filter((n: number) => Number.isInteger(n) && n > 0),
          allocation_method: cfg.allocation_method,
        };
      }
    }
  } catch {
    // Ignore malformed localStorage.
  }
  return null;
}

function errText(err: unknown): string {
  return err instanceof ApiError ? `${err.code}: ${err.message}` : "接口暂不可用";
}

/** U16 (Today Cockpit): zero-backend-change frontend aggregation of F13/F19/F21/F22/F23. */
export default function TodayCockpit() {
  const [preset, setPreset] = useState<PresetInfo | null>(null);
  const [regime, setRegime] = useState<RegimeAnalyzeResponse | null>(null);
  const [plan, setPlan] = useState<RebalancePlanResponse | null>(null);
  const [risk, setRisk] = useState<CorrelationRiskResponse | null>(null);
  const [digest, setDigest] = useState<DigestPreviewData | null>(null);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [loading, setLoading] = useState(true);
  const [stepStates, setStepStates] = useState<Record<string, LiquidStep["state"]>>({});
  const [loadElapsedMs, setLoadElapsedMs] = useState<number | null>(null);
  const loadStartedRef = useRef<number>(0);
  const [pushNotice, setPushNotice] = useState<string | null>(null);
  const [pushError, setPushError] = useState<string | null>(null);
  const [pushed, setPushed] = useState(false);
  const pushTimer = useRef<number | null>(null);
  const prefs = useUserPreferences();
  const { locked } = useGuestLock();

  useEffect(() => () => {
    if (pushTimer.current !== null) window.clearTimeout(pushTimer.current);
  }, []);

  const load = useCallback(async () => {
    if (locked === true || locked === null) return;
    setLoading(true);
    loadStartedRef.current = Date.now();
    setStepStates({ regime: "active", plan: "pending", risk: "pending", digest: "pending" });
    const latest = readLatestPreset();
    setPreset(latest);
    const syms = latest?.symbols ?? [];
    const nextErrors: Record<string, string> = {};
    const safeMethod = latest?.allocation_method && latest.allocation_method !== "custom_weights" ? latest.allocation_method : "equal_weight";
    const runTask = async <T,>(key: string, promise: Promise<T>) => {
      try {
        const value = await promise;
        setStepStates((prev) => ({ ...prev, [key]: "done" }));
        return { status: "fulfilled" as const, value };
      } catch (reason) {
        setStepStates((prev) => ({ ...prev, [key]: "done" }));
        return { status: "rejected" as const, reason };
      }
    };
    const [regimeRes, planRes, riskRes, digestRes] = await Promise.all([
      runTask("regime", syms.length >= 2 ? postRegimeAnalyze({ symbols: syms }) : Promise.resolve(null)),
      runTask(
        "plan",
        syms.length >= 2
          ? postRebalancePlan({
              symbols: syms,
              positions: [],
              cash_balance: prefs?.trading_defaults.initial_capital ?? 100000,
              allocation_method: safeMethod,
              drift_threshold: prefs?.trading_defaults.drift_threshold ?? 0.02,
              lot_size: prefs?.trading_defaults.lot_size ?? 100,
            })
          : Promise.resolve(null),
      ),
      runTask(
        "risk",
        syms.length >= 2 ? postCorrelationRisk({ symbols: syms, window: 120, allocation_method: "erc" }) : Promise.resolve(null),
      ),
      runTask("digest", postDigestPreview({})),
    ]);
    if (regimeRes.status === "fulfilled") setRegime(regimeRes.value);
    else nextErrors.regime = errText(regimeRes.reason);
    if (planRes.status === "fulfilled") setPlan(planRes.value);
    else nextErrors.plan = errText(planRes.reason);
    if (riskRes.status === "fulfilled") setRisk(riskRes.value);
    else nextErrors.risk = errText(riskRes.reason);
    if (digestRes.status === "fulfilled") setDigest(digestRes.value);
    else nextErrors.digest = errText(digestRes.reason);
    setErrors(nextErrors);
    setLoadElapsedMs(Date.now() - loadStartedRef.current);
    setLoading(false);
  }, [locked, prefs]);

  useEffect(() => {
    void load();
  }, [load]);

  async function onPushDigest() {
    if (!digest) return;
    setPushError(null);
    try {
      await postNotificationDispatch({
        kind: "custom",
        channels: [],
        title: "AlphaPilot 今日巡检摘要",
        markdown_body: digest.markdown_summary,
      });
      setPushNotice("已推送至已启用渠道");
      setPushed(true);
      if (pushTimer.current !== null) window.clearTimeout(pushTimer.current);
      pushTimer.current = window.setTimeout(() => setPushed(false), DURATIONS_MS.success);
    } catch (err) {
      setPushError(errText(err));
    }
  }

  const regimeDays = regime?.segments?.length ? regime.segments[regime.segments.length - 1].days : null;
  const buyCount = plan?.orders.filter((o) => o.side === "BUY").length ?? 0;
  const sellCount = plan?.orders.filter((o) => o.side === "SELL").length ?? 0;
  const rankRisk = [...(risk?.risk_contributions ?? [])].sort((a, b) => b.rc_pct - a.rc_pct).slice(0, 4);
  const resonanceTop = (digest?.resonance ?? [])
    .filter((r) => Number(r.long_count) >= 3)
    .sort((a, b) => Number(b.long_count) - Number(a.long_count))
    .slice(0, 5);
  const changesTop = [...(digest?.snapshot_changes ?? [])].sort((a, b) => Number(b.score) - Number(a.score)).slice(0, 3);

  return (
    <div data-testid="today-cockpit" className="mx-auto max-w-[1400px] space-y-4 p-4 sm:p-6 lg:p-7">
      <div className="flex flex-wrap items-center gap-3">
        <h1 className="text-xl font-semibold">今日驾驶舱</h1>
        <span className="text-xs text-slate-500">本地 API 聚合 · 纯研究辅助 · 不构成投资建议</span>
      </div>
      {locked === true && (
        <p data-testid="today-guest-notice" className="rounded-lg border border-amber-300/40 bg-amber-500/10 p-3 text-xs text-amber-700 dark:text-amber-300">
          当前为游客模式，请 <Link href="/login?next=/today" className="underline">登录以解锁</Link> 今日驾驶舱（市场环境、调仓计划、风险与巡检摘要）。
        </p>
      )}
      {locked !== true && (loading || loadElapsedMs !== null) && (
        <LiquidStepper
          status={loading ? "running" : "done"}
          label="正在汇总今日驾驶舱…"
          steps={COCKPIT_STEPS.map((step) => ({ ...step, state: stepStates[step.key] ?? "pending" }))}
          elapsedMs={loadElapsedMs ?? undefined}
          data-testid="today-thinking-pill"
        />
      )}

      {/* F21: top market regime badge + duration */}
      <section data-testid="today-regime-card" className={`${CARD_CLASS} ap-reveal flex flex-wrap items-center gap-3`} style={{ "--ap-reveal-index": 0 } as React.CSSProperties}>
        <div className="flex items-center gap-2">
          <span className="text-xs text-slate-500">市场环境</span>
          <span data-testid="today-regime-badge" className="rounded-full bg-emerald-500/15 px-2.5 py-0.5 text-xs text-emerald-700 dark:text-emerald-300">
            {errors.regime ? "暂无数据" : regimeLabel(regime?.current_regime)}
          </span>
          <span data-testid="today-regime-days" className="text-xs tabular-nums text-slate-500">
            {regimeDays !== null ? <>持续 <SplitFlapValue value={regimeDays} /> 个交易日</> : "—"}
          </span>
        </div>
        {errors.regime && <span className="text-[11px] text-amber-600">局部降级：{errors.regime}</span>}
        <Link href="/portfolio?view=studio" data-testid="today-regime-link" className={`${DEEP_LINK_CLASS} ml-auto`}>组合工作室 →</Link>
      </section>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        {/* F19: left main card — drift alerts & BUY/SELL counts */}
        <section data-testid="today-rebalance-card" className={`${CARD_CLASS} ap-reveal`} style={{ "--ap-reveal-index": 1 } as React.CSSProperties}>
          <div className="mb-3 flex items-center gap-2">
            <h2 className="text-sm font-medium">偏离预警 &amp; 今日调仓</h2>
            <Link href="/portfolio?view=studio" data-testid="today-rebalance-link" className={`${DEEP_LINK_CLASS} ml-auto`}>调仓计划 →</Link>
          </div>
          {!preset ? (
            <p data-testid="today-rebalance-empty" className="text-xs text-slate-500">
              尚未保存组合预设。前往 <Link href="/portfolio?view=studio" className="underline">组合工作室</Link> 选择资产池并保存预设后，即可查看今日偏离与买卖笔数。
            </p>
          ) : errors.plan ? (
            <p className="text-xs text-amber-600">局部降级：{errors.plan}</p>
          ) : plan ? (
            <div className="space-y-2 text-xs tabular-nums">
              <p className="text-slate-500">预设：{preset.name}（{preset.symbols.length} 只标的）</p>
              <div className="flex flex-wrap gap-3">
                <span className="rounded bg-emerald-500/10 px-2 py-1 text-emerald-700 dark:text-emerald-300">BUY <RollingNumber value={buyCount} /> 笔</span>
                <span className="rounded bg-rose-500/10 px-2 py-1 text-rose-700 dark:text-rose-300">SELL <RollingNumber value={sellCount} /> 笔</span>
                <span className="text-slate-500">预计费用 <SplitFlapValue value={plan.summary.total_estimated_cost.toFixed(2)} /></span>
              </div>
              <p className="text-slate-500">总换手率 <RollingNumber value={(plan.summary.total_turnover * 100).toFixed(2)} />% · 预计剩余现金 {plan.summary.projected_cash.toFixed(2)}</p>
            </div>
          ) : <p className="text-xs text-slate-500">{loading ? "计算中…" : "暂无调仓计划"}</p>}
        </section>

        {/* F22: right main card — risk concentration Top 4 + diversification ratio */}
        <section data-testid="today-risk-card" className={`${CARD_CLASS} ap-reveal`} style={{ "--ap-reveal-index": 2 } as React.CSSProperties}>
          <div className="mb-3 flex items-center gap-2">
            <h2 className="text-sm font-medium">风险集中度 Top 4</h2>
            <Link href="/portfolio?view=studio" data-testid="today-risk-link" className={`${DEEP_LINK_CLASS} ml-auto`}>风险平价 →</Link>
          </div>
          {errors.risk ? (
            <p className="text-xs text-amber-600">局部降级：{errors.risk}</p>
          ) : risk ? (
            <div className="space-y-2 text-xs tabular-nums">
              <p className="text-slate-500">分散化比率 <RollingNumber value={risk.diversification_ratio.toFixed(3)} /> · 年化波动率 <RollingNumber value={risk.portfolio_volatility.toFixed(2)} />%</p>
              {rankRisk.map((item) => (
                <div key={item.symbol} className="flex items-center gap-2">
                  <span className="w-16 shrink-0 text-slate-500">{item.symbol}</span>
                  <div className="flex-1 space-y-0.5">
                    <div className="h-1.5 rounded bg-blue-500/50" style={{ width: `${Math.min(100, item.weight * 100)}%` }} />
                    <div className="h-1.5 rounded bg-emerald-500/50" style={{ width: `${Math.min(100, item.rc_pct * 100)}%` }} />
                  </div>
                  <span className="w-28 text-right text-slate-600 dark:text-slate-300">
                    {(item.weight * 100).toFixed(1)}% / {(item.rc_pct * 100).toFixed(1)}%
                  </span>
                </div>
              ))}
            </div>
          ) : <p className="text-xs text-slate-500">{loading ? "计算中…" : "暂无风险贡献数据"}</p>}
        </section>
      </div>

      {/* F13 + F23: bottom wide digest card */}
      <section data-testid="today-digest-card" className={`${CARD_CLASS} ap-reveal`} style={{ "--ap-reveal-index": 3 } as React.CSSProperties}>
        <div className="mb-3 flex flex-wrap items-center gap-2">
          <h2 className="text-sm font-medium">今日巡检摘要</h2>
          <Link href="/screener" data-testid="today-screener-link" className={DEEP_LINK_CLASS}>多因子选股 →</Link>
          <Link href="/diagnostics" data-testid="today-diagnostics-link" className={DEEP_LINK_CLASS}>推送中心 →</Link>
          <button
            type="button"
            data-testid="today-push-digest"
            data-pushed={pushed ? "true" : "false"}
            disabled={!digest}
            onClick={() => void onPushDigest()}
            className="ap-press ml-auto rounded border border-slate-300 px-2.5 py-1 text-xs disabled:opacity-40 dark:border-white/10"
          >
            {pushed ? (
              <span className="ap-pop inline-flex items-center gap-1" data-testid="today-push-done">
                <svg aria-hidden="true" viewBox="0 0 16 16" className="h-3 w-3" fill="none" stroke="currentColor" strokeWidth="2">
                  <path d="m3 8 3.5 3.5L13 5" />
                </svg>
                已推送
              </span>
            ) : (
              "一键推送"
            )}
          </button>
        </div>
        {errors.digest ? (
          <p className="text-xs text-amber-600">局部降级：{errors.digest}</p>
        ) : digest ? (
          <div className="grid grid-cols-1 gap-4 text-xs tabular-nums md:grid-cols-2">
            <div data-testid="today-resonance">
              <p className="mb-1 text-slate-500">多头共振 ≥3 · Top 5</p>
              {resonanceTop.length === 0 ? (
                <p className="text-slate-500">暂无共振标的</p>
              ) : (
                <ul className="space-y-1">
                  {resonanceTop.map((r) => (
                    <li key={r.symbol} className="flex justify-between rounded bg-slate-50 px-2 py-1 dark:bg-white/[0.03]">
                      <span>{r.symbol}</span>
                      <span className="text-emerald-600 dark:text-emerald-400">{r.long_count}/5</span>
                    </li>
                  ))}
                </ul>
              )}
            </div>
            <div data-testid="today-snapshot-changes">
              <p className="mb-1 text-slate-500">快照变化 Top 3</p>
              {changesTop.length === 0 ? (
                <p className="text-slate-500">暂无快照变化</p>
              ) : (
                <ul className="space-y-1">
                  {changesTop.map((c) => (
                    <li key={c.symbol} className="flex justify-between rounded bg-slate-50 px-2 py-1 dark:bg-white/[0.03]">
                      <span>{c.symbol}</span>
                      <span>{Number(c.score).toFixed(4)}</span>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </div>
        ) : <p className="text-xs text-slate-500">{loading ? "加载中…" : "暂无巡检摘要"}</p>}
        {pushNotice && <p className="mt-2 text-xs text-emerald-600">{pushNotice}</p>}
        {pushError && <p className="mt-2 text-xs text-red-600">{pushError}</p>}
      </section>
    </div>
  );
}

