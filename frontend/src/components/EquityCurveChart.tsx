"use client";

import { useState } from "react";

/** Native SVG equity curve (terminal style): gradient area, benchmark overlay, crosshair tooltip. */
export function EquityCurveChart({
  points,
  benchmark,
  splitDate,
  height = 240,
}: {
  points: Array<{ date: string; equity: number }>;
  benchmark?: Array<{ date: string; equity: number }>;
  splitDate?: string;
  height?: number;
}) {
  const [hoverIndex, setHoverIndex] = useState<number | null>(null);
  if (points.length === 0) {
    return <div className="py-6 text-center text-sm text-slate-500">暂无净值曲线</div>;
  }
  const width = 760;
  const pad = { top: 18, bottom: 26, left: 58, right: 16 };
  const benchPoints = benchmark ?? [];
  const allEquities = [...points.map((p) => p.equity), ...benchPoints.map((p) => p.equity)];
  const max = Math.max(...allEquities);
  const min = Math.min(...allEquities);
  const range = max - min || 1;
  const plotH = height - pad.top - pad.bottom;
  const plotW = width - pad.left - pad.right;
  const dates = Array.from(new Set([...points.map((p) => p.date), ...benchPoints.map((p) => p.date)])).sort();
  const x = (d: string) =>
    pad.left + (dates.length === 1 ? plotW / 2 : (dates.indexOf(d) / (dates.length - 1)) * plotW);
  const y = (v: number) => pad.top + ((max - v) / range) * plotH;
  const toLine = (series: Array<{ date: string; equity: number }>) =>
    series
      .map((p, i) => `${i === 0 ? "M" : "L"}${x(p.date).toFixed(1)},${y(p.equity).toFixed(1)}`)
      .join(" ");
  const toArea = (series: Array<{ date: string; equity: number }>) =>
    `${toLine(series)} L${x(series[series.length - 1].date).toFixed(1)},${(pad.top + plotH).toFixed(1)} L${x(series[0].date).toFixed(1)},${(pad.top + plotH).toFixed(1)} Z`;
  const baseline = pad.top + plotH;
  const hovered = hoverIndex !== null ? points[hoverIndex] : null;
  const benchByDate = new Map(benchPoints.map((p) => [p.date, p.equity]));

  function onMove(event: React.MouseEvent<SVGSVGElement>) {
    const rect = event.currentTarget.getBoundingClientRect();
    if (rect.width <= 0) return;
    const ratio = (((event.clientX - rect.left) / rect.width) * width - pad.left) / plotW;
    const idx = Math.round(ratio * (points.length - 1));
    setHoverIndex(Math.max(0, Math.min(points.length - 1, idx)));
  }

  return (
    <div className="w-full overflow-x-auto">
      <div className="mb-1.5 flex flex-wrap items-center gap-3 text-[11px] text-slate-500 dark:text-slate-400">
        <span className="flex items-center gap-1">
          <span className="inline-block h-0.5 w-4 rounded bg-blue-500" /> 策略净值
        </span>
        {benchPoints.length > 0 && (
          <span className="flex items-center gap-1">
            <span className="inline-block h-0.5 w-4 rounded bg-amber-500/80" /> 基准净值
          </span>
        )}
        {splitDate && (
          <span className="flex items-center gap-1">
            <span className="inline-block h-3 border-l border-dashed border-slate-400" /> IS / OOS 分界 ({splitDate})
          </span>
        )}
      </div>
      <svg
        viewBox={`0 0 ${width} ${height}`}
        role="img"
        aria-label="回测净值曲线"
        className="h-auto w-full min-w-[560px]"
        onMouseMove={onMove}
        onMouseLeave={() => setHoverIndex(null)}
      >
        <defs>
          <linearGradient id="equity-area" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#3b82f6" stopOpacity="0.28" />
            <stop offset="100%" stopColor="#3b82f6" stopOpacity="0" />
          </linearGradient>
        </defs>
        {[0, 0.25, 0.5, 0.75, 1].map((t) => {
          const gy = pad.top + t * plotH;
          return (
            <g key={t}>
              <line x1={pad.left} x2={width - pad.right} y1={gy} y2={gy} stroke="currentColor" strokeOpacity={t === 1 ? 0.18 : 0.1} />
              <text x={pad.left - 8} y={gy + 3.5} fontSize="10" textAnchor="end" fill="currentColor" fillOpacity="0.5" className="tabular-nums">
                {(max - t * range).toFixed(0)}
              </text>
            </g>
          );
        })}
        <path d={toArea(points)} fill="url(#equity-area)" />
        {benchPoints.length > 0 && (
          <path d={toLine(benchPoints)} fill="none" stroke="#94a3b8" strokeWidth="1.6" strokeDasharray="5 3" />
        )}
        <path d={toLine(points)} fill="none" stroke="#3b82f6" strokeWidth="2" strokeLinejoin="round" />
        {splitDate && dates.includes(splitDate) && (
          <g>
            <line x1={x(splitDate)} x2={x(splitDate)} y1={pad.top} y2={baseline} stroke="currentColor" strokeWidth="1" strokeDasharray="4 4" strokeOpacity="0.55" />
            <text x={x(splitDate) + 4} y={pad.top + 10} fontSize="9" fill="currentColor" fillOpacity="0.55">IS / OOS</text>
          </g>
        )}
        {hovered && (
          <g pointerEvents="none">
            <line x1={x(hovered.date)} x2={x(hovered.date)} y1={pad.top} y2={baseline} stroke="currentColor" strokeOpacity="0.25" strokeDasharray="3 3" />
            <circle cx={x(hovered.date)} cy={y(hovered.equity)} r="3.5" fill="#3b82f6" stroke="#fff" strokeWidth="1.5" />
            <rect x={x(hovered.date) > width - 190 ? x(hovered.date) - 180 : x(hovered.date) + 8} y={pad.top + 4} width="172" height={benchByDate.has(hovered.date) ? 50 : 38} rx="6" fill="#0f172a" fillOpacity="0.92" />
            <text x={x(hovered.date) > width - 190 ? x(hovered.date) - 172 : x(hovered.date) + 16} y={pad.top + 18} fontSize="10" fill="#cbd5e1">{hovered.date}</text>
            <text x={x(hovered.date) > width - 190 ? x(hovered.date) - 172 : x(hovered.date) + 16} y={pad.top + 32} fontSize="10" fill="#60a5fa" className="tabular-nums">策略 {hovered.equity.toFixed(2)}</text>
            {benchByDate.has(hovered.date) && (
              <text x={x(hovered.date) > width - 190 ? x(hovered.date) - 172 : x(hovered.date) + 16} y={pad.top + 46} fontSize="10" fill="#fbbf24" className="tabular-nums">基准 {(benchByDate.get(hovered.date) ?? 0).toFixed(2)}</text>
            )}
          </g>
        )}
        <text x={pad.left} y={height - 8} fontSize="10" fill="currentColor" fillOpacity="0.5">{dates[0]}</text>
        <text x={width - pad.right} y={height - 8} fontSize="10" textAnchor="end" fill="currentColor" fillOpacity="0.5">{dates[dates.length - 1]}</text>
      </svg>
    </div>
  );
}
