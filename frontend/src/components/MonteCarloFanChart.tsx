"use client";

import type { MonteCarloResponse } from "@/lib/api";

/** U20: pure SVG quantile fan chart (P10-P90 outer band, P25-P75 inner band, P50 median). */
export default function MonteCarloFanChart({ data }: { data: MonteCarloResponse }) {
  const w = 720;
  const h = 220;
  const pad = { l: 52, r: 12, t: 12, b: 24 };
  const iw = w - pad.l - pad.r;
  const ih = h - pad.t - pad.b;
  const all = [...data.p10_curve, ...data.p90_curve];
  const lo = Math.min(...all);
  const hi = Math.max(...all);
  const span = hi - lo || 1;
  const n = Math.max(1, data.p50_curve.length - 1);
  const x = (i: number) => pad.l + (i / n) * iw;
  const y = (v: number) => pad.t + ih - ((v - lo) / span) * ih;
  const band = (upper: number[], lower: number[]) =>
    `${upper.map((v, i) => `${x(i)},${y(v)}`).join(" ")} ${lower
      .map((v, i) => `${x(lower.length - 1 - i)},${y(lower[lower.length - 1 - i])}`)
      .join(" ")}`;
  const line = (curve: number[]) => curve.map((v, i) => `${x(i)},${y(v)}`).join(" ");
  return (
    <div data-testid="monte-carlo-fan-chart">
      <svg viewBox={`0 0 ${w} ${h}`} className="w-full" role="img" aria-label="蒙特卡洛置信锥">
        <polygon points={band(data.p90_curve, data.p10_curve)} fill="rgba(59,130,246,0.12)" />
        <polygon points={band(data.p75_curve, data.p25_curve)} fill="rgba(59,130,246,0.24)" />
        <polyline points={line(data.p50_curve)} fill="none" stroke="#2563eb" strokeWidth={1.8} />
        {[0, 0.5, 1].map((f) => (
          <g key={f}>
            <line
              x1={pad.l}
              x2={w - pad.r}
              y1={pad.t + ih * f}
              y2={pad.t + ih * f}
              stroke="currentColor"
              strokeOpacity={0.08}
              strokeDasharray="3 3"
            />
            <text x={4} y={pad.t + ih * f + 4} fontSize={10} className="fill-slate-400 tabular-nums">
              {(hi - span * f).toFixed(0)}
            </text>
          </g>
        ))}
        <text x={pad.l} y={h - 4} fontSize={10} className="fill-slate-400 tabular-nums">T+0</text>
        <text x={w - pad.r - 30} y={h - 4} fontSize={10} className="fill-slate-400 tabular-nums">
          T+{data.horizon_days}
        </text>
      </svg>
      <div className="flex flex-wrap gap-3 text-[10px] text-slate-500 tabular-nums">
        <span>外带 P10–P90</span>
        <span>内带 P25–P75</span>
        <span>中位 P50 · 期末中位收益 {data.median_terminal_return.toFixed(2)}%</span>
      </div>
    </div>
  );
}
