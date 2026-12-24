"use client";

import type { IndustryWeight } from "@/lib/api";

const BAR_COLORS = ["#2563eb", "#7c3aed", "#059669", "#d97706", "#dc2626", "#0891b2", "#64748b"];

/** Native SVG horizontal bar chart of industry weight distribution (zero new deps). */
export default function IndustryWeightChart({ weights }: { weights: IndustryWeight[] }) {
  const rows = [...weights].sort((a, b) => b.weight_pct - a.weight_pct);
  const maxPct = Math.max(...rows.map((r) => r.weight_pct), 1);
  const rowHeight = 28;
  const labelWidth = 72;
  const barWidth = 240;
  const height = Math.max(rows.length * rowHeight + 12, 40);

  if (rows.length === 0) {
    return (
      <div data-testid="industry-weight-chart" className="text-sm text-slate-500">
        暂无行业持仓数据
      </div>
    );
  }

  return (
    <div data-testid="industry-weight-chart">
      <svg
        role="img"
        aria-label="持仓行业权重分布"
        viewBox={`0 0 ${labelWidth + barWidth + 80} ${height}`}
        width="100%"
        height={height}
      >
        {rows.map((w, i) => {
          const y = i * rowHeight + 6;
          const width = maxPct > 0 ? (w.weight_pct / maxPct) * barWidth : 0;
          const color = BAR_COLORS[i % BAR_COLORS.length];
          return (
            <g key={w.industry}>
              <text x={0} y={y + 16} fontSize="12" fill="currentColor">
                {w.industry}
              </text>
              <rect
                x={labelWidth}
                y={y + 4}
                width={barWidth}
                height={16}
                rx={3}
                className="fill-slate-100 dark:fill-slate-800"
              />
              <rect x={labelWidth} y={y + 4} width={width} height={16} rx={3} fill={color}>
                <title>{`${w.industry}: ${w.weight_pct.toFixed(2)}% (${w.position_count} 只)`}</title>
              </rect>
              <text x={labelWidth + barWidth + 6} y={y + 16} fontSize="12" fill="currentColor">
                {w.weight_pct.toFixed(1)}%
              </text>
            </g>
          );
        })}
      </svg>
    </div>
  );
}
