import type { BacktestStrategy, GridCandidate } from "@/lib/api";

const CELL_W = 64;
const CELL_H = 34;
const LEFT = 48;
const TOP = 26;
const PAD = 2;

export interface HeatmapMatrix {
  fasts: number[];
  slows: number[];
  cells: Map<string, GridCandidate>;
}

export function buildHeatmapMatrix(rows: GridCandidate[]): HeatmapMatrix {
  const fastSet = new Set<number>();
  const slowSet = new Set<number>();
  const cells = new Map<string, GridCandidate>();
  for (const row of rows) {
    const fast = Number(row.params.fast_window);
    const slow = Number(row.params.slow_window);
    if (!Number.isFinite(fast) || !Number.isFinite(slow)) continue;
    fastSet.add(fast);
    slowSet.add(slow);
    cells.set(`${fast}:${slow}`, row);
  }
  return {
    fasts: Array.from(fastSet).sort((a, b) => a - b),
    slows: Array.from(slowSet).sort((a, b) => a - b),
    cells,
  };
}

function heatColor(value: number | null, maxAbs: number): string {
  if (value === null) return "#e2e8f0";
  const intensity = Math.min(1, Math.abs(value) / Math.max(maxAbs, 1e-9));
  const alpha = 0.14 + 0.58 * intensity;
  return value >= 0 ? `rgba(16, 185, 129, ${alpha})` : `rgba(239, 68, 68, ${alpha})`;
}

function formatHeatValue(value: number | null): string {
  if (value === null) return "--";
  return `${value > 0 ? "+" : ""}${value.toFixed(1)}%`;
}

interface PanelProps {
  panelKey: "is" | "oos";
  title: string;
  matrix: HeatmapMatrix;
  pick: (row: GridCandidate) => number;
}

function HeatmapPanel({ panelKey, title, matrix, pick }: PanelProps) {
  const { fasts, slows, cells } = matrix;
  const width = LEFT + slows.length * CELL_W + 8;
  const height = TOP + fasts.length * CELL_H + 8;
  const values: Array<number | null> = [];
  for (const fast of fasts) {
    for (const slow of slows) {
      const row = cells.get(`${fast}:${slow}`);
      values.push(row ? pick(row) : null);
    }
  }
  const maxAbs = Math.max(Math.abs(0), ...values.map((v) => (v === null ? 0 : Math.abs(v))));
  return (
    <figure className="min-w-0">
      <figcaption className="mb-1 text-xs font-medium text-slate-600 dark:text-slate-300">
        {title}
      </figcaption>
      <div className="overflow-x-auto">
        <svg
          role="img"
          aria-label={`${title}热力图`}
          viewBox={`0 0 ${width} ${height}`}
          className="h-auto w-full max-w-xl"
        >
          <text x={LEFT} y={14} fontSize={10} fill="#64748b">
            慢线窗口 →
          </text>
          {slows.map((slow, ci) => (
            <text
              key={`slow-${slow}`}
              x={LEFT + ci * CELL_W + CELL_W / 2}
              y={TOP - 6}
              textAnchor="middle"
              fontSize={10}
              fill="#475569"
            >
              {slow}
            </text>
          ))}
          {fasts.map((fast, ri) => (
            <g key={`fast-${fast}`}>
              <text
                x={LEFT - 8}
                y={TOP + ri * CELL_H + CELL_H / 2 + 4}
                textAnchor="end"
                fontSize={10}
                fill="#475569"
              >
                {fast}
              </text>
              {slows.map((slow, ci) => {
                const row = cells.get(`${fast}:${slow}`);
                const value = row ? pick(row) : null;
                const x = LEFT + ci * CELL_W + PAD;
                const y = TOP + ri * CELL_H + PAD;
                return (
                  <g key={`cell-${fast}-${slow}`}>
                    <rect
                      data-testid={`heatmap-cell-${panelKey}-${fast}-${slow}`}
                      x={x}
                      y={y}
                      width={CELL_W - PAD * 2}
                      height={CELL_H - PAD * 2}
                      rx={4}
                      fill={heatColor(value, maxAbs)}
                      stroke="#ffffff"
                    >
                      <title>
                        {panelKey.toUpperCase()} fast={fast} slow={slow}：{formatHeatValue(value)}
                      </title>
                    </rect>
                    <text
                      x={x + (CELL_W - PAD * 2) / 2}
                      y={y + (CELL_H - PAD * 2) / 2 + 3.5}
                      textAnchor="middle"
                      fontSize={10}
                      fill="#0f172a"
                    >
                      {formatHeatValue(value)}
                    </text>
                  </g>
                );
              })}
            </g>
          ))}
          <text x={4} y={TOP + (fasts.length * CELL_H) / 2} fontSize={10} fill="#64748b">
            ↑ 快线
          </text>
        </svg>
      </div>
    </figure>
  );
}

interface Props {
  rows: GridCandidate[];
  strategy: BacktestStrategy;
}

export function GridHeatmap({ rows, strategy }: Props) {
  if (strategy !== "MA_CROSS") {
    return (
      <p data-testid="grid-heatmap-note" className="mt-3 text-xs text-slate-500">
        参数敏感性热力图目前仅支持 MA_CROSS（fast_window × slow_window）。
      </p>
    );
  }
  if (rows.length === 0) return null;
  const matrix = buildHeatmapMatrix(rows);
  return (
    <div data-testid="grid-heatmap" className="mt-4 grid gap-4 sm:grid-cols-2">
      <HeatmapPanel
        panelKey="is"
        title="样本内 (IS) 总收益"
        matrix={matrix}
        pick={(row) => row.in_sample_metrics.total_return_pct}
      />
      <HeatmapPanel
        panelKey="oos"
        title="样本外 (OOS) 总收益"
        matrix={matrix}
        pick={(row) => row.oos_metrics.total_return_pct}
      />
    </div>
  );
}
