"use client";

import {
  type MarketRegime,
  type RegimeAnalyzeResponse,
  type RegimeSegment,
} from "@/lib/api";

const REGIME_COLORS: Record<string, string> = {
  bull_low_vol: "bg-emerald-400/60 dark:bg-emerald-500/40",
  bull_high_vol: "bg-teal-400/40 dark:bg-teal-500/30",
  bear_low_vol: "bg-slate-400/40 dark:bg-slate-500/35",
  bear_high_vol: "bg-amber-400/55 dark:bg-amber-500/40",
};

const REGIME_LABELS: Record<string, string> = {
  bull_low_vol: "低波上涨",
  bull_high_vol: "高波上涨",
  bear_low_vol: "低波震荡/阴跌",
  bear_high_vol: "高波恐慌",
};

export function regimeLabel(regime: string | null | undefined): string {
  return regime ? REGIME_LABELS[regime] ?? regime : "暂无数据";
}

/** U13: low-saturation CSS/SVG regime ribbon + current badge + per-regime table. */
export default function RegimeRibbon({
  data,
}: {
  data: RegimeAnalyzeResponse | null;
}) {
  if (!data?.has_regime) {
    return (
      <p data-testid="regime-ribbon-empty" className="text-xs text-slate-500">
        {data?.reason ?? "暂无市场状态数据"}
      </p>
    );
  }
  const segments: RegimeSegment[] = data.segments;
  const total = Math.max(1, segments.reduce((sum, s) => sum + s.days, 0));
  return (
    <div data-testid="regime-ribbon" className="mb-3">
      <div className="mb-1.5 flex flex-wrap items-center gap-2 text-xs">
        <span className="text-slate-500">市场状态</span>
        <span
          data-testid="regime-current-badge"
          className={`rounded-full px-2 py-0.5 text-[11px] ${
            REGIME_COLORS[data.current_regime ?? ""] ?? "bg-slate-200 dark:bg-white/10"
          }`}
        >
          {regimeLabel(data.current_regime)}
        </span>
        {data.defensive_comparison && (
          <span className="text-[11px] tabular-nums text-slate-500">
            高波降仓回撤改善 {data.defensive_comparison.max_drawdown_improvement_pct.toFixed(2)}%
          </span>
        )}
      </div>
      <div
        data-testid="regime-ribbon-bar"
        className="flex h-3 w-full overflow-hidden rounded bg-slate-100 dark:bg-white/[0.06]"
        title="历史市场状态区间（低饱和色带）"
      >
        {segments.map((seg, idx) => (
          <div
            key={`${seg.start}-${idx}`}
            className={REGIME_COLORS[seg.regime] ?? "bg-slate-400/40"}
            style={{ width: `${(seg.days / total) * 100}%` }}
            title={`${seg.start} ~ ${seg.end} · ${regimeLabel(seg.regime)} (${seg.days}日)`}
          />
        ))}
      </div>
      <div className="mt-1 flex flex-wrap gap-2 text-[10px] text-slate-500">
        {Object.entries(REGIME_LABELS).map(([key, label]) => (
          <span key={key} className="inline-flex items-center gap-1">
            <span className={`inline-block h-2 w-2 rounded-sm ${REGIME_COLORS[key]}`} />
            {label}
          </span>
        ))}
      </div>
      {data.attribution_by_regime && (
        <table data-testid="regime-attribution-table" className="mt-2 w-full text-xs tabular-nums">
          <thead className="text-slate-500">
            <tr>
              <th className="px-2 py-1 text-left">状态</th>
              <th className="px-2 py-1 text-right">天数</th>
              <th className="px-2 py-1 text-right">占比</th>
              <th className="px-2 py-1 text-right">累计收益</th>
              <th className="px-2 py-1 text-right">夏普</th>
              <th className="px-2 py-1 text-right">最大回撤</th>
            </tr>
          </thead>
          <tbody>
            {Object.entries(data.attribution_by_regime).map(([key, v]) => (
              <tr key={key} className="border-t border-slate-100 dark:border-white/5">
                <td className="px-2 py-1">{regimeLabel(key as MarketRegime)}</td>
                <td className="px-2 py-1 text-right">{v.days}</td>
                <td className="px-2 py-1 text-right">{v.share_pct.toFixed(1)}%</td>
                <td className="px-2 py-1 text-right">{v.cumulative_return_pct.toFixed(2)}%</td>
                <td className="px-2 py-1 text-right">{v.sharpe_ratio.toFixed(2)}</td>
                <td className="px-2 py-1 text-right">{v.max_drawdown_pct.toFixed(2)}%</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}
