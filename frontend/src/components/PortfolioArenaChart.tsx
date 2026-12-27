"use client";

import { useState } from "react";
import type { PortfolioCompareResponse } from "@/lib/api";

const PALETTE = ["#2563eb", "#059669", "#d97706", "#7c3aed"];

/** U21: pure SVG multi-line portfolio arena chart with hover legend + KPI table. */
export default function PortfolioArenaChart({ data }: { data: PortfolioCompareResponse }) {
  const [hover, setHover] = useState<number | null>(null);
  const w = 720;
  const h = 220;
  const pad = { l: 46, r: 12, t: 12, b: 24 };
  const iw = w - pad.l - pad.r;
  const ih = h - pad.t - pad.b;
  const curves = data.strategies.map((s) => s.curve);
  const all = curves.flat();
  const lo = Math.min(...all, 1);
  const hi = Math.max(...all, 1);
  const span = hi - lo || 1;
  const n = Math.max(1, (data.strategies[0]?.curve.length ?? 1) - 1);
  const x = (i: number) => pad.l + (i / n) * iw;
  const y = (v: number) => pad.t + ih - ((v - lo) / span) * ih;
  return (
    <div data-testid="portfolio-arena-chart">
      <div data-testid="portfolio-arena-legend" className="mb-2 flex flex-wrap gap-3 text-[11px] tabular-nums">
        {data.strategies.map((s, i) => (
          <button
            key={s.name}
            type="button"
            onMouseEnter={() => setHover(i)}
            onMouseLeave={() => setHover(null)}
            onClick={() => setHover(hover === i ? null : i)}
            className={`flex items-center gap-1 rounded px-1.5 py-0.5 ${
              hover === i ? "bg-slate-100 dark:bg-white/10" : ""
            }`}
          >
            <span className="inline-block h-2 w-2 rounded-full" style={{ background: PALETTE[i % PALETTE.length] }} />
            {s.name}
          </button>
        ))}
      </div>
      <svg viewBox={`0 0 ${w} ${h}`} className="w-full" role="img" aria-label="多策略组合净值对比">
        {[0, 0.5, 1].map((f) => (
          <g key={f}>
            <line x1={pad.l} x2={w - pad.r} y1={pad.t + ih * f} y2={pad.t + ih * f} stroke="currentColor" strokeOpacity={0.08} strokeDasharray="3 3" />
            <text x={4} y={pad.t + ih * f + 4} fontSize={10} className="fill-slate-400 tabular-nums">
              {(hi - span * f).toFixed(2)}
            </text>
          </g>
        ))}
        {curves.map((curve, i) => (
          <polyline
            key={data.strategies[i].name}
            points={curve.map((v, t) => `${x(t)},${y(v)}`).join(" ")}
            fill="none"
            stroke={PALETTE[i % PALETTE.length]}
            strokeWidth={hover === i ? 2.4 : hover === null ? 1.5 : 0.9}
            strokeOpacity={hover === null || hover === i ? 1 : 0.35}
          />
        ))}
      </svg>
      <table data-testid="portfolio-arena-table" className="mt-2 w-full text-xs tabular-nums">
        <thead className="text-slate-500">
          <tr>
            <th className="px-2 py-1 text-left">策略</th>
            <th className="px-2 py-1 text-right">总收益</th>
            <th className="px-2 py-1 text-right">夏普</th>
            <th className="px-2 py-1 text-right">最大回撤</th>
            <th className="px-2 py-1 text-right">年化波动</th>
          </tr>
        </thead>
        <tbody>
          {data.comparison_table.map((row) => (
            <tr key={row.name} className="border-t border-slate-100 dark:border-white/5">
              <td className="px-2 py-1">{row.name}</td>
              <td className="px-2 py-1 text-right">{row.total_return_pct.toFixed(2)}%</td>
              <td className="px-2 py-1 text-right">{row.sharpe_ratio.toFixed(2)}</td>
              <td className="px-2 py-1 text-right">{row.max_drawdown_pct.toFixed(2)}%</td>
              <td className="px-2 py-1 text-right">{(row.annualized_vol_pct ?? 0).toFixed(2)}%</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
