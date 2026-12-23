"use client";

import type { BarPoint } from "@/lib/api";

/**
 * Lightweight SVG candlestick chart (no external chart dependency).
 * Renders close price trend + candles. Responsive via viewBox.
 */
export function PriceChart({ bars, height = 260 }: { bars: BarPoint[]; height?: number }) {
  if (bars.length === 0) {
    return <div className="py-6 text-center text-sm text-slate-500">暂无 K 线数据</div>;
  }
  const width = 760;
  const pad = { top: 16, bottom: 24, left: 8, right: 8 };
  const highs = bars.map((b) => b.high);
  const lows = bars.map((b) => b.low);
  const max = Math.max(...highs);
  const min = Math.min(...lows);
  const range = max - min || 1;
  const plotH = height - pad.top - pad.bottom;
  const plotW = width - pad.left - pad.right;
  const n = bars.length;
  const slot = plotW / n;
  const candleW = Math.max(1, Math.min(8, slot * 0.6));

  const y = (price: number) => pad.top + ((max - price) / range) * plotH;

  return (
    <div className="w-full overflow-x-auto">
      <svg
        viewBox={`0 0 ${width} ${height}`}
        role="img"
        aria-label="收盘价 K 线图"
        className="h-auto w-full min-w-[560px]"
      >
        {/* horizontal grid */}
        {[0, 0.25, 0.5, 0.75, 1].map((t) => {
          const gy = pad.top + t * plotH;
          return (
            <line
              key={t}
              x1={pad.left}
              x2={width - pad.right}
              y1={gy}
              y2={gy}
              stroke="currentColor"
              strokeOpacity="0.08"
              strokeWidth="1"
            />
          );
        })}

        {/* candles */}
        {bars.map((b, i) => {
          const cx = pad.left + i * slot + slot / 2;
          const up = b.close >= b.open;
          const color = up ? "#dc2626" : "#16a34a";
          const bodyTop = y(Math.max(b.open, b.close));
          const bodyBottom = y(Math.min(b.open, b.close));
          const bodyH = Math.max(1, bodyBottom - bodyTop);
          return (
            <g key={b.trade_date}>
              <line
                x1={cx}
                x2={cx}
                y1={y(b.high)}
                y2={y(b.low)}
                stroke={color}
                strokeWidth="1"
              />
              <rect
                x={cx - candleW / 2}
                y={bodyTop}
                width={candleW}
                height={bodyH}
                fill={color}
              />
            </g>
          );
        })}

        {/* price axis labels (max/min) */}
        <text
          x={pad.left}
          y={pad.top + 4}
          fontSize="10"
          fill="currentColor"
          fillOpacity="0.5"
        >
          {max.toFixed(2)}
        </text>
        <text
          x={pad.left}
          y={height - 20}
          fontSize="10"
          fill="currentColor"
          fillOpacity="0.5"
        >
          {min.toFixed(2)}
        </text>
      </svg>
    </div>
  );
}
