"use client";

import { useCallback, useEffect, useState } from "react";
import {
  ApiError,
  exportFactorScorecardCsv,
  FACTOR_ENGINE_LABELS,
  FACTOR_ENGINE_NAMES,
  scoreFactorScorecard,
  validateFactorScorecard,
  postFactorIC,
  type FactorEngineWeights,
  type FactorPayload,
  type FactorScorecardResponse,
  type FactorValidationResponse,
  type FactorICResponse,
} from "@/lib/api";

const STORAGE_KEY = "alphapilot.factor_lab.schemes";

const PRESETS: Record<string, { label: string; weights: FactorEngineWeights }> = {
  equal: {
    label: "一键均衡",
    weights: {
      trend_score: 1,
      sharpe: 1,
      annualized_volatility: 1,
      max_drawdown: 1,
      alpha: 1,
      signal_confluence: 1,
    },
  },
  momentum: {
    label: "偏动量",
    weights: {
      trend_score: 2,
      sharpe: 1.5,
      annualized_volatility: 0.5,
      max_drawdown: 0.5,
      alpha: 2,
      signal_confluence: 2,
    },
  },
  defensive: {
    label: "偏低波防御",
    weights: {
      trend_score: 0.5,
      sharpe: 2,
      annualized_volatility: 2,
      max_drawdown: 2,
      alpha: 1,
      signal_confluence: 0.5,
    },
  },
};

const FILTER_PILLS = [
  { key: "min_sharpe", label: "夏普 ≥ 0.5", value: 0.5 },
  { key: "max_drawdown", label: "回撤 ≤ 25%", value: 25 },
  { key: "min_confluence", label: "共振 ≥ 2", value: 2 },
  { key: "max_rsi", label: "RSI ≤ 70", value: 70 },
] as const;

interface SavedScheme {
  name: string;
  weights: FactorEngineWeights;
  normalization: "zscore" | "minmax";
  filters: Record<string, number>;
}

function errText(err: unknown): string {
  return err instanceof ApiError ? `${err.code}: ${err.message}` : "unknown error";
}

/** U10: interactive multi-factor lab workbench (read-only, no DB writes). */
export default function FactorLabPanel() {
  const [weights, setWeights] = useState<FactorEngineWeights>({ ...PRESETS.equal.weights });
  const [normalization, setNormalization] = useState<"zscore" | "minmax">("zscore");
  const [filters, setFilters] = useState<Record<string, number>>({});
  const [tag, setTag] = useState("");
  const [data, setData] = useState<FactorScorecardResponse | null>(null);
  const [validation, setValidation] = useState<FactorValidationResponse | null>(null);
  const [icData, setIcData] = useState<FactorICResponse | null>(null);
  const [busy, setBusy] = useState(false);
  const [exportBusy, setExportBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [schemes, setSchemes] = useState<SavedScheme[]>([]);
  const [schemeName, setSchemeName] = useState("");

  useEffect(() => {
    try {
      const raw = window.localStorage?.getItem(STORAGE_KEY);
      if (raw) {
        const parsed = JSON.parse(raw);
        if (Array.isArray(parsed)) setSchemes(parsed);
      }
    } catch {
      /* ignore malformed storage */
    }
  }, []);

  const payload = (): FactorPayload => ({
    weights,
    normalization,
    filters,
    tag: tag.trim() || undefined,
  });

  const run = useCallback(async () => {
    setBusy(true);
    setError(null);
    try {
      const res = await scoreFactorScorecard(payload());
      setData(res);
      try {
        const check = await validateFactorScorecard(payload());
        setValidation(check);
      } catch {
        setValidation(null);
      }
    } catch (err) {
      setError(errText(err));
    } finally {
      setBusy(false);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [weights, normalization, filters, tag]);

  useEffect(() => {
    const timer = window.setTimeout(() => void run(), 350);
    return () => window.clearTimeout(timer);
  }, [run]);

  useEffect(() => {
    let active = true;
    void postFactorIC(tag ? { tag } : {})
      .then((res) => {
        if (active) setIcData(res);
      })
      .catch(() => {
        // Rank IC is an optional diagnostic; ignore transient failures.
      });
    return () => {
      active = false;
    };
  }, [tag]);


  function applyPreset(key: keyof typeof PRESETS) {
    setWeights({ ...PRESETS[key].weights });
    setNotice(`已应用预设：${PRESETS[key].label}`);
  }

  function toggleFilter(key: string, value: number) {
    setFilters((prev) => {
      const next = { ...prev };
      if (key in next) delete next[key];
      else next[key] = value;
      return next;
    });
  }

  function saveScheme() {
    const name = schemeName.trim() || `方案 ${schemes.length + 1}`;
    const next = [
      ...schemes.filter((s) => s.name !== name),
      { name, weights: { ...weights }, normalization, filters: { ...filters } },
    ].slice(-8);
    setSchemes(next);
    setNotice(`已在本地保存因子方案：${name}`);
    setSchemeName("");
    try {
      window.localStorage?.setItem(STORAGE_KEY, JSON.stringify(next));
    } catch {
      /* ignore storage quota */
    }
  }

  async function onExport() {
    setExportBusy(true);
    setError(null);
    try {
      await exportFactorScorecardCsv(payload());
      setNotice("因子评分卡 CSV 已导出。");
    } catch (err) {
      setError(errText(err));
    } finally {
      setExportBusy(false);
    }
  }

  const totalWeight = FACTOR_ENGINE_NAMES.reduce((sum, name) => sum + (weights[name] || 0), 0);
  const barWidth = (score: number | null): number =>
    score === null || !Number.isFinite(score) ? 0 : Math.max(0, Math.min(100, (score + 3) / 6 * 100));

  return (
    <section
      data-testid="factor-lab-panel"
      className="mb-6 rounded-xl border border-slate-200 p-4 dark:border-white/10"
    >
      <div className="mb-2 flex flex-wrap items-center gap-2">
        <h2 className="text-lg font-medium">因子实验室</h2>
        <span className="text-xs text-slate-500">6 因子横截面 Z-Score / Min-Max 评分 · 只读研究辅助</span>
        <button
          type="button"
          data-testid="factor-lab-run"
          onClick={() => void run()}
          disabled={busy}
          className="ml-auto rounded bg-slate-900 px-3 py-1 text-xs text-white disabled:opacity-40 dark:bg-slate-100 dark:text-slate-900"
        >
          {busy ? "计算中…" : "运行评分"}
        </button>
      </div>

      <div className="mb-3 flex flex-wrap items-center gap-2">
        {Object.entries(PRESETS).map(([key, preset]) => (
          <button
            key={key}
            type="button"
            data-testid={`factor-preset-${key}`}
            onClick={() => applyPreset(key)}
            className="rounded-full border border-slate-300 px-2.5 py-1 text-xs hover:bg-slate-100 dark:border-white/10 dark:hover:bg-white/[0.06]"
          >
            {preset.label}
          </button>
        ))}
        <select
          data-testid="factor-normalization"
          aria-label="标准化方式"
          value={normalization}
          onChange={(e) => setNormalization(e.target.value as "zscore" | "minmax")}
          className="rounded border border-slate-300 px-2 py-1 text-xs dark:border-white/10 dark:bg-white/[0.04]"
        >
          <option value="zscore">Z-Score (±3 截断)</option>
          <option value="minmax">Min-Max</option>
        </select>
        <input
          data-testid="factor-tag"
          aria-label="自选标签筛选"
          value={tag}
          onChange={(e) => setTag(e.target.value)}
          placeholder="自选标签（可选）"
          className="w-36 rounded border border-slate-300 px-2 py-1 text-xs dark:border-white/10 dark:bg-white/[0.04]"
        />
      </div>


      <div data-testid="factor-weights" className="mb-3 grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-6">
        {FACTOR_ENGINE_NAMES.map((name) => (
          <label key={name} className="text-xs">
            <span className="mb-1 flex items-center justify-between text-slate-500">
              <span className="truncate">{FACTOR_ENGINE_LABELS[name]}</span>
              <span className="tabular-nums">
                {totalWeight > 0 ? `${(((weights[name] || 0) / totalWeight) * 100).toFixed(0)}%` : "0%"}
              </span>
            </span>
            <input
              type="range"
              min={0}
              max={5}
              step={0.5}
              aria-label={`${FACTOR_ENGINE_LABELS[name]}权重`}
              data-testid={`factor-weight-${name}`}
              value={weights[name] ?? 0}
              onChange={(e) =>
                setWeights((prev) => ({ ...prev, [name]: Number(e.target.value) }))
              }
              className="w-full accent-blue-600"
            />
          </label>
        ))}
      </div>

      <div data-testid="factor-filter-pills" className="mb-3 flex flex-wrap items-center gap-1.5">
        <span className="text-[11px] text-slate-500">硬过滤：</span>
        {FILTER_PILLS.map((pill) => {
          const active = pill.key in filters;
          return (
            <button
              key={pill.key}
              type="button"
              data-testid={`factor-filter-${pill.key}`}
              aria-pressed={active}
              onClick={() => toggleFilter(pill.key, pill.value)}
              className={`rounded-full border px-2.5 py-0.5 text-[11px] transition-colors ${
                active
                  ? "border-emerald-400 bg-emerald-50 text-emerald-700 dark:border-emerald-500/40 dark:bg-emerald-500/10 dark:text-emerald-300"
                  : "border-slate-200 text-slate-500 dark:border-white/10"
              }`}
            >
              {pill.label}
            </button>
          );
        })}
      </div>

      {error && <p className="mb-2 text-xs text-red-600 dark:text-red-400">{error}</p>}
      {notice && (
        <p data-testid="factor-lab-notice" className="mb-2 text-xs text-emerald-600 dark:text-emerald-400">
          {notice}
        </p>
      )}

      {Array.isArray(icData?.factors) && icData.factors.length > 0 && (
        <div data-testid="factor-ic-bars" className="mb-3 rounded-lg border border-slate-200 p-2 dark:border-white/10">
          <p className="mb-1 text-[11px] text-slate-500">
            因子有效性（Rank IC）· 正向有效 / 失效 / 反向
          </p>
          <div className="grid grid-cols-1 gap-1 sm:grid-cols-2">
            {icData.factors.map((f) => {
              const ic = f.rank_ic ?? 0;
              const width = Math.min(100, Math.abs(ic) * 100);
              const color =
                f.verdict === "effective"
                  ? "bg-emerald-500/60"
                  : f.verdict === "reversed"
                    ? "bg-rose-500/60"
                    : "bg-slate-400/40";
              return (
                <div key={f.factor} className="flex items-center gap-2 text-[11px] tabular-nums">
                  <span className="w-24 shrink-0 text-slate-500">{f.label}</span>
                  <div className="flex h-2 flex-1 items-center rounded bg-slate-100 dark:bg-white/[0.06]">
                    <div className={color} style={{ width: `${width}%` }} />
                  </div>
                  <span className="w-16 text-right">{f.rank_ic === null ? "无数据" : ic.toFixed(2)}</span>
                </div>
              );
            })}
          </div>
        </div>
      )}



      <div className="mb-3 flex flex-wrap items-center gap-2 rounded-lg border border-slate-200 p-2 dark:border-white/10">
        <span data-testid="factor-validation-card" className="text-xs tabular-nums">
          {validation?.has_validation ? (
            <>
              Top vs Bottom 收益价差：
              <span
                className={`ml-1 font-semibold ${
                  (validation.top_vs_bottom_spread_pct ?? 0) >= 0
                    ? "text-emerald-600 dark:text-emerald-400"
                    : "text-rose-600 dark:text-rose-400"
                }`}
              >
                {validation.top_vs_bottom_spread_pct?.toFixed(2) ?? "--"}%
              </span>
              <span className="ml-2 text-slate-500">
                ({validation.groups.map((g) => `${g.group} ${g.avg_return_pct?.toFixed(2) ?? "--"}%`).join(" · ")})
              </span>
            </>
          ) : (
            <span className="text-slate-500">
              {validation?.reason ?? "分组验证等待计算…"}
            </span>
          )}
        </span>
        <button
          type="button"
          data-testid="factor-export-csv"
          onClick={() => void onExport()}
          disabled={exportBusy}
          className="ml-auto rounded border border-slate-300 px-2.5 py-1 text-xs hover:bg-slate-100 disabled:opacity-40 dark:border-white/10 dark:hover:bg-white/[0.06]"
        >
          {exportBusy ? "导出中…" : "导出评分 CSV"}
        </button>
      </div>

      <div className="mb-3 flex flex-wrap items-center gap-1.5" data-testid="factor-schemes">
        <input
          data-testid="factor-scheme-name"
          value={schemeName}
          onChange={(e) => setSchemeName(e.target.value)}
          placeholder="本地方案名称"
          className="w-32 rounded border border-slate-300 px-2 py-1 text-xs dark:border-white/10 dark:bg-white/[0.04]"
        />
        <button
          type="button"
          data-testid="factor-scheme-save"
          onClick={saveScheme}
          className="rounded border border-slate-300 px-2 py-1 text-xs hover:bg-slate-100 dark:border-white/10 dark:hover:bg-white/[0.06]"
        >
          保存本地方案
        </button>
        {schemes.map((scheme) => (
          <button
            key={scheme.name}
            type="button"
            data-testid={`factor-scheme-load-${scheme.name}`}
            onClick={() => {
              setWeights({ ...scheme.weights });
              setNormalization(scheme.normalization);
              setFilters({ ...scheme.filters });
              setNotice(`已加载本地方案：${scheme.name}`);
            }}
            className="rounded-full border border-slate-200 px-2 py-0.5 text-[11px] text-slate-600 hover:bg-slate-100 dark:border-white/10 dark:text-slate-300 dark:hover:bg-white/[0.06]"
          >
            {scheme.name}
          </button>
        ))}
      </div>

      {data && (
        <p data-testid="factor-coverage" className="mb-2 text-[11px] text-slate-500">
          有效标的 {data.scored_rows.length} · 过滤剔除 {data.filtered_out_count} · 因子覆盖率{" "}
          {FACTOR_ENGINE_NAMES.map((name) => `${FACTOR_ENGINE_LABELS[name]} ${((data.factor_coverage[name] ?? 0) * 100).toFixed(0)}%`).join(" / ")}
        </p>
      )}



      {data && data.scored_rows.length > 0 ? (
        <div className="overflow-x-auto rounded-lg border border-slate-200 dark:border-white/10">
          <table data-testid="factor-lab-table" className="w-full text-xs tabular-nums">
            <thead className="text-slate-500">
              <tr>
                <th className="px-2 py-1 text-right whitespace-nowrap">总分</th>
                <th className="px-2 py-1 text-left whitespace-nowrap">标的</th>
                {FACTOR_ENGINE_NAMES.map((name) => (
                  <th key={name} className="px-2 py-1 text-center whitespace-nowrap">
                    {FACTOR_ENGINE_LABELS[name]}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {data.scored_rows.map((row) => (
                <tr key={row.symbol} className="border-t border-slate-100 dark:border-white/5">
                  <td className="px-2 py-1 text-right font-semibold whitespace-nowrap">
                    {row.total_score.toFixed(2)}
                    {row.rank !== null && row.rank <= 3 && (
                      <span className="ml-1 rounded bg-emerald-100 px-1 text-[10px] text-emerald-700 dark:bg-emerald-500/15 dark:text-emerald-300">
                        Top {row.rank}
                      </span>
                    )}
                    {!row.passed_filters && (
                      <span className="ml-1 text-[10px] text-amber-600">已过滤</span>
                    )}
                  </td>
                  <td className="px-2 py-1 whitespace-nowrap">
                    {row.code ?? row.symbol} {row.name ?? ""}
                  </td>
                  {FACTOR_ENGINE_NAMES.map((name) => {
                    const item = row.factor_breakdown[name];
                    const score = item?.score ?? null;
                    return (
                      <td key={name} className="px-2 py-1">
                        <div className="mx-auto h-1.5 w-16 overflow-hidden rounded bg-slate-100 dark:bg-white/[0.06]">
                          <div
                            className={`h-full rounded ${
                              score === null
                                ? "bg-slate-300"
                                : score >= 0
                                  ? "bg-emerald-500/70"
                                  : "bg-rose-500/60"
                            }`}
                            style={{ width: `${barWidth(score)}%` }}
                          />
                        </div>
                        <div className="text-center text-[10px] text-slate-500">
                          {score === null ? "—" : score.toFixed(2)}
                        </div>
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <p data-testid="factor-lab-empty" className="text-xs text-slate-500">
          暂无评分结果，请调整权重或自选池后运行。
        </p>
      )}
    </section>
  );
}

