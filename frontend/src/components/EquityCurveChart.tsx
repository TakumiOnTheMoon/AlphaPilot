"use client";

import type { EquityPoint } from "@/lib/api";

/** Native SVG equity curve (zero external dependencies); supports strategy + benchmark overlay. */
export function EquityCurveChart({
  points,
  benchmark,
  splitDate,
  height = 220,
}: {
  points: EquityPoint[];
  benchmark?: EquityPoint[];
  splitDate?: string;
  height?: number;
}) {
  if (points.length === 0) {
    return <div className="py-6 text-center text-sm text-slate-500">暂无净值曲线</div>;
  }
  const width = 760;
  const pad = { top: 16, bottom: 24, left: 56, right: 12 };
  const allEquities = [...points.map((p) => p.equity), ...(benchmark ?? []).map((p) => p.equity)];
  const max = Math.max(...allEquities);
  const min = Math.min(...allEquities);
  const range = max - min || 1;
  const plotH = height - pad.top - pad.bottom;
  const plotW = width - pad.left - pad.right;
  const dates = Array.from(new Set([...points.map((p) => p.date), ...(benchmark ?? []).map((p) => p.date)])).sort();
  const x = (d: string) =>
    pad.left + (dates.length === 1 ? plotW / 2 : (dates.indexOf(d) / (dates.length - 1)) * plotW);
  const y = (v: number) => pad.top + ((max - v) / range) * plotH;
  const toPath = (series: EquityPoint[]) =>
    series.map((p, i) => `${i === 0 ? "M" : "L"}${x(p.date).toFixed(1)},${y(p.equity).toFixed(1)}`).join(" ");

  return (
    <div className="w-full overflow-x-auto">
      <div className="mb-1 flex flex-wrap items-center gap-3 text-[11px] text-slate-500">
        <span className="flex items-center gap-1">
          <span className="inline-block h-0.5 w-4 bg-blue-600" /> 策略净值
        </span>
        {benchmark && benchmark.length > 0 && (
          <span className="flex items-center gap-1">
            <span className="inline-block h-0.5 w-4 bg-amber-500" /> 基准净值
          </span>
        )}
        {splitDate && (
          <span className="flex items-center gap-1">
            <span className="inline-block h-3 border-l border-dashed border-slate-500" /> IS / OOS 分界 ({splitDate})
          </span>
        )}
      </div>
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
        {benchmark && benchmark.length > 0 && (
          <path d={toPath(benchmark)} fill="none" stroke="#f59e0b" strokeWidth="1.8" strokeDasharray="5 3" />
        )}
        <path d={toPath(points)} fill="none" stroke="#2563eb" strokeWidth="2" />
        {splitDate && dates.includes(splitDate) && (
          <line
            x1={x(splitDate)}
            x2={x(splitDate)}
            y1={pad.top}
            y2={height - pad.bottom}
            stroke="currentColor"
            strokeWidth="1"
            strokeDasharray="4 4"
            strokeOpacity="0.6"
          />
        )}
        <text x={pad.left} y={height - 6} fontSize="10" fill="currentColor" fillOpacity="0.5">
          {dates[0]}
        </text>
        <text x={width - pad.right} y={height - 6} fontSize="10" textAnchor="end" fill="currentColor" fillOpacity="0.5">
          {dates[dates.length - 1]}
        </text>
      </svg>
    </div>
  );
}
