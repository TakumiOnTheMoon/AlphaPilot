"use client";

import type { FanPoint } from "@/lib/api";

/** Phase S: native SVG Monte Carlo confidence fan (5%~95% / 25%~75% + median). */
export default function FanChart({
  points,
  initialEquity,
  terminal,
}: {
  points: FanPoint[];
  initialEquity?: number;
  terminal?: Record<string, number>;
}) {
  if (points.length === 0) {
    return (
      <div data-testid="fan-chart-empty" className="py-6 text-center text-xs text-slate-500">
        暂无蒙特卡洛路径（需要至少 1 个有效日收益）
      </div>
    );
  }
  const width = 760;
  const height = 250;
  const pad = { top: 18, bottom: 26, left: 62, right: 20 };
  const plotW = width - pad.left - pad.right;
  const plotH = height - pad.top - pad.bottom;
  const allValues = points.flatMap((p) => [p.p5, p.p95]);
  if (initialEquity) allValues.push(initialEquity);
  let min = Math.min(...allValues);
  let max = Math.max(...allValues);
  if (!Number.isFinite(min) || !Number.isFinite(max)) {
    min = 0;
    max = 1;
  }
  if (max - min < 1e-9) {
    max += 1;
    min = Math.max(0, min - 1);
  }
  const lastIndex = points.length - 1;
  const x = (i: number) => pad.left + (lastIndex === 0 ? plotW / 2 : (i / lastIndex) * plotW);
  const y = (v: number) => pad.top + ((max - v) / (max - min)) * plotH;
  const pathFor = (getter: (p: FanPoint) => number) =>
    points.map((p, i) => `${i === 0 ? "M" : "L"}${x(p.index).toFixed(1)},${y(getter(p)).toFixed(1)}`).join(" ");
  const band = (upper: (p: FanPoint) => number, lower: (p: FanPoint) => number) => {
    const up = points.map((p, i) => `${i === 0 ? "M" : "L"}${x(p.index).toFixed(1)},${y(upper(p)).toFixed(1)}`).join(" ");
    const down = [...points]
      .reverse()
      .map((p) => `L${x(p.index).toFixed(1)},${y(lower(p)).toFixed(1)}`)
      .join(" ");
    return `${up} ${down} Z`;
  };
  const terminalLine = terminal
    ? `5% ${terminal.p5?.toFixed(2) ?? "--"} · 50% ${terminal.p50?.toFixed(2) ?? "--"} · 95% ${terminal.p95?.toFixed(2) ?? "--"}`
    : "";

  return (
    <div data-testid="fan-chart">
      <div className="mb-1.5 flex flex-wrap items-center gap-3 text-[11px] text-slate-500 dark:text-slate-400">
        <span className="flex items-center gap-1">
          <span className="inline-block h-3 w-4 rounded-sm bg-blue-500/15" /> 5%~95% 区间
        </span>
        <span className="flex items-center gap-1">
          <span className="inline-block h-3 w-4 rounded-sm bg-blue-500/30" /> 25%~75% 区间
        </span>
        <span className="flex items-center gap-1">
          <span className="inline-block h-0.5 w-4 bg-blue-500" /> 中位数路径
        </span>
      </div>
      <svg
        role="img"
        aria-label="蒙特卡洛扇形图"
        viewBox={`0 0 ${width} ${height}`}
        className="h-auto w-full min-w-[560px]"
      >
        {[0, 0.25, 0.5, 0.75, 1].map((t) => {
          const gy = pad.top + t * plotH;
          return (
            <g key={t}>
              <line
                x1={pad.left}
                x2={width - pad.right}
                y1={gy}
                y2={gy}
                stroke="currentColor"
                strokeOpacity={t === 1 ? 0.18 : 0.1}
              />
              <text
                x={pad.left - 8}
                y={gy + 3.5}
                fontSize="10"
                textAnchor="end"
                fill="currentColor"
                fillOpacity="0.5"
                className="tabular-nums"
              >
                {(max - t * (max - min)).toFixed(0)}
              </text>
            </g>
          );
        })}
        <path d={band((p) => p.p95, (p) => p.p5)} fill="rgba(59,130,246,0.14)" />
        <path d={band((p) => p.p75, (p) => p.p25)} fill="rgba(59,130,246,0.26)" />
        <path d={pathFor((p) => p.p50)} fill="none" stroke="#3b82f6" strokeWidth="2.2" strokeLinejoin="round" />
        <path d={pathFor((p) => p.p5)} fill="none" stroke="#93c5fd" strokeWidth="1" strokeDasharray="3 3" />
        <path d={pathFor((p) => p.p95)} fill="none" stroke="#93c5fd" strokeWidth="1" strokeDasharray="3 3" />
        <text x={pad.left} y={height - 8} fontSize="10" fill="currentColor" fillOpacity="0.5">
          0
        </text>
        <text x={width - pad.right} y={height - 8} fontSize="10" textAnchor="end" fill="currentColor" fillOpacity="0.5">
          {lastIndex} 步
        </text>
      </svg>
      {terminalLine && (
        <div data-testid="fan-terminal" className="mt-1 text-[11px] text-slate-500 dark:text-slate-400 tabular-nums">
          终值分位：{terminalLine}
        </div>
      )}
    </div>
  );
}
