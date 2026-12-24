"use client";

import { useEffect, useMemo, useState } from "react";
import type { HeatmapMetric, ParamHeatmapCell, ParamHeatmapResponse } from "@/lib/api";

const CELL_W = 82;
const CELL_H = 36;
const LEFT = 64;
const TOP = 28;
const PAD = 2;

const METRIC_TABS: Array<{ key: HeatmapMetric; label: string }> = [
  { key: "sharpe", label: "夏普" },
  { key: "annualized", label: "年化" },
  { key: "max_drawdown", label: "最大回撤" },
];

export function metricKeyFor(metric: HeatmapMetric): string {
  if (metric === "annualized") return "annualized_return_pct";
  if (metric === "max_drawdown") return "max_drawdown_pct";
  return "sharpe_ratio";
}

function cellValue(cell: ParamHeatmapCell, metric: HeatmapMetric): number | null {
  if (!cell.valid) return null;
  const raw = cell[metricKeyFor(metric) as keyof ParamHeatmapCell];
  return typeof raw === "number" && Number.isFinite(raw) ? raw : null;
}

function formatValue(value: number | null, metric: HeatmapMetric): string {
  if (value === null) return "--";
  if (metric === "sharpe") return value.toFixed(2);
  return `${value.toFixed(2)}%`;
}

function cellFill(value: number | null, min: number, max: number, higher: boolean): string {
  if (value === null) return "rgba(148, 163, 184, 0.25)";
  const range = max - min;
  if (range <= 1e-9) return "rgba(16, 185, 129, 0.45)";
  const ratio = (value - min) / range;
  const good = higher ? ratio : 1 - ratio;
  const alpha = (0.18 + good * 0.62).toFixed(2);
  return good >= 0.5 ? `rgba(16, 185, 129, ${alpha})` : `rgba(239, 68, 68, ${alpha})`;
}

export default function ParameterHeatmap({ data }: { data: ParamHeatmapResponse }) {
  const [metric, setMetric] = useState<HeatmapMetric>(data.metric ?? "sharpe");
  const [hover, setHover] = useState<ParamHeatmapCell | null>(null);

  useEffect(() => {
    setMetric(data.metric ?? "sharpe");
    setHover(null);
  }, [data]);

  const higher = metric !== "max_drawdown";
  const values = useMemo(
    () =>
      data.cells
        .map((cell) => cellValue(cell, metric))
        .filter((v): v is number => v !== null),
    [data.cells, metric],
  );
  const min = values.length ? Math.min(...values) : 0;
  const max = values.length ? Math.max(...values) : 0;
  const xs = data.x_values;
  const ys = data.y_values;
  const width = LEFT + xs.length * CELL_W + 10;
  const height = TOP + ys.length * CELL_H + 14;
  const byXY = new Map<string, ParamHeatmapCell>(
    data.cells.map((cell) => [`${cell.x_index}:${cell.y_index}`, cell]),
  );
  const metricLabel = METRIC_TABS.find((m) => m.key === metric)?.label ?? metric;
  const best = data.best_cell;

  return (
    <div data-testid="parameter-heatmap" className="mt-3 rounded-xl border border-slate-200 p-3 dark:border-white/10">
      <div className="mb-2 flex flex-wrap items-center gap-2">
        <span className="text-xs font-medium">指标</span>
        {METRIC_TABS.map((tab) => (
          <button
            key={tab.key}
            type="button"
            data-testid={`heatmap-metric-${tab.key}`}
            aria-pressed={metric === tab.key}
            onClick={() => {
              setMetric(tab.key);
              setHover(null);
            }}
            className={`rounded px-2.5 py-1 text-xs ${
              metric === tab.key
                ? "bg-slate-900 text-white dark:bg-slate-100 dark:text-slate-900"
                : "border border-slate-300 hover:bg-slate-100 dark:border-white/10 dark:hover:bg-white/[0.06]"
            }`}
          >
            {tab.label}
          </button>
        ))}
        <span
          data-testid="heatmap-plateau-badge"
          className={`ml-auto rounded px-2 py-0.5 text-[11px] ${
            data.plateau_analysis.is_plateau
              ? "bg-emerald-100 text-emerald-800 dark:bg-emerald-900 dark:text-emerald-200"
              : "bg-amber-100 text-amber-800 dark:bg-amber-900 dark:text-amber-200"
          }`}
        >
          {data.plateau_analysis.is_plateau ? "稳定参数高原" : "孤立尖峰风险"} · 邻域均值{" "}
          {data.plateau_analysis.neighbor_average === null
            ? "--"
            : data.plateau_analysis.neighbor_average.toFixed(2)}
        </span>
      </div>
      <div className="overflow-x-auto">
        <svg
          role="img"
          aria-label={`${data.strategy} 参数热力图`}
          viewBox={`0 0 ${width} ${height}`}
          className="h-auto w-full min-w-[420px] max-w-3xl"
        >
          <text x={LEFT} y={15} fontSize={10} fill="currentColor" fillOpacity={0.65}>
            {data.y_param} →（纵轴）
          </text>
          {xs.map((x, xi) => (
            <text
              key={`x-${x}-${xi}`}
              x={LEFT + xi * CELL_W + CELL_W / 2}
              y={TOP - 7}
              textAnchor="middle"
              fontSize={10}
              fill="currentColor"
              fillOpacity={0.7}
              className="tabular-nums"
            >
              {String(x)}
            </text>
          ))}
          {ys.map((y, yi) => (
            <g key={`row-${y}-${yi}`}>
              <text
                x={LEFT - 8}
                y={TOP + yi * CELL_H + CELL_H / 2 + 4}
                textAnchor="end"
                fontSize={10}
                fill="currentColor"
                fillOpacity={0.7}
                className="tabular-nums"
              >
                {String(y)}
              </text>
              {xs.map((x, xi) => {
                const cell = byXY.get(`${xi}:${yi}`);
                const value = cell ? cellValue(cell, metric) : null;
                const cx = LEFT + xi * CELL_W + PAD;
                const cy = TOP + yi * CELL_H + PAD;
                const isBest = Boolean(best && best.x === x && best.y === y && metric === data.metric);
                return (
                  <g key={`cell-${xi}-${yi}`}>
                    <rect
                      data-testid={`param-heatmap-cell-${xi}-${yi}`}
                      x={cx}
                      y={cy}
                      width={CELL_W - PAD * 2}
                      height={CELL_H - PAD * 2}
                      rx={5}
                      fill={cellFill(value, min, max, higher)}
                      stroke={isBest ? "#f59e0b" : "#ffffff"}
                      strokeWidth={isBest ? 2 : 1}
                      onMouseEnter={() => cell && setHover(cell)}
                      onMouseLeave={() => setHover(null)}
                    >
                      <title>
                        {`${data.x_param}=${x}, ${data.y_param}=${y} · ${metricLabel} ${formatValue(value, metric)}`}
                      </title>
                    </rect>
                    <text
                      x={cx + (CELL_W - PAD * 2) / 2}
                      y={cy + (CELL_H - PAD * 2) / 2 + 4}
                      textAnchor="middle"
                      fontSize={10}
                      fill="#0f172a"
                      pointerEvents="none"
                      className="tabular-nums"
                    >
                      {formatValue(value, metric)}
                    </text>
                  </g>
                );
              })}
            </g>
          ))}
          <text x={4} y={height - 2} fontSize={9} fill="currentColor" fillOpacity={0.55}>
            {data.x_param} →
          </text>
        </svg>
      </div>
      {hover && (
        <div
          data-testid="heatmap-hover"
          className="mt-2 rounded border border-slate-200 bg-slate-50 px-3 py-2 text-xs tabular-nums dark:border-white/10 dark:bg-white/[0.04]"
        >
          {data.x_param}={String(hover.x)} · {data.y_param}={String(hover.y)} · {metricLabel}{" "}
          <strong>{formatValue(cellValue(hover, metric), metric)}</strong>
          {" · "}总收益 {hover.total_return_pct === null ? "--" : `${hover.total_return_pct.toFixed(2)}%`}
          {" · "}夏普 {hover.sharpe_ratio === null ? "--" : hover.sharpe_ratio.toFixed(2)}
          {" · "}最大回撤{" "}
          {hover.max_drawdown_pct === null ? "--" : `${hover.max_drawdown_pct.toFixed(2)}%`}
          {" · "}参数 {JSON.stringify(hover.params)}
        </div>
      )}
      <p className="mt-2 text-[11px] text-slate-500">
        已评估 {data.evaluated_count} 格，非法过滤 {data.skipped_invalid}，上限 {data.max_cells} 格。
        {data.plateau_analysis.note} {data.notice}
      </p>
    </div>
  );
}

