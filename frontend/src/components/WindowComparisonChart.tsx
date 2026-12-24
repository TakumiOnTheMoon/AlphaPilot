"use client";

import type { WalkForwardWindow } from "@/lib/api";

/** Phase S: native SVG grouped bars comparing IS vs OOS return per walk-forward window. */
export default function WindowComparisonChart({ windows }: { windows: WalkForwardWindow[] }) {
  if (windows.length === 0) {
    return (
      <div data-testid="wf-window-chart-empty" className="text-xs text-slate-500">
        暂无 Walk-Forward 分窗数据
      </div>
    );
  }
  const width = Math.max(520, 80 + windows.length * 64);
  const height = 220;
  const pad = { top: 18, bottom: 42, left: 50, right: 16 };
  const plotW = width - pad.left - pad.right;
  const plotH = height - pad.top - pad.bottom;
  const values = windows.flatMap((w) => [w.in_sample_metrics.total_return_pct, w.oos_metrics.total_return_pct]);
  const maxAbs = Math.max(1, ...values.map((v) => Math.abs(v)));
  const zeroY = pad.top + plotH / 2;
  const y = (value: number) => zeroY - (value / maxAbs) * (plotH / 2);
  const slot = plotW / windows.length;
  const barW = Math.min(18, slot * 0.3);

  return (
    <div data-testid="wf-window-chart" className="w-full overflow-x-auto">
      <div className="mb-1.5 flex items-center gap-3 text-[11px] text-slate-500 dark:text-slate-400">
        <span className="flex items-center gap-1">
          <span className="inline-block h-2.5 w-3 rounded-sm bg-amber-500" /> 样本内 (IS)
        </span>
        <span className="flex items-center gap-1">
          <span className="inline-block h-2.5 w-3 rounded-sm bg-emerald-500" /> 样本外 (OOS)
        </span>
      </div>
      <svg
        role="img"
        aria-label="Walk-Forward IS vs OOS 分窗对比"
        viewBox={`0 0 ${width} ${height}`}
        className="h-auto w-full min-w-[520px]"
      >
        {[-1, -0.5, 0, 0.5, 1].map((t) => {
          const gy = zeroY - t * (plotH / 2);
          return (
            <g key={t}>
              <line
                x1={pad.left}
                x2={width - pad.right}
                y1={gy}
                y2={gy}
                stroke="currentColor"
                strokeOpacity={t === 0 ? 0.25 : 0.1}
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
                {(t * maxAbs).toFixed(0)}%
              </text>
            </g>
          );
        })}
        {windows.map((w, i) => {
          const center = pad.left + i * slot + slot / 2;
          const isVal = w.in_sample_metrics.total_return_pct;
          const oosVal = w.oos_metrics.total_return_pct;
          const isY = y(isVal);
          const oosY = y(oosVal);
          return (
            <g key={w.window_index}>
              <rect
                data-testid={`wf-bar-is-${w.window_index}`}
                x={center - barW - 1}
                y={Math.min(isY, zeroY)}
                width={barW}
                height={Math.max(1, Math.abs(zeroY - isY))}
                rx={2}
                fill="#f59e0b"
                fillOpacity={0.85}
              >
                <title>{`窗口 ${w.window_index} IS：${isVal.toFixed(2)}%`}</title>
              </rect>
              <rect
                data-testid={`wf-bar-oos-${w.window_index}`}
                x={center + 1}
                y={Math.min(oosY, zeroY)}
                width={barW}
                height={Math.max(1, Math.abs(zeroY - oosY))}
                rx={2}
                fill="#10b981"
                fillOpacity={0.85}
              >
                <title>{`窗口 ${w.window_index} OOS：${oosVal.toFixed(2)}%`}</title>
              </rect>
              <text
                x={center}
                y={height - 24}
                fontSize="10"
                textAnchor="middle"
                fill="currentColor"
                fillOpacity="0.55"
              >
                W{w.window_index}
              </text>
              <text
                x={center}
                y={height - 10}
                fontSize="9"
                textAnchor="middle"
                fill="currentColor"
                fillOpacity="0.45"
                className="tabular-nums"
              >
                {`${isVal.toFixed(1)}/${oosVal.toFixed(1)}`}
              </text>
            </g>
          );
        })}
      </svg>
    </div>
  );
}
