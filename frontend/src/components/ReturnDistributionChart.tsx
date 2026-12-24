"use client";

import type { ReturnDistribution } from "@/lib/api";

/** Phase R-2: native SVG daily return histogram with 95% VaR marker. */
export default function ReturnDistributionChart({
  distribution,
}: {
  distribution: ReturnDistribution;
}) {
  const buckets = distribution.histogram ?? [];
  if (buckets.length === 0) {
    return (
      <div data-testid="return-distribution-empty" className="text-xs text-slate-500">
        暂无收益分布数据（样本不足）
      </div>
    );
  }
  const width = 560;
  const height = 220;
  const left = 42;
  const right = 16;
  const top = 22;
  const bottom = 36;
  const plotW = width - left - right;
  const plotH = height - top - bottom;
  const values = buckets.flatMap((b) => [b.lower_pct, b.upper_pct]);
  values.push(distribution.var_95_pct, distribution.mean_pct);
  let minX = Math.min(...values);
  let maxX = Math.max(...values);
  if (!Number.isFinite(minX) || !Number.isFinite(maxX)) {
    minX = -1;
    maxX = 1;
  }
  if (maxX - minX < 1e-9) {
    minX -= 1;
    maxX += 1;
  }
  const maxCount = Math.max(1, ...buckets.map((b) => b.count));
  const xScale = (value: number) =>
    left + ((value - minX) / (maxX - minX)) * plotW;
  const slot = plotW / buckets.length;
  const barWidth = Math.max(2, slot - 2);
  const varX = xScale(distribution.var_95_pct);
  const meanX = xScale(distribution.mean_pct);

  return (
    <div data-testid="return-distribution-chart">
      <svg
        role="img"
        aria-label="收益分布直方图"
        viewBox={`0 0 ${width} ${height}`}
        className="w-full"
      >
        <line
          x1={left}
          y1={top + plotH}
          x2={left + plotW}
          y2={top + plotH}
          stroke="currentColor"
          className="text-slate-300 dark:text-slate-600"
        />
        <line
          x1={left}
          y1={top}
          x2={left}
          y2={top + plotH}
          stroke="currentColor"
          className="text-slate-300 dark:text-slate-600"
        />
        {buckets.map((bucket, idx) => {
          const barHeight = (bucket.count / maxCount) * plotH;
          const x = left + idx * slot + 1;
          const y = top + plotH - barHeight;
          return (
            <g key={`${bucket.lower_pct}-${idx}`}>
              <rect
                data-testid={`return-bar-${idx}`}
                x={x}
                y={y}
                width={barWidth}
                height={Math.max(0, barHeight)}
                rx={1.5}
                className="fill-slate-500 dark:fill-slate-300"
              >
                <title>
                  {`${bucket.lower_pct.toFixed(2)}% ~ ${bucket.upper_pct.toFixed(2)}%：${bucket.count} 天`}
                </title>
              </rect>
            </g>
          );
        })}
        <line
          data-testid="return-var-line"
          x1={varX}
          y1={top}
          x2={varX}
          y2={top + plotH}
          stroke="#dc2626"
          strokeWidth={1.5}
          strokeDasharray="4 3"
        />
        <text
          x={Math.min(Math.max(varX, left + 2), left + plotW - 60)}
          y={top - 6}
          fontSize={10}
          fill="#dc2626"
        >
          {`VaR95 ${distribution.var_95_pct.toFixed(2)}%`}
        </text>
        <line
          x1={meanX}
          y1={top}
          x2={meanX}
          y2={top + plotH}
          stroke="#2563eb"
          strokeWidth={1}
          strokeDasharray="2 3"
        />
        <text x={left} y={height - 12} fontSize={10} fill="currentColor" className="text-slate-500">
          {`${minX.toFixed(2)}%`}
        </text>
        <text
          x={left + plotW}
          y={height - 12}
          fontSize={10}
          textAnchor="end"
          fill="currentColor"
          className="text-slate-500"
        >
          {`${maxX.toFixed(2)}%`}
        </text>
        <text x={left - 6} y={top + 8} fontSize={10} textAnchor="end" fill="currentColor">
          {maxCount}
        </text>
        <text x={left - 6} y={top + plotH} fontSize={10} textAnchor="end" fill="currentColor">
          0
        </text>
      </svg>
      <div data-testid="return-distribution-summary" className="mt-1 text-xs text-slate-500">
        样本 {distribution.sample_size} 天 · 均值 {distribution.mean_pct.toFixed(2)}% · 中位数{" "}
        {distribution.median_pct.toFixed(2)}% · 偏度 {distribution.skewness.toFixed(2)} · 日波动{" "}
        {distribution.std_pct.toFixed(2)}% · 95% 日 VaR {distribution.var_95_pct.toFixed(2)}%
      </div>
    </div>
  );
}
