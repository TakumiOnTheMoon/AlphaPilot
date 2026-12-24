"use client";

import type { BoardWeight } from "@/lib/api";

const BOARD_LABELS: Record<string, string> = {
  MAIN: "主板",
  STAR: "科创板",
  CHINEXT: "创业板",
  BSE: "北交所",
  UNKNOWN: "其他",
};

const BOARD_COLORS: Record<string, string> = {
  MAIN: "#2563eb",
  STAR: "#7c3aed",
  CHINEXT: "#059669",
  BSE: "#d97706",
  UNKNOWN: "#64748b",
};

export function boardLabel(boardType: string): string {
  return BOARD_LABELS[boardType] ?? boardType;
}

/** Native SVG horizontal bar chart of board weight distribution (zero new deps). */
export default function BoardWeightChart({ weights }: { weights: BoardWeight[] }) {
  const rows = [...weights].sort((a, b) => b.weight_pct - a.weight_pct);
  const maxPct = Math.max(...rows.map((r) => r.weight_pct), 1);
  const rowHeight = 28;
  const labelWidth = 64;
  const barWidth = 260;
  const height = Math.max(rows.length * rowHeight + 12, 40);

  if (rows.length === 0) {
    return (
      <div data-testid="board-weight-chart" className="text-sm text-slate-500">
        暂无持仓板块数据
      </div>
    );
  }

  return (
    <div data-testid="board-weight-chart">
      <svg
        role="img"
        aria-label="持仓板块权重分布"
        viewBox={`0 0 ${labelWidth + barWidth + 80} ${height}`}
        width="100%"
        height={height}
      >
        {rows.map((w, i) => {
          const y = i * rowHeight + 6;
          const width = maxPct > 0 ? (w.weight_pct / maxPct) * barWidth : 0;
          const color = BOARD_COLORS[w.board_type] ?? BOARD_COLORS.UNKNOWN;
          return (
            <g key={w.board_type}>
              <text x={0} y={y + 16} fontSize="12" fill="currentColor">
                {boardLabel(w.board_type)}
              </text>
              <rect
                x={labelWidth}
                y={y + 4}
                width={barWidth}
                height={16}
                rx={3}
                className="fill-slate-100 dark:fill-slate-800"
              />
              <rect
                x={labelWidth}
                y={y + 4}
                width={width}
                height={16}
                rx={3}
                fill={color}
              >
                <title>
                  {`${boardLabel(w.board_type)}: ${w.weight_pct.toFixed(2)}% (${w.position_count} 只)`}
                </title>
              </rect>
              <text
                x={labelWidth + barWidth + 6}
                y={y + 16}
                fontSize="12"
                fill="currentColor"
              >
                {w.weight_pct.toFixed(1)}%
              </text>
            </g>
          );
        })}
      </svg>
    </div>
  );
}
