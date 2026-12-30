"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import FactorLabPanel from "@/components/FactorLabPanel";
import FactorRadarChart, { type RadarAxis } from "@/components/FactorRadarChart";
import LeaderboardFlip from "@/components/LeaderboardFlip";
import LiquidStepper from "@/components/LiquidStepper";
import { EmptyState, ErrorState, QualityBadge } from "@/components/StateViews";
import {
  ApiError,
  FACTOR_LABELS,
  FACTOR_NAMES,
  addWatchlistItem,
  createScreenerPreset,
  deleteScreenerPreset,
  fetchAuthMe,
  fetchScreenerPresets,
  fetchScreenerScore,
  type AuthMe,
  type FactorName,
  type FactorWeights,
  type ScreenerItem,
  type ScreenerPreset,
  type ScreenerScoreItem,
  type ScreenerScorePayload,
  type ScreenerScoreResponse,
} from "@/lib/api";
import { changeColorClass, formatPrice, formatVolume, pnlColorClass } from "@/lib/format";

const BOARDS = [
  { value: "ALL", label: "全部板块" },
  { value: "MAIN", label: "主板" },
  { value: "GEM", label: "创业板" },
  { value: "STAR", label: "科创板" },
  { value: "BSE", label: "北交所" },
];

const DEFAULT_WEIGHTS: FactorWeights = {
  momentum: 25,
  trend: 25,
  volume: 25,
  low_volatility: 25,
};

function errText(err: unknown): string {
  return err instanceof ApiError ? `${err.code}: ${err.message}` : "unknown error";
}

function fmtScore(value: number | undefined | null): string {
  return value === undefined || value === null ? "--" : value.toFixed(1);
}

function weightsFromPreset(raw: Partial<FactorWeights>): FactorWeights {
  return {
    momentum: Math.round((raw.momentum ?? 0) * 100),
    trend: Math.round((raw.trend ?? 0) * 100),
    volume: Math.round((raw.volume ?? 0) * 100),
    low_volatility: Math.round((raw.low_volatility ?? 0) * 100),
  };
}

function filterNumber(value: unknown): string {
  return typeof value === "number" && Number.isFinite(value) ? String(value) : "";
}

/** Phase O/R stock screener: read-only filters + multi-factor scoring over stored daily bars. */
export default function ScreenerPage() {
  const [view, setView] = useState<"classic" | "lab">("classic");
  const [state, setState] = useState<"loading" | "ok" | "error">("loading");
  const [error, setError] = useState<string | null>(null);
  const [data, setData] = useState<ScreenerScoreResponse | null>(null);
  const [auth, setAuth] = useState<AuthMe | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [selectedIds, setSelectedIds] = useState<number[]>([]);
  const [weights, setWeights] = useState<FactorWeights>({ ...DEFAULT_WEIGHTS });
  const [presets, setPresets] = useState<ScreenerPreset[]>([]);
  const [presetId, setPresetId] = useState("");
  const [presetName, setPresetName] = useState("");
  const [presetNotice, setPresetNotice] = useState<string | null>(null);
  const [presetBusy, setPresetBusy] = useState(false);
  const [scoreDeltas, setScoreDeltas] = useState<Record<number, number>>({});
  const scoresRef = useRef<Record<number, number>>({});
  const autoTimerRef = useRef<number | null>(null);
  const skipAutoRef = useRef(false);
  const firstWeightsRef = useRef(true);

  function toggleSelected(id: number, checked: boolean) {
    setSelectedIds((prev) => {
      if (checked) {
        if (prev.includes(id) || prev.length >= 10) return prev;
        return [...prev, id];
      }
      return prev.filter((v) => v !== id);
    });
  }

  function portfolioBacktestHref(ids: number[]): string {
    return `/backtest?mode=portfolio&symbols=${ids.join(",")}`;
  }

  const [board, setBoard] = useState("ALL");
  const [includeSt, setIncludeSt] = useState(true);
  const [onlySt, setOnlySt] = useState(false);
  const [changeMin, setChangeMin] = useState("");
  const [changeMax, setChangeMax] = useState("");
  const [momentumDays, setMomentumDays] = useState("20");
  const [momentumMin, setMomentumMin] = useState("");
  const [momentumMax, setMomentumMax] = useState("");
  const [aboveMa20, setAboveMa20] = useState<"any" | "yes" | "no">("any");
  function num(raw: string): number | undefined {
    const v = Number(raw);
    return raw.trim() === "" || !Number.isFinite(v) ? undefined : v;
  }

  function buildFilters(): ScreenerScorePayload {
    return {
      board: board === "ALL" ? undefined : board,
      include_st: includeSt,
      only_st: onlySt || undefined,
      change_min: num(changeMin),
      change_max: num(changeMax),
      momentum_days:
        Number.isInteger(Number(momentumDays)) && Number(momentumDays) >= 1
          ? Number(momentumDays)
          : 20,
      momentum_min: num(momentumMin),
      momentum_max: num(momentumMax),
      above_ma20: aboveMa20 === "any" ? undefined : aboveMa20 === "yes",
    };
  }

  function filtersFromPreset(raw: Record<string, unknown>): ScreenerScorePayload {
    return {
      board: typeof raw.board === "string" && raw.board !== "ALL" ? raw.board : undefined,
      include_st: typeof raw.include_st === "boolean" ? raw.include_st : undefined,
      only_st: typeof raw.only_st === "boolean" ? raw.only_st : undefined,
      change_min: typeof raw.change_min === "number" ? raw.change_min : undefined,
      change_max: typeof raw.change_max === "number" ? raw.change_max : undefined,
      momentum_days: typeof raw.momentum_days === "number" ? raw.momentum_days : undefined,
      momentum_min: typeof raw.momentum_min === "number" ? raw.momentum_min : undefined,
      momentum_max: typeof raw.momentum_max === "number" ? raw.momentum_max : undefined,
      above_ma20: typeof raw.above_ma20 === "boolean" ? raw.above_ma20 : undefined,
    };
  }

  function buildPayload(
    filtersOverride?: ScreenerScorePayload,
    weightsOverride?: FactorWeights,
  ): ScreenerScorePayload {
    return {
      ...(filtersOverride ?? buildFilters()),
      weights: weightsOverride ?? weights,
      limit: 100,
    };
  }

  const load = useCallback(async (payload: ScreenerScorePayload, trackDelta = false) => {
    setState("loading");
    setError(null);
    try {
      const [res, me] = await Promise.all([
        fetchScreenerScore(payload),
        fetchAuthMe().catch(() => null),
      ]);
      if (trackDelta) {
        const deltas: Record<number, number> = {};
        for (const item of res.items) {
          const prev = scoresRef.current[item.security_id];
          if (prev !== undefined) {
            deltas[item.security_id] = Math.round((item.total_score - prev) * 100) / 100;
          }
        }
        setScoreDeltas(deltas);
      } else {
        setScoreDeltas({});
      }
      scoresRef.current = Object.fromEntries(res.items.map((i) => [i.security_id, i.total_score]));
      setData(res);
      setAuth(me);
      setState("ok");
    } catch (err) {
      setError(errText(err));
      setState("error");
    }
  }, []);

  useEffect(() => {
    void load({ ...buildFilters(), weights: DEFAULT_WEIGHTS, limit: 100 });
    fetchScreenerPresets()
      .then((list) => setPresets(Array.isArray(list) ? list : []))
      .catch(() => setPresets([]));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const locked = Boolean(auth?.auth_required && !auth.authenticated);

  async function onSearch() {
    setNotice(null);
    if (autoTimerRef.current !== null) window.clearTimeout(autoTimerRef.current);
    if (FACTOR_NAMES.reduce((sum, name) => sum + weights[name], 0) <= 0) {
      setNotice("因子权重总和必须大于 0");
      return;
    }
    await load(buildPayload(), true);
  }

  useEffect(() => {
    if (firstWeightsRef.current) {
      firstWeightsRef.current = false;
      return;
    }
    if (skipAutoRef.current) {
      skipAutoRef.current = false;
      return;
    }
    const total = FACTOR_NAMES.reduce((sum, name) => sum + weights[name], 0);
    if (total <= 0) return;
    if (autoTimerRef.current !== null) window.clearTimeout(autoTimerRef.current);
    autoTimerRef.current = window.setTimeout(() => {
      void load(buildPayload(undefined, weights), true);
    }, 350);
    return () => {
      if (autoTimerRef.current !== null) window.clearTimeout(autoTimerRef.current);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [weights]);

  async function refreshPresets() {
    setPresets(
      await fetchScreenerPresets()
        .then((list) => (Array.isArray(list) ? list : []))
        .catch(() => [] as ScreenerPreset[]),
    );
  }

  function applyPresetFilters(raw: Record<string, unknown>) {
    setBoard(typeof raw.board === "string" ? raw.board : "ALL");
    setIncludeSt(typeof raw.include_st === "boolean" ? raw.include_st : true);
    setOnlySt(typeof raw.only_st === "boolean" ? raw.only_st : false);
    setChangeMin(filterNumber(raw.change_min));
    setChangeMax(filterNumber(raw.change_max));
    setMomentumDays(
      typeof raw.momentum_days === "number" ? String(raw.momentum_days) : "20",
    );
    setMomentumMin(filterNumber(raw.momentum_min));
    setMomentumMax(filterNumber(raw.momentum_max));
    setAboveMa20(
      raw.above_ma20 === true ? "yes" : raw.above_ma20 === false ? "no" : "any",
    );
  }

  function onLoadPreset() {
    const preset = presets.find((p) => String(p.id) === presetId);
    if (!preset) {
      setPresetNotice("请选择筛选方案");
      return;
    }
    const nextWeights = weightsFromPreset(preset.weights_json);
    if (autoTimerRef.current !== null) window.clearTimeout(autoTimerRef.current);
    skipAutoRef.current = true;
    applyPresetFilters(preset.filters_json);
    setWeights(nextWeights);
    setPresetNotice(`已加载方案：${preset.name}`);
    void load(buildPayload(filtersFromPreset(preset.filters_json), nextWeights), true);
  }

  async function onSavePreset() {
    setPresetNotice(null);
    if (locked) {
      setPresetNotice("请先登录后再保存筛选方案。");
      return;
    }
    if (!presetName.trim()) {
      setPresetNotice("请填写方案名称");
      return;
    }
    setPresetBusy(true);
    try {
      const created = await createScreenerPreset({
        name: presetName.trim(),
        filters_json: { ...buildFilters() },
        weights_json: weights,
      });
      setPresetName("");
      setPresetNotice(`方案已保存：#${created.id} ${created.name}`);
      await refreshPresets();
    } catch (err) {
      setPresetNotice(errText(err));
    } finally {
      setPresetBusy(false);
    }
  }

  async function onDeletePreset() {
    setPresetNotice(null);
    if (!presetId) {
      setPresetNotice("请选择要删除的方案");
      return;
    }
    setPresetBusy(true);
    try {
      await deleteScreenerPreset(Number(presetId));
      setPresetId("");
      await refreshPresets();
      setPresetNotice("方案已删除");
    } catch (err) {
      setPresetNotice(errText(err));
    } finally {
      setPresetBusy(false);
    }
  }

  function setWeight(name: FactorName, raw: string) {
    const value = Number(raw);
    if (!Number.isFinite(value)) return;
    setWeights((prev) => ({ ...prev, [name]: Math.max(0, Math.min(100, value)) }));
  }

  const weightSum = FACTOR_NAMES.reduce((sum, name) => sum + weights[name], 0);
  const radarAxes: RadarAxis[] = [
    ...FACTOR_NAMES.map((name) => ({
      key: name,
      label: FACTOR_LABELS[name],
      value: weightSum > 0 ? (weights[name] / weightSum) * 100 : 0,
      raw: weightSum > 0 ? `${((weights[name] / weightSum) * 100).toFixed(1)}%` : "0%",
    })),
    { key: "composite", label: "综合", value: 100, raw: "归一化 100%" },
  ];

  async function onAddToWatchlist(item: ScreenerItem) {
    setNotice(null);
    if (locked) {
      setNotice("请先登录后再加入自选（登录后可管理自选股）。");
      return;
    }
    setBusy(true);
    try {
      await addWatchlistItem(item.security_id);
      setNotice(`已加入自选：${item.code} ${item.name}`);
    } catch (err) {
      setNotice(errText(err));
    } finally {
      setBusy(false);
    }
  }
  return (
    <main className="mx-auto max-w-[1400px] p-4 sm:p-6 lg:p-7">
      <div className="mb-4 flex flex-wrap items-center gap-3">
        <h1 className="text-xl font-semibold">选股器</h1>
        <span className="rounded bg-amber-100 px-2 py-0.5 text-xs font-medium text-amber-800 dark:bg-amber-900 dark:text-amber-200">
          只读筛选 · 不含实时行情
        </span>
        <Link href="/diagnostics" data-testid="screener-push-link" className="ml-auto text-xs text-slate-500 underline">
          推送到…
        </Link>
      </div>
      <p className="mb-4 text-xs text-slate-500">
        {data?.note ??
          "对已入库标准化日线做只读筛选（板块含 ST、涨跌幅区间、N 日动量、是否站上 MA20、排序），不联网、不触发交易。"}
      </p>

      <div className="mb-4 flex gap-2" role="tablist" aria-label="选股视图">
        <button
          type="button"
          role="tab"
          aria-selected={view === "classic"}
          data-testid="screener-view-classic"
          onClick={() => setView("classic")}
          className={`rounded px-3 py-1.5 text-sm ${
            view === "classic"
              ? "bg-slate-900 text-white dark:bg-slate-100 dark:text-slate-900"
              : "border border-slate-300 dark:border-white/10"
          }`}
        >
          经典选股器
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={view === "lab"}
          data-testid="screener-view-lab"
          onClick={() => setView("lab")}
          className={`rounded px-3 py-1.5 text-sm ${
            view === "lab"
              ? "bg-slate-900 text-white dark:bg-slate-100 dark:text-slate-900"
              : "border border-slate-300 dark:border-white/10"
          }`}
        >
          因子实验室
        </button>
      </div>

      {view === "classic" && (
        <>
      <form
        data-testid="screener-form"
        onSubmit={(e) => {
          e.preventDefault();
          void onSearch();
        }}
        className="mb-4 rounded-xl border border-slate-200 p-4 dark:border-white/10"
      >
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-4 lg:grid-cols-6">
          <Field label="板块">
            <select
              data-testid="scr-board"
              value={board}
              onChange={(e) => setBoard(e.target.value)}
              className="w-full rounded border border-slate-300 px-2 py-1.5 text-sm dark:border-white/10 dark:bg-white/[0.04]"
            >
              {BOARDS.map((b) => (
                <option key={b.value} value={b.value}>
                  {b.label}
                </option>
              ))}
            </select>
          </Field>
          <Field label="ST 处理">
            <div className="flex items-center gap-3 py-1 text-xs">
              <label className="flex items-center gap-1">
                <input
                  type="checkbox"
                  data-testid="scr-include-st"
                  checked={includeSt}
                  onChange={(e) => setIncludeSt(e.target.checked)}
                />
                含 ST
              </label>
              <label className="flex items-center gap-1">
                <input
                  type="checkbox"
                  data-testid="scr-only-st"
                  checked={onlySt}
                  onChange={(e) => setOnlySt(e.target.checked)}
                />
                仅 ST
              </label>
            </div>
          </Field>
          <Field label="涨跌幅最小 (%)">
            <input
              inputMode="decimal"
              data-testid="scr-change-min"
              value={changeMin}
              onChange={(e) => setChangeMin(e.target.value)}
              placeholder="例如 -5"
              className="w-full rounded border border-slate-300 px-2 py-1.5 text-sm dark:border-white/10 dark:bg-white/[0.04]"
            />
          </Field>
          <Field label="涨跌幅最大 (%)">
            <input
              inputMode="decimal"
              data-testid="scr-change-max"
              value={changeMax}
              onChange={(e) => setChangeMax(e.target.value)}
              placeholder="例如 10"
              className="w-full rounded border border-slate-300 px-2 py-1.5 text-sm dark:border-white/10 dark:bg-white/[0.04]"
            />
          </Field>
          <Field label="动量天数 N">
            <input
              inputMode="numeric"
              data-testid="scr-momentum-days"
              value={momentumDays}
              onChange={(e) => setMomentumDays(e.target.value)}
              className="w-full rounded border border-slate-300 px-2 py-1.5 text-sm dark:border-white/10 dark:bg-white/[0.04]"
            />
          </Field>
          <Field label="N 日动量最小 (%)">
            <input
              inputMode="decimal"
              data-testid="scr-momentum-min"
              value={momentumMin}
              onChange={(e) => setMomentumMin(e.target.value)}
              placeholder="例如 5"
              className="w-full rounded border border-slate-300 px-2 py-1.5 text-sm dark:border-white/10 dark:bg-white/[0.04]"
            />
          </Field>
          <Field label="N 日动量最大 (%)">
            <input
              inputMode="decimal"
              data-testid="scr-momentum-max"
              value={momentumMax}
              onChange={(e) => setMomentumMax(e.target.value)}
              placeholder="可选"
              className="w-full rounded border border-slate-300 px-2 py-1.5 text-sm dark:border-white/10 dark:bg-white/[0.04]"
            />
          </Field>
          <Field label="MA20">
            <select
              data-testid="scr-above-ma20"
              value={aboveMa20}
              onChange={(e) => setAboveMa20(e.target.value as "any" | "yes" | "no")}
              className="w-full rounded border border-slate-300 px-2 py-1.5 text-sm dark:border-white/10 dark:bg-white/[0.04]"
            >
              <option value="any">不限</option>
              <option value="yes">站上 MA20</option>
              <option value="no">低于 MA20</option>
            </select>
          </Field>
          {/* FIELDS_MARKER */}
        </div>
        <div
          data-testid="factor-weights-panel"
          className="mt-4 rounded border border-slate-200 p-3 dark:border-white/10"
        >
          <div className="mb-2 flex flex-wrap items-center gap-2">
            <span className="text-xs font-medium">
              因子权重调节
              <span className="ml-1 font-normal text-slate-500">
                （动量 / 趋势 / 量能 / 低波；自动归一化至 100%，调整后 350ms 防抖重算）
              </span>
            </span>
            <button
              type="button"
              data-testid="factor-weights-reset"
              onClick={() => setWeights({ ...DEFAULT_WEIGHTS })}
              className="ml-auto rounded border border-slate-300 px-2 py-0.5 text-[11px] hover:bg-slate-100 dark:border-white/10 dark:hover:bg-white/[0.06]"
            >
              恢复默认权重
            </button>
          </div>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            {FACTOR_NAMES.map((name) => (
              <label key={name} className="block text-xs text-slate-600 dark:text-slate-300">
                <span className="mb-1 flex items-center justify-between gap-1">
                  <span>{FACTOR_LABELS[name]}</span>
                  <span data-testid={`factor-weight-pct-${name}`} className="tabular-nums text-slate-500">
                    {weightSum > 0 ? ((weights[name] / weightSum) * 100).toFixed(1) : "0.0"}%
                  </span>
                </span>
                <input
                  type="range"
                  min={0}
                  max={100}
                  step={5}
                  value={weights[name]}
                  data-testid={`factor-weight-${name}`}
                  aria-label={`${FACTOR_LABELS[name]}权重`}
                  onChange={(e) => setWeight(name, e.target.value)}
                  className="w-full"
                />
                <span className="mt-1 flex items-center gap-1">
                  <input
                    type="number"
                    min={0}
                    max={100}
                    step={5}
                    value={weights[name]}
                    data-testid={`factor-weight-input-${name}`}
                    aria-label={`${FACTOR_LABELS[name]}权重数值`}
                    onChange={(e) => setWeight(name, e.target.value)}
                    className="w-20 rounded border border-slate-300 px-1.5 py-0.5 text-xs tabular-nums dark:border-white/10 dark:bg-white/[0.04]"
                  />
                  <span data-testid={`factor-weight-value-${name}`} className="tabular-nums">
                    {weights[name]}
                  </span>
                </span>
              </label>
            ))}
          </div>
          <div className="mt-3 flex flex-wrap items-center justify-center gap-4">
            <FactorRadarChart
              axes={radarAxes}
              score={100}
              title="权重雷达"
              data-testid="screener-factor-radar"
            />
          </div>
        </div>
        <div className="mt-3 flex flex-wrap items-center gap-3">
          <button
            type="submit"
            data-testid="scr-submit"
            disabled={busy || state === "loading"}
            className="rounded bg-slate-900 px-4 py-1.5 text-sm text-white disabled:opacity-40 dark:bg-slate-100 dark:text-slate-900"
          >
            {state === "loading" ? "筛选中…" : "筛选"}
          </button>
          {locked && (
            <span data-testid="scr-login-hint" className="text-xs text-amber-600 dark:text-amber-400">
              未登录仅可浏览筛选结果；登录后可「加入自选」与保存筛选方案。
            </span>
          )}
          {notice && (
            <span data-testid="scr-notice" className="text-xs text-amber-600 dark:text-amber-400">
              {notice}
            </span>
          )}
        </div>
      </form>

      <section
        data-testid="screener-preset-panel"
        className="mb-4 rounded-xl border border-slate-200 p-3 text-xs dark:border-white/10"
      >
        <div className="mb-2">
          <span className="font-medium">筛选方案</span>
          <span className="ml-1 text-slate-500">
            （保存当前筛选条件与因子权重，一键加载/删除；仅结构化配置，不写账本）
          </span>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <select
            data-testid="screener-preset-select"
            value={presetId}
            onChange={(e) => setPresetId(e.target.value)}
            className="rounded border border-slate-300 px-2 py-1 dark:border-white/10 dark:bg-white/[0.04]"
          >
            <option value="">选择已存方案…</option>
            {presets.map((p) => (
              <option key={p.id} value={p.id}>
                #{p.id} {p.name}
              </option>
            ))}
          </select>
          <button
            type="button"
            data-testid="screener-preset-load"
            onClick={() => onLoadPreset()}
            disabled={presetBusy || !presetId || locked}
            className="rounded border border-slate-300 px-3 py-1 hover:bg-slate-100 disabled:opacity-40 dark:border-white/10 dark:hover:bg-white/[0.06]"
          >
            加载方案
          </button>
          <button
            type="button"
            data-testid="screener-preset-delete"
            onClick={() => void onDeletePreset()}
            disabled={presetBusy || !presetId || locked}
            className="rounded border border-red-400 px-3 py-1 text-red-700 hover:bg-red-50 disabled:opacity-40 dark:text-red-300"
          >
            删除方案
          </button>
          <span className="mx-1 text-slate-300">|</span>
          <input
            data-testid="screener-preset-name"
            value={presetName}
            onChange={(e) => setPresetName(e.target.value)}
            placeholder="方案名称，如 动量主线"
            className="w-44 rounded border border-slate-300 px-2 py-1 dark:border-white/10 dark:bg-white/[0.04]"
          />
          <button
            type="button"
            data-testid="screener-preset-save"
            onClick={() => void onSavePreset()}
            disabled={presetBusy}
            className="rounded bg-slate-900 px-3 py-1 text-white hover:opacity-90 disabled:opacity-40 dark:bg-slate-100 dark:text-slate-900"
          >
            保存当前方案
          </button>
          {presetNotice && (
            <span data-testid="screener-preset-notice" className="text-amber-600 dark:text-amber-400">
              {presetNotice}
            </span>
          )}
        </div>
      </section>
      {state === "loading" && (
        <LiquidStepper
          status="running"
          label="正在计算多因子排名…"
          steps={[
            { key: "load", label: "读取标准化日线", state: "done" },
            { key: "score", label: "计算横截面因子分", state: "active" },
            { key: "rank", label: "按权重重排榜单", state: "pending" },
          ]}
          data-testid="screener-stepper"
          className="mb-3"
        />
      )}
      {state === "error" && <ErrorState message={error ?? "unknown"} onRetry={() => void onSearch()} />}

      {state === "ok" && data && (
        <>
          <div className="mb-2 flex flex-wrap items-center gap-3 text-xs text-slate-500">
            <span data-testid="scr-total">共 {data.total} 只符合条件</span>
            {data.as_of && <span>数据日期 {data.as_of}</span>}
          </div>
          {data.items.length === 0 ? (
            <EmptyState message="没有符合条件的标的" hint="放宽涨跌幅/动量/MA20 条件后重试。" />
          ) : (
            <>
              <div
                data-testid="scr-selection-bar"
                className="mb-2 flex flex-wrap items-center gap-3 text-xs"
              >
                <span data-testid="scr-selected-count" className="text-slate-600 dark:text-slate-300">
                  已选 {selectedIds.length}/10
                </span>
                {selectedIds.length >= 2 && selectedIds.length <= 10 ? (
                  <Link
                    href={portfolioBacktestHref(selectedIds)}
                    data-testid="scr-to-portfolio-backtest"
                    className="rounded bg-slate-900 px-3 py-1 text-white hover:opacity-90 dark:bg-slate-100 dark:text-slate-900"
                  >
                    一键带入多标的组合回测（{selectedIds.length} 只）
                  </Link>
                ) : (
                  <span className="text-slate-500">勾选 2~10 只后可一键带入多标的组合回测</span>
                )}
                {selectedIds.length > 0 && (
                  <button
                    type="button"
                    data-testid="scr-clear-selection"
                    onClick={() => setSelectedIds([])}
                    className="rounded border border-slate-300 px-2 py-1 hover:bg-slate-100 dark:border-white/10 dark:hover:bg-white/[0.06]"
                  >
                    清除选择
                  </button>
                )}
              </div>
              <div className="overflow-x-auto rounded-xl border border-slate-200 dark:border-white/10">
                <table data-testid="screener-table" className="w-full text-sm tabular-nums">
                  <thead className="bg-slate-50 text-left text-slate-500 dark:bg-white/[0.04]">
                    <tr>
                      <th className="px-2 py-2">
                        <span className="sr-only">选择</span>
                      </th>
                      <th className="px-3 py-2">代码</th>
                    <th className="px-3 py-2">名称</th>
                    <th className="px-3 py-2">板块</th>
                    <th className="px-3 py-2 text-right">最新价</th>
                    <th className="px-3 py-2 text-right">涨跌幅</th>
                    <th className="px-3 py-2 text-right">N 日动量</th>
                    <th className="px-3 py-2 text-right">MA20</th>
                    <th className="px-3 py-2">站上 MA20</th>
                    <th className="px-3 py-2 text-right">成交量</th>
                    <th className="px-3 py-2 text-right">综合评分</th>
                    <th className="px-3 py-2">质量</th>
                    <th className="px-3 py-2 text-right">操作</th>
                  </tr>
                </thead>
                <LeaderboardFlip
                  as="tbody"
                  orderKey={data.items.map((it) => it.security_id).join(",")}
                  data-testid="screener-leaderboard"
                >
                  {data.items.map((it) => (
                    <tr
                      key={it.security_id}
                      data-flip-key={String(it.security_id)}
                      data-testid={`screener-row-${it.security_id}`}
                      className="border-t border-slate-100 dark:border-white/[0.06]"
                    >
                      <td className="px-2 py-2">
                        <input
                          type="checkbox"
                          data-testid={`screener-select-${it.security_id}`}
                          aria-label={`选择 ${it.code}`}
                          checked={selectedIds.includes(it.security_id)}
                          onChange={(e) => toggleSelected(it.security_id, e.target.checked)}
                          disabled={
                            !selectedIds.includes(it.security_id) && selectedIds.length >= 10
                          }
                        />
                      </td>
                      <td className="px-3 py-2">{it.code}</td>
                      <td className="px-3 py-2">
                        <Link href={`/securities/${it.security_id}`} className="hover:underline">
                          {it.name}
                        </Link>
                        {it.is_st && (
                          <span className="ml-1 rounded bg-red-100 px-1 text-[10px] text-red-700 dark:bg-red-900 dark:text-red-200">
                            ST
                          </span>
                        )}
                      </td>
                      <td className="px-3 py-2">{it.board_type}</td>
                      <td className="px-3 py-2 text-right">{formatPrice(it.latest_close)}</td>
                      <td className={`px-3 py-2 text-right ${changeColorClass(it.change_pct)}`}>
                        {it.change_pct === null
                          ? "--"
                          : `${it.change_pct > 0 ? "+" : ""}${it.change_pct.toFixed(2)}%`}
                      </td>
                      <td className={`px-3 py-2 text-right ${changeColorClass(it.momentum_pct)}`}>
                        {it.momentum_pct === null
                          ? "--"
                          : `${it.momentum_pct > 0 ? "+" : ""}${it.momentum_pct.toFixed(2)}%`}
                      </td>
                      <td className="px-3 py-2 text-right">
                        {it.ma20 === null ? "--" : it.ma20.toFixed(2)}
                      </td>
                      <td className="px-3 py-2">
                        {it.above_ma20 === null ? "--" : it.above_ma20 ? "是" : "否"}
                      </td>
                      <td className="px-3 py-2 text-right">{formatVolume(it.volume)}</td>
                      <td className="px-3 py-2 text-right">
                        <ScoreBadge item={it} delta={scoreDeltas[it.security_id] ?? 0} />
                      </td>
                      <td className="px-3 py-2">
                        <QualityBadge status={it.quality_status} />
                      </td>
                      <td className="px-3 py-2 text-right">
                        <span className="inline-flex flex-wrap justify-end gap-1">
                          <Link
                            href={`/backtest?symbol=${it.security_id}`}
                            data-testid={`screener-backtest-${it.security_id}`}
                            className="rounded border border-slate-300 px-2 py-0.5 text-xs hover:bg-slate-100 dark:border-white/10 dark:hover:bg-white/[0.06]"
                          >
                            一键回测
                          </Link>
                          <Link
                            href={`/alerts?symbol=${it.security_id}`}
                            data-testid={`screener-alert-${it.security_id}`}
                            className="rounded border border-slate-300 px-2 py-0.5 text-xs hover:bg-slate-100 dark:border-white/10 dark:hover:bg-white/[0.06]"
                          >
                            新建告警
                          </Link>
                          <Link
                            href={`/securities/${it.security_id}#research-notes`}
                            data-testid={`screener-notes-${it.security_id}`}
                            className="rounded border border-slate-300 px-2 py-0.5 text-xs hover:bg-slate-100 dark:border-white/10 dark:hover:bg-white/[0.06]"
                          >
                            相关笔记
                          </Link>
                          <button
                            type="button"
                            data-testid={`screener-add-${it.security_id}`}
                            onClick={() => void onAddToWatchlist(it)}
                            disabled={busy}
                            className="rounded border border-slate-300 px-2 py-0.5 text-xs hover:bg-slate-100 disabled:opacity-40 dark:border-white/10 dark:hover:bg-white/[0.06]"
                          >
                            加入自选
                          </button>
                        </span>
                      </td>
                    </tr>
                  ))}
                </LeaderboardFlip>
              </table>
            </div>
            </>
          )}
        </>
      )}
        </>
      )}
      {view === "lab" && <FactorLabPanel />}
    </main>
  );
}

function ScoreBadge({ item, delta = 0 }: { item: ScreenerScoreItem; delta?: number }) {
  const scores = item.factor_scores ?? {};
  const raw = item.factor_raw ?? {};
  const total = item.total_score ?? item.score;
  const breakdown = FACTOR_NAMES.map(
    (name) => `${FACTOR_LABELS[name]} ${fmtScore(scores[name])}`,
  ).join(" · ");
  const rawText = [
    raw.momentum_20_pct !== null && raw.momentum_20_pct !== undefined
      ? `20日动量 ${raw.momentum_20_pct.toFixed(2)}%`
      : null,
    raw.momentum_60_pct !== null && raw.momentum_60_pct !== undefined
      ? `60日动量 ${raw.momentum_60_pct.toFixed(2)}%`
      : null,
    raw.trend_ma20_pct !== null && raw.trend_ma20_pct !== undefined
      ? `MA20偏离 ${raw.trend_ma20_pct.toFixed(2)}%`
      : null,
    raw.trend_ma60_pct !== null && raw.trend_ma60_pct !== undefined
      ? `MA60偏离 ${raw.trend_ma60_pct.toFixed(2)}%`
      : null,
    raw.volume_ratio_5_20 !== null && raw.volume_ratio_5_20 !== undefined
      ? `量比 ${raw.volume_ratio_5_20.toFixed(2)}`
      : null,
    raw.volatility_20_ann_pct !== null && raw.volatility_20_ann_pct !== undefined
      ? `年化波动 ${raw.volatility_20_ann_pct.toFixed(2)}%`
      : null,
  ]
    .filter((v): v is string => v !== null)
    .join(" · ");
  const tip = `综合评分 ${total === null || total === undefined ? "--" : total.toFixed(2)}（排名 #${item.rank ?? "--"}）\n${breakdown}${rawText ? `\n${rawText}` : ""}`;
  return (
    <span
      className="group relative inline-block"
      data-testid={`score-badge-${item.security_id}`}
      tabIndex={0}
      title={tip}
      aria-label={tip}
    >
      <span className="inline-flex items-center rounded bg-slate-900 px-2 py-0.5 text-xs font-semibold text-white dark:bg-slate-100 dark:text-slate-900">
        {total === null || total === undefined ? "--" : total.toFixed(1)}
      </span>
      {Math.abs(delta) >= 0.01 && (
        <span
          data-testid={`score-delta-${item.security_id}`}
          className={`ap-glass-pill ml-1 text-[10px] tabular-nums ${
            delta > 0
              ? "text-red-600 dark:text-red-400"
              : "text-emerald-600 dark:text-emerald-400"
          }`}
        >
          {delta > 0 ? "+" : ""}
          {delta.toFixed(1)}
        </span>
      )}
      <span
        data-testid={`score-breakdown-${item.security_id}`}
        role="tooltip"
        className="pointer-events-none absolute right-0 top-full z-20 mt-1 hidden w-64 whitespace-pre-line rounded border border-slate-300 bg-white p-2 text-left text-[11px] text-slate-700 shadow-lg group-hover:block group-focus:block dark:border-white/10 dark:bg-white/[0.04] dark:text-slate-200"
      >
        {tip}
      </span>
    </span>
  );
}

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <label className="block text-xs text-slate-600 dark:text-slate-300">
      <span className="mb-1 block">{label}</span>
      {children}
    </label>
  );
}
