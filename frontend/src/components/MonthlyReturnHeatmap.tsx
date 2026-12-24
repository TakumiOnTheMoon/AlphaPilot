"use client";

import type { MonthlyReturnCell } from "@/lib/api";

const MONTH_LABELS = ["1月", "2月", "3月", "4月", "5月", "6月", "7月", "8月", "9月", "10月", "11月", "12月"];

/** Return a red/green color scale class (A-share convention: red = gain, green = loss). */
export function returnColorClass(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "text-slate-400";
  if (value > 0) return value >= 5 ? "text-red-600 dark:text-red-400" : "text-red-500 dark:text-red-300";
  if (value < 0) return value <= -5 ? "text-green-600 dark:text-green-400" : "text-green-500 dark:text-green-300";
  return "text-slate-500";
}

/** Fill opacity bucket (0..1) for the heatmap cell based on abs(return_pct). */
export function returnIntensity(value: number | null | undefined): number {
  if (value === null || value === undefined || Number.isNaN(value) || value === 0) return 0.08;
  const scale = Math.min(Math.abs(value) / 10, 1);
  return Math.max(0.12, 0.12 + scale * 0.78);
}

function cellFill(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value) || value === 0) {
    return "rgb(148 163 184)";
  }
  return value > 0 ? "rgb(220 38 38)" : "rgb(22 163 74)";
}

/** Native SVG year x month return heatmap (zero chart dependencies). */
export default function MonthlyReturnHeatmap({ cells }: { cells: MonthlyReturnCell[] }) {
  if (cells.length === 0) {
    return (
      <div data-testid="monthly-return-heatmap-empty" className="py-6 text-center text-sm text-slate-500">
        暂无月度收益数据（需要至少一个月的派生权益序列）
      </div>
    );
  }

  const years = Array.from(new Set(cells.map((c) => c.year))).sort((a, b) => a - b);
  const byKey = new Map(cells.map((c) => [`${c.year}-${c.month}`, c]));
  const cellW = 64;
  const cellH = 34;
  const padLeft = 52;
  const padTop = 26;
  const padBottom = 8;
  const padRight = 8;
  const width = padLeft + 12 * cellW + padRight;
  const height = padTop + years.length * cellH + padBottom;

  return (
    <div data-testid="monthly-return-heatmap" className="w-full overflow-x-auto">
      <svg
        viewBox={`0 0 ${width} ${height}`}
        role="img"
        aria-label="月度收益热力图"
        className="h-auto w-full min-w-[560px]"
      >
        {MONTH_LABELS.map((label, i) => (
          <text
            key={label}
            x={padLeft + i * cellW + cellW / 2}
            y={16}
            fontSize="10"
            textAnchor="middle"
            fill="currentColor"
            fillOpacity="0.6"
          >
            {label}
          </text>
        ))}
        {years.map((year, row) => {
          const y = padTop + row * cellH;
          return (
            <g key={year}>
              <text
                x={4}
                y={y + cellH / 2 + 4}
                fontSize="11"
                fill="currentColor"
                fillOpacity="0.7"
              >
                {year}
              </text>
              {MONTH_LABELS.map((_, idx) => {
                const month = idx + 1;
                const cell = byKey.get(`${year}-${month}`);
                const value = cell?.return_pct ?? null;
                const x = padLeft + idx * cellW;
                return (
                  <g key={month} data-testid={`heatmap-cell-${year}-${month}`}>
                    <rect
                      x={x + 1}
                      y={y + 1}
                      width={cellW - 2}
                      height={cellH - 2}
                      rx={3}
                      fill={cellFill(value)}
                      fillOpacity={cell ? returnIntensity(value) : 0.04}
                    >
                      {cell && (
                        <title>
                          {year}年{month}月 收益 {value !== null && value > 0 ? "+" : ""}
                          {value !== null ? value.toFixed(2) : "--"}%（期初 {cell.start_equity.toFixed(2)} → 期末{" "}
                          {cell.end_equity.toFixed(2)}）
                        </title>
                      )}
                    </rect>
                    {cell && (
                      <text
                        x={x + cellW / 2}
                        y={y + cellH / 2 + 4}
                        fontSize="10"
                        textAnchor="middle"
                        fill={Math.abs(value ?? 0) >= 3 ? "#ffffff" : "currentColor"}
                        fillOpacity={Math.abs(value ?? 0) >= 3 ? 0.95 : 0.85}
                      >
                        {(value ?? 0) > 0 ? "+" : ""}
                        {(value ?? 0).toFixed(1)}%
                      </text>
                    )}
                  </g>
                );
              })}
            </g>
          );
        })}
      </svg>
      <p className="mt-1 text-[11px] text-slate-500">
        颜色深浅表示收益幅度（红涨绿跌，A 股习惯）；悬停单元格查看期初/期末权益。
      </p>
    </div>
  );
}
