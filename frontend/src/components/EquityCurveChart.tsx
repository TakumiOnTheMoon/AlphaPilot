"use client";

import type { EquityPoint } from "@/lib/api";

/** Native SVG equity curve (no external chart dependency). */
export function EquityCurveChart({ points, height = 220 }: { points: EquityPoint[]; height?: number }) {
  if (points.length === 0) {
    return <div className="py-6 text-center text-sm text-slate-500">暂无净值曲线</div>;
  }
  const width = 760;
  const pad = { top: 16, bottom: 24, left: 56, right: 12 };
  const equities = points.map((p) => p.equity);
  const max = Math.max(...equities);
  const min = Math.min(...equities);
  const range = max - min || 1;
  const plotH = height - pad.top - pad.bottom;
  const plotW = width - pad.left - pad.right;
  const x = (i: number) => pad.left + (points.length === 1 ? plotW / 2 : (i / (points.length - 1)) * plotW);
  const y = (v: number) => pad.top + ((max - v) / range) * plotH;
  const path = points.map((p, i) => `${i === 0 ? "M" : "L"}${x(i).toFixed(1)},${y(p.equity).toFixed(1)}`).join(" ");

  return (
    <div className="w-full overflow-x-auto">
      <svg
        viewBox={`0 0 ${width} ${height}`}
        role="img"
        aria-label="回测净值曲线"
        className="h-auto w-full min-w-[560px]"
      >
        {[0, 0.5, 1].map((t) => {
          const gy = pad.top + t * plotH;
          return (
            <g key={t}>
              <line x1={pad.left} x2={width - pad.right} y1={gy} y2={gy} stroke="currentColor" strokeOpacity="0.1" />
              <text x={4} y={gy + 4} fontSize="10" fill="currentColor" fillOpacity="0.5">
                {(max - t * range).toFixed(0)}
              </text>
            </g>
          );
        })}
        <path d={path} fill="none" stroke="#2563eb" strokeWidth="2" />
        <text x={pad.left} y={height - 6} fontSize="10" fill="currentColor" fillOpacity="0.5">
          {points[0].date}
        </text>
        <text x={width - pad.right} y={height - 6} fontSize="10" textAnchor="end" fill="currentColor" fillOpacity="0.5">
          {points[points.length - 1].date}
        </text>
      </svg>
    </div>
  );
}
