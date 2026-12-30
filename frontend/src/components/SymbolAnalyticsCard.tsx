"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import FactorRadarChart, { type RadarAxis } from "@/components/FactorRadarChart";
import {
  ApiError,
  fetchAnalyticsSnapshotDiff,
  fetchSymbolAnalyticsHistory,
  saveSymbolAnalyticsSnapshot,
  type AnalyticsSnapshotDiffResponse,
  type SymbolAnalyticsHistoryResponse,
  type SymbolAnalyticsSnapshot,
} from "@/lib/api";

function errText(err: unknown): string {
  return err instanceof ApiError ? `${err.code}: ${err.message}` : "unknown error";
}

function fmt(value: number | null | undefined, digits = 2): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  return value.toFixed(digits);
}

function fmtPct(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  return `${value.toFixed(2)}%`;
}

const ALIGNMENT_LABEL: Record<string, string> = {
  bullish: "多头排列",
  bearish: "空头排列",
  mixed: "均线纠缠",
};

type TrendMetric = "trend_score" | "sharpe_ratio" | "annualized_volatility_pct";

const TREND_METRICS: { key: TrendMetric; label: string }[] = [
  { key: "trend_score", label: "趋势评分" },
  { key: "sharpe_ratio", label: "夏普比率" },
  { key: "annualized_volatility_pct", label: "年化波动率" },
];

/** Phase W/X: per-symbol analytics snapshot card (latest metrics + save + trend + history). */
export default function SymbolAnalyticsCard({ securityId }: { securityId: number }) {
  const [history, setHistory] = useState<SymbolAnalyticsHistoryResponse | null>(null);
  const [latest, setLatest] = useState<SymbolAnalyticsSnapshot | null>(null);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [benchmark, setBenchmark] = useState("");
  const [trendMetric, setTrendMetric] = useState<TrendMetric>("trend_score");
  const [diff, setDiff] = useState<AnalyticsSnapshotDiffResponse | null>(null);

  const loadHistory = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [res, diffRes] = await Promise.all([
        fetchSymbolAnalyticsHistory(securityId, 30, "asc"),
        fetchAnalyticsSnapshotDiff(securityId).catch(() => null),
      ]);
      setHistory(res);
      setDiff(diffRes);
      const items = res.items ?? [];
      setLatest(items.length > 0 ? items[items.length - 1] : null);
    } catch (err) {
      setError(errText(err));
    } finally {
      setLoading(false);
    }
  }, [securityId]);

  useEffect(() => {
    void loadHistory();
  }, [loadHistory]);

  async function onSave() {
    setSaving(true);
    setError(null);
    try {
      const snap = await saveSymbolAnalyticsSnapshot(securityId, benchmark.trim() || undefined);
      setLatest(snap);
      await loadHistory();
    } catch (err) {
      setError(errText(err));
    } finally {
      setSaving(false);
    }
  }

  const m = latest?.metrics_json;
  const clampRadar = (v: number | null | undefined) =>
    typeof v === "number" && Number.isFinite(v) ? Math.max(0, Math.min(100, v)) : 0;
  const radarAxes: RadarAxis[] = m
    ? [
        { key: "trend", label: "趋势评分", value: clampRadar(m.trend_score), raw: fmt(m.trend_score) },
        {
          key: "sharpe",
          label: "夏普映射",
          value: clampRadar(m.sharpe_ratio === null || m.sharpe_ratio === undefined ? null : ((m.sharpe_ratio + 2) / 4) * 100),
          raw: fmt(m.sharpe_ratio),
        },
        {
          key: "vol",
          label: "波动控制",
          value: clampRadar(m.annualized_volatility_pct === null || m.annualized_volatility_pct === undefined ? null : 100 - m.annualized_volatility_pct),
          raw: fmtPct(m.annualized_volatility_pct),
        },
        { key: "rsi", label: "RSI(14)", value: clampRadar(m.rsi_14), raw: fmt(m.rsi_14) },
        {
          key: "bollinger",
          label: "布林位置",
          value: clampRadar(m.bollinger_position === null || m.bollinger_position === undefined ? null : m.bollinger_position * 100),
          raw: fmt(m.bollinger_position, 3),
        },
      ]
    : [];
  const items = history?.items ?? [];
  const trendSeries = useMemo(
    () =>
      items.map((it) => ({
        date: it.as_of_date,
        value: it.metrics_json[trendMetric] as number | null | undefined,
      })),
    [items, trendMetric],
  );


  return (
    <section
      data-testid="symbol-analytics-card"
      className="mb-6 rounded-xl border border-slate-200 p-4 dark:border-white/10"
    >
      <div className="mb-2 flex flex-wrap items-center gap-2">
        <h2 className="text-lg font-medium">分析快照</h2>
        <span className="rounded bg-amber-100 px-2 py-0.5 text-xs font-medium text-amber-800 dark:bg-amber-900 dark:text-amber-200">
          研究辅助 · 不构成投资建议
        </span>
        <button
          type="button"
          data-testid="save-analytics-snapshot"
          onClick={() => void onSave()}
          disabled={saving}
          className="ml-auto rounded bg-slate-900 px-3 py-1.5 text-xs text-white disabled:opacity-40 dark:bg-slate-100 dark:text-slate-900"
        >
          {saving ? "保存中…" : "保存当前快照"}
        </button>
      </div>

      <div className="mb-2 flex flex-wrap items-center gap-2">
        <label className="text-xs text-slate-500" htmlFor="analytics-benchmark">
          基准代码（可选）
        </label>
        <input
          id="analytics-benchmark"
          data-testid="analytics-benchmark"
          value={benchmark}
          onChange={(e) => setBenchmark(e.target.value)}
          placeholder="如 000001 / 510300"
          className="w-40 rounded border border-slate-300 px-2 py-1 text-xs dark:border-white/10 dark:bg-white/[0.04]"
        />
        <span className="text-[11px] text-slate-500">
          提供基准后计算 Beta / 相关系数 / 年化 Alpha（需 ≥20 个共同交易日）
        </span>
      </div>

      {error && (
        <p data-testid="analytics-error" className="mb-2 text-xs text-red-600 dark:text-red-400">
          {error}
        </p>
      )}

      {loading && !latest && (
        <div data-testid="analytics-skeleton" className="grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-6">
          {Array.from({ length: 6 }).map((_, i) => (
            <div
              key={i}
              className="h-14 animate-pulse rounded-lg border border-slate-200 bg-slate-100 dark:border-white/10 dark:bg-white/[0.04]"
            />
          ))}
        </div>
      )}

      {m ? (
        <>
          <p data-testid="analytics-as-of" className="mb-2 text-xs text-slate-500">
            截至 {latest?.as_of_date} · {m.bar_count} 个交易日 · 数据源 {latest?.data_source}
            {latest?.benchmark_symbol ? ` · 基准 ${latest.benchmark_symbol}` : ""}
          </p>
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-3 sm:gap-3 lg:grid-cols-6">
            <Metric label="年化波动率" value={fmtPct(m.annualized_volatility_pct)} />
            <Metric
              label="Beta"
              value={fmt(m.beta, 3)}
              hint="相对基准的敏感度；未提供基准或重叠不足时显示 —"
            />
            <Metric label="夏普比率" value={fmt(m.sharpe_ratio)} />
            <Metric label="最大回撤" value={fmtPct(m.max_drawdown_pct)} />
            <Metric
              label="均线排列"
              value={m.ma_alignment ? (ALIGNMENT_LABEL[m.ma_alignment] ?? m.ma_alignment) : "—"}
            />
            <Metric label="RSI(14)" value={fmt(m.rsi_14)} />
            <Metric label="布林位置" value={fmt(m.bollinger_position, 3)} />
            <Metric label="趋势评分" value={fmt(m.trend_score)} />
            <Metric
              label="年化 Alpha"
              value={fmtPct(latest?.alpha_annualized ?? null)}
              hint="相对基准的简化年化超额收益；需提供基准"
            />
            <Metric
              label="基准相关系数"
              value={fmt(latest?.correlation_to_benchmark ?? null, 3)}
              hint="日收益相对基准的皮尔逊相关系数"
            />
            <Metric label="最新收盘" value={fmt(m.last_close)} />
            <Metric label="MA20" value={fmt(m.ma20)} />
          </div>
          {latest?.notice && (
            <p className="mt-2 text-[11px] text-slate-500">{latest.notice}</p>
          )}
          <div className="mt-3 flex flex-wrap items-center gap-4">
            <FactorRadarChart
              axes={radarAxes}
              score={m.trend_score}
              title="五维分析快照"
              data-testid="analytics-factor-radar"
            />
            <p className="max-w-xs text-[11px] text-slate-500">
              五维研究视图由本地快照指标归一化映射（夏普按 [-2, 2] 映射至 0~100，波动控制 = 100 − 年化波动率%），
              仅作形态对比，非预测或买卖建议。
            </p>
          </div>
        </>
      ) : (
        !loading && (
          <div data-testid="analytics-empty" className="text-sm text-slate-500">
            <p>暂无分析快照，可输入可选基准后基于本地可信日线生成。</p>
            <button
              type="button"
              data-testid="generate-analytics-snapshot"
              onClick={() => void onSave()}
              disabled={saving}
              className="mt-2 rounded border border-slate-300 px-3 py-1 text-xs hover:bg-slate-100 disabled:opacity-40 dark:border-white/10 dark:hover:bg-white/[0.06]"
            >
              {saving ? "生成中…" : "立即生成快照"}
            </button>
          </div>
        )
      )}

      {items.length > 1 && (
        <div className="mt-4">
          <div className="mb-1 flex flex-wrap items-center gap-2">
            <h3 className="text-sm font-medium">快照趋势</h3>
            <div className="flex gap-1">
              {TREND_METRICS.map((tm) => (
                <button
                  key={tm.key}
                  type="button"
                  data-testid={`trend-metric-${tm.key}`}
                  onClick={() => setTrendMetric(tm.key)}
                  className={`rounded px-2 py-0.5 text-xs ${
                    trendMetric === tm.key
                      ? "bg-slate-900 text-white dark:bg-slate-100 dark:text-slate-900"
                      : "border border-slate-300 dark:border-white/10"
                  }`}
                >
                  {tm.label}
                </button>
              ))}
            </div>
          </div>
          <TrendChart points={trendSeries} />
        </div>
      )}

      {items.length > 0 && (
        <div className="mt-4">
          <h3 className="mb-1 text-sm font-medium">历史对比（近 {items.length} 条）</h3>
          <div className="overflow-x-auto rounded-lg border border-slate-200 dark:border-white/10">
            <table className="w-full text-xs">
              <thead className="text-slate-500">
                <tr>
                  <th className="px-2 py-1 text-left">日期</th>
                  <th className="px-2 py-1 text-right">波动率</th>
                  <th className="px-2 py-1 text-right">夏普</th>
                  <th className="px-2 py-1 text-right">回撤</th>
                  <th className="px-2 py-1 text-right">RSI</th>
                  <th className="px-2 py-1 text-right">趋势分</th>
                </tr>
              </thead>
              <tbody className="tabular-nums">
                {items.map((it) => (
                  <tr key={it.id} className="border-t border-slate-100 dark:border-white/5">
                    <td className="px-2 py-1">{it.as_of_date}</td>
                    <td className="px-2 py-1 text-right">
                      {fmtPct(it.metrics_json.annualized_volatility_pct)}
                    </td>
                    <td className="px-2 py-1 text-right">{fmt(it.metrics_json.sharpe_ratio)}</td>
                    <td className="px-2 py-1 text-right">
                      {fmtPct(it.metrics_json.max_drawdown_pct)}
                    </td>
                    <td className="px-2 py-1 text-right">{fmt(it.metrics_json.rsi_14)}</td>
                    <td className="px-2 py-1 text-right">{fmt(it.metrics_json.trend_score)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {diff?.has_diff && (
        <div
          data-testid="analytics-diff-bar"
          className="mt-3 flex flex-wrap items-center gap-2 border-t border-slate-200 pt-2 text-xs dark:border-white/10"
        >
          <span className="font-medium text-slate-500">较上期变化</span>
          <DiffPill label="趋势" value={diff.delta.trend_score} digits={1} />
          <DiffPill label="夏普" value={diff.delta.sharpe} digits={2} />
          <DiffPill label="波动率" value={diff.delta.annualized_volatility} digits={1} suffix="%" />
          <DiffPill label="回撤" value={diff.delta.max_drawdown} digits={1} suffix="%" />
          <DiffPill label="Beta" value={diff.delta.beta} digits={2} />
          <span className="ml-auto text-[11px] text-slate-400">
            {diff.from_date} → {diff.to_date}
          </span>
        </div>
      )}
    </section>
  );
}

function DiffPill({
  label,
  value,
  digits,
  suffix = "",
}: {
  label: string;
  value: number | null | undefined;
  digits: number;
  suffix?: string;
}) {
  const cls =
    value === null || value === undefined
      ? "text-slate-400"
      : value > 0
        ? "text-emerald-600 dark:text-emerald-400"
        : value < 0
          ? "text-red-500 dark:text-red-400"
          : "";
  return (
    <span className="rounded-full bg-slate-100 px-2 py-0.5 tabular-nums dark:bg-white/10">
      <span className="text-slate-500">{label}</span>{" "}
      <span className={cls}>
        {value === null || value === undefined
          ? "—"
          : `${value > 0 ? "+" : ""}${value.toFixed(digits)}${suffix}`}
      </span>
    </span>
  );
}

function Metric({ label, value, hint }: { label: string; value: string; hint?: string }) {
  const missing = value === "—";
  return (
    <div
      className="min-w-0 rounded-lg border border-slate-200 p-2 dark:border-white/10"
      title={hint ?? (missing ? "当前指标暂无数据（可能缺少基准或样本不足）" : undefined)}
      data-hint={hint}
    >
      <div className="truncate text-xs text-slate-500">{label}</div>
      <div className={`mt-0.5 truncate font-semibold tabular-nums ${missing ? "text-slate-400" : ""}`}>
        {value}
      </div>
    </div>
  );
}

function TrendChart({
  points,
}: {
  points: { date: string; value: number | null | undefined }[];
}) {
  const valid = points.filter((p) => typeof p.value === "number") as {
    date: string;
    value: number;
  }[];
  const width = 640;
  const height = 148;
  const pad = 28;
  if (valid.length < 2) {
    return (
      <p data-testid="trend-chart-empty" className="text-xs text-slate-500">
        数据点不足，无法绘制趋势。
      </p>
    );
  }
  const values = valid.map((p) => p.value);
  const minV = Math.min(...values);
  const maxV = Math.max(...values);
  const span = maxV - minV || 1;
  const stepX = (width - pad * 2) / (valid.length - 1);
  const coords = valid.map((p, i) => {
    const x = pad + i * stepX;
    const y = height - pad - ((p.value - minV) / span) * (height - pad * 2);
    return { x, y, ...p };
  });
  const path = coords.map((c, i) => `${i === 0 ? "M" : "L"}${c.x.toFixed(1)},${c.y.toFixed(1)}`).join(" ");
  return (
    <div data-testid="trend-chart" className="rounded-lg border border-slate-200 p-2 dark:border-white/10">
      <svg viewBox={`0 0 ${width} ${height}`} className="w-full" role="img" aria-label="快照趋势折线图">
        <line x1={pad} y1={height - pad} x2={width - pad} y2={height - pad} stroke="currentColor" strokeOpacity={0.15} />
        <line x1={pad} y1={pad} x2={pad} y2={height - pad} stroke="currentColor" strokeOpacity={0.15} />
        <path d={path} fill="none" stroke="#2563eb" strokeWidth={2} />
        {coords.map((c) => (
          <circle key={c.date} cx={c.x} cy={c.y} r={2.5} fill="#2563eb">
            <title>
              {c.date}: {c.value.toFixed(3)}
            </title>
          </circle>
        ))}
        <text x={pad} y={pad - 6} fontSize={10} fill="currentColor" fillOpacity={0.6}>
          {maxV.toFixed(2)}
        </text>
        <text x={pad} y={height - 6} fontSize={10} fill="currentColor" fillOpacity={0.6}>
          {minV.toFixed(2)}
        </text>
      </svg>
    </div>
  );
}
