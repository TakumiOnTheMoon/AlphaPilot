"use client";

import { useState } from "react";
import type { BacktestCompareCurve } from "@/lib/api";

const LINE_COLORS = ["#3b82f6", "#f59e0b", "#10b981", "#8b5cf6"];

/** Phase S: native SVG multi-line normalized equity comparison with hover alignment. */
export default function BacktestCompareChart({ curves }: { curves: BacktestCompareCurve[] }) {
  const [hoverIndex, setHoverIndex] = useState<number | null>(null);
  if (curves.length === 0 || curves.every((c) => c.points.length === 0)) {
    return (
      <div data-testid="compare-chart-empty" className="py-6 text-center text-xs text-slate-500">
        暂无可对比的归一化净值曲线
      </div>
    );
  }
  const width = 760;
  const height = 260;
  const pad = { top: 18, bottom: 26, left: 56, right: 16 };
  const plotW = width - pad.left - pad.right;
  const plotH = height - pad.top - pad.bottom;
  const dates = curves[0].points.map((p) => p.date);
  const allValues = curves.flatMap((c) => c.points.map((p) => p.value));
  let min = Math.min(...allValues);
  let max = Math.max(...allValues);
  if (!Number.isFinite(min) || !Number.isFinite(max)) {
    min = 0;
    max = 1;
  }
  if (max - min < 1e-9) {
    max += 0.1;
    min = Math.max(0, min - 0.1);
  }
  const x = (idx: number) => pad.left + (dates.length <= 1 ? plotW / 2 : (idx / (dates.length - 1)) * plotW);
  const y = (value: number) => pad.top + ((max - value) / (max - min)) * plotH;
  const line = (points: { value: number }[]) =>
    points.map((p, i) => `${i === 0 ? "M" : "L"}${x(i).toFixed(1)},${y(p.value).toFixed(1)}`).join(" ");
  function onMove(event: React.MouseEvent<SVGSVGElement>) {
    const rect = event.currentTarget.getBoundingClientRect();
    if (rect.width <= 0 || dates.length === 0) return;
    const ratio = (((event.clientX - rect.left) / rect.width) * width - pad.left) / plotW;
    const idx = Math.round(ratio * (dates.length - 1));
    setHoverIndex(Math.max(0, Math.min(dates.length - 1, idx)));
  }
  const hoverDate = hoverIndex !== null ? dates[hoverIndex] : null;
  const tooltipX = hoverIndex !== null && x(hoverIndex) > width - 190 ? x(hoverIndex) - 184 : x(hoverIndex ?? 0) + 8;

  return (
    <div data-testid="compare-chart" className="w-full overflow-x-auto">
      <div className="mb-1.5 flex flex-wrap items-center gap-3 text-[11px] text-slate-500 dark:text-slate-400">
        {curves.map((curve, idx) => (
          <span key={curve.run_id} className="flex items-center gap-1">
            <span className="inline-block h-0.5 w-4 rounded" style={{ backgroundColor: LINE_COLORS[idx % LINE_COLORS.length] }} />
            #{curve.run_id} {curve.code} {curve.strategy_name}
          </span>
        ))}
      </div>
      <svg
        role="img"
        aria-label="策略横向对比净值图"
        viewBox={`0 0 ${width} ${height}`}
        className="h-auto w-full min-w-[560px]"
        onMouseMove={onMove}
        onMouseLeave={() => setHoverIndex(null)}
      >
        {[0, 0.25, 0.5, 0.75, 1].map((t) => {
          const gy = pad.top + t * plotH;
          return (
            <g key={t}>
              <line x1={pad.left} x2={width - pad.right} y1={gy} y2={gy} stroke="currentColor" strokeOpacity={t === 1 ? 0.18 : 0.1} />
              <text x={pad.left - 8} y={gy + 3.5} fontSize="10" textAnchor="end" fill="currentColor" fillOpacity="0.5" className="tabular-nums">
                {(max - t * (max - min)).toFixed(2)}
              </text>
            </g>
          );
        })}
        {curves.map((curve, idx) => (
          <path
            key={curve.run_id}
            data-testid={`compare-line-${curve.run_id}`}
            d={line(curve.points)}
            fill="none"
            stroke={LINE_COLORS[idx % LINE_COLORS.length]}
            strokeWidth="2"
            strokeLinejoin="round"
          />
        ))}
        {hoverIndex !== null && hoverDate && (
          <g pointerEvents="none">
            <line x1={x(hoverIndex)} x2={x(hoverIndex)} y1={pad.top} y2={pad.top + plotH} stroke="currentColor" strokeOpacity="0.25" strokeDasharray="3 3" />
            {curves.map((curve, idx) => {
              const point = curve.points[hoverIndex];
              if (!point) return null;
              return (
                <circle key={curve.run_id} cx={x(hoverIndex)} cy={y(point.value)} r="3" fill={LINE_COLORS[idx % LINE_COLORS.length]} stroke="#fff" strokeWidth="1.2" />
              );
            })}
            <rect x={tooltipX} y={pad.top + 4} width="176" height={22 + curves.length * 14} rx="6" fill="#0f172a" fillOpacity="0.92" />
            <text x={tooltipX + 8} y={pad.top + 18} fontSize="10" fill="#cbd5e1">{hoverDate}</text>
            {curves.map((curve, idx) => {
              const point = curve.points[hoverIndex];
              return (
                <text key={curve.run_id} x={tooltipX + 8} y={pad.top + 32 + idx * 14} fontSize="10" fill={LINE_COLORS[idx % LINE_COLORS.length]} className="tabular-nums">
                  #{curve.run_id} {point ? point.value.toFixed(4) : "--"}
                </text>
              );
            })}
          </g>
        )}
        <text x={pad.left} y={height - 8} fontSize="10" fill="currentColor" fillOpacity="0.5">{dates[0]}</text>
        <text x={width - pad.right} y={height - 8} fontSize="10" textAnchor="end" fill="currentColor" fillOpacity="0.5">{dates[dates.length - 1]}</text>
      </svg>
    </div>
  );
}
