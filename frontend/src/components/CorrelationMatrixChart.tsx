"use client";

import type { CorrelationPair, CorrelationSymbol } from "@/lib/api";

function clamp(value: number, lo: number, hi: number): number {
  return Math.max(lo, Math.min(hi, value));
}

function cellFill(value: number | null): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "#e5e7eb";
  const magnitude = Math.min(1, Math.abs(value));
  if (value > 0.05) {
    return `rgba(239, 68, 68, ${(0.12 + magnitude * 0.78).toFixed(2)})`;
  }
  if (value < -0.05) {
    return `rgba(59, 130, 246, ${(0.12 + magnitude * 0.78).toFixed(2)})`;
  }
  return "#cbd5e1";
}

function cellTextColor(value: number | null): string {
  if (value === null || value === undefined || Math.abs(value) <= 0.55) return "#0f172a";
  return "#ffffff";
}

/** Phase R-3: native SVG correlation heatmap (red positive / blue negative / gray neutral). */
export default function CorrelationMatrixChart({
  symbols,
  matrix,
  highPairs = [],
}: {
  symbols: CorrelationSymbol[];
  matrix: (number | null)[][];
  highPairs?: CorrelationPair[];
}) {
  if (symbols.length === 0 || matrix.length === 0) {
    return (
      <div data-testid="correlation-empty" className="text-xs text-slate-500">
        暂无相关性矩阵数据（至少需要 2 只标的与足够共同交易日）
      </div>
    );
  }
  const n = symbols.length;
  const cell = n > 10 ? 36 : 46;
  const left = n > 10 ? 76 : 96;
  const top = 72;
  const width = left + n * cell + 14;
  const height = top + n * cell + 12;

  return (
    <div data-testid="correlation-matrix-chart">
      <div className="overflow-x-auto">
        <svg
          role="img"
          aria-label="相关性矩阵热力图"
          viewBox={`0 0 ${width} ${height}`}
          className="min-w-[420px] max-w-full"
        >
          {symbols.map((symbol, j) => (
            <text
              key={`col-${symbol.security_id}`}
              x={left + j * cell + cell / 2}
              y={top - 8}
              fontSize={n > 10 ? 9 : 10}
              textAnchor="end"
              transform={`rotate(-35 ${left + j * cell + cell / 2} ${top - 8})`}
              fill="currentColor"
              className="text-slate-600 dark:text-slate-300"
            >
              {symbol.code ?? `#${symbol.security_id}`}
            </text>
          ))}
          {symbols.map((symbol, i) => (
            <text
              key={`row-${symbol.security_id}`}
              x={left - 8}
              y={top + i * cell + cell / 2 + 3}
              fontSize={n > 10 ? 9 : 10}
              textAnchor="end"
              fill="currentColor"
              className="text-slate-600 dark:text-slate-300"
            >
              {`${symbol.code ?? `#${symbol.security_id}`}${
                symbol.name ? ` ${symbol.name.slice(0, 4)}` : ""
              }`}
            </text>
          ))}
          {symbols.map((rowSymbol, i) =>
            symbols.map((colSymbol, j) => {
              const value = matrix[i]?.[j] ?? null;
              const high = value !== null && value > 0.7;
              const x = left + j * cell;
              const y = top + i * cell;
              const label = `${
                rowSymbol.code ?? `#${rowSymbol.security_id}`
              } vs ${colSymbol.code ?? `#${colSymbol.security_id}`}：${
                value === null ? "无有效数据" : value.toFixed(2)
              }`;
              return (
                <g
                  key={`${rowSymbol.security_id}-${colSymbol.security_id}`}
                  data-testid={`corr-cell-${i}-${j}`}
                  data-value={value === null ? "" : value}
                  data-high-corr={high ? "true" : "false"}
                >
                  <title>{label}</title>
                  <rect
                    data-testid={`corr-rect-${i}-${j}`}
                    x={x}
                    y={y}
                    width={cell - 2}
                    height={cell - 2}
                    rx={3}
                    fill={cellFill(value)}
                    stroke={high ? "#f59e0b" : "#ffffff"}
                    strokeWidth={high ? 2.5 : 1}
                  />
                  <text
                    x={x + (cell - 2) / 2}
                    y={y + (cell - 2) / 2 + 4}
                    fontSize={n > 10 ? 9 : 10}
                    textAnchor="middle"
                    fill={cellTextColor(value)}
                  >
                    {value === null ? "--" : clamp(value, -1, 1).toFixed(2)}
                  </text>
                </g>
              );
            }),
          )}
        </svg>
      </div>
      <div className="mt-2 flex flex-wrap items-center gap-3 text-[11px] text-slate-500">
        <span className="inline-flex items-center gap-1">
          <span className="inline-block h-3 w-3 rounded bg-red-600/80" /> 正相关
        </span>
        <span className="inline-flex items-center gap-1">
          <span className="inline-block h-3 w-3 rounded bg-blue-600/80" /> 负相关
        </span>
        <span className="inline-flex items-center gap-1">
          <span className="inline-block h-3 w-3 rounded bg-slate-300" /> 中性/无数据
        </span>
        <span className="inline-flex items-center gap-1">
          <span className="inline-block h-3 w-3 rounded border-2 border-amber-500" /> 高相关 (&gt;0.7)
        </span>
      </div>
      {highPairs.length > 0 && (
        <div data-testid="correlation-high-pairs" className="mt-2 text-xs text-amber-700 dark:text-amber-400">
          高相关标的（&gt;0.7）：
          {highPairs
            .map(
              (pair) =>
                `${pair.a_code ?? pair.a_security_id} ↔ ${pair.b_code ?? pair.b_security_id} (${pair.correlation.toFixed(2)})`,
            )
            .join("；")}
        </div>
      )}
    </div>
  );
}
