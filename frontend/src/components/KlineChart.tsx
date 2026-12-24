"use client";

import { useState } from "react";
import type { ChartBarPoint, ChartMarker, ChartRange } from "@/lib/api";

const RANGES: Array<{ key: ChartRange; label: string }> = [
  { key: "1m", label: "1M" },
  { key: "3m", label: "3M" },
  { key: "6m", label: "6M" },
  { key: "1y", label: "1Y" },
];

const MA_SERIES: Array<{
  window: 5 | 10 | 20 | 60;
  key: "ma5" | "ma10" | "ma20" | "ma60";
  color: string;
}> = [
  { window: 5, key: "ma5", color: "#f59e0b" },
  { window: 10, key: "ma10", color: "#3b82f6" },
  { window: 20, key: "ma20", color: "#8b5cf6" },
  { window: 60, key: "ma60", color: "#10b981" },
];

export interface KlineChartProps {
  bars: ChartBarPoint[];
  markers?: ChartMarker[];
  range: ChartRange;
  onRangeChange?: (range: ChartRange) => void;
  height?: number;
}

export function nearestIndexFromClientX(
  clientX: number,
  rectLeft: number,
  rectWidth: number,
  plotLeft: number,
  plotWidth: number,
  viewWidth: number,
  count: number,
): number | null {
  if (count <= 0) return null;
  const scale = rectWidth > 0 ? viewWidth / rectWidth : 1;
  const svgX = (clientX - rectLeft) * scale;
  const ratio = (svgX - plotLeft) / plotWidth;
  if (!Number.isFinite(ratio)) return null;
  const idx = Math.round(ratio * (count - 1));
  return Math.max(0, Math.min(count - 1, idx));
}

function formatNum(value: number | null | undefined, digits = 2): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "--";
  return value.toFixed(digits);
}

/** Phase Q Stage 2: native SVG K-line chart (candles/line, MA, B/S markers, crosshair, volume). */
export function KlineChart({
  bars,
  markers = [],
  range,
  onRangeChange,
  height = 460,
}: KlineChartProps) {
  const [mode, setMode] = useState<"candle" | "line">("candle");
  const [hoverIndex, setHoverIndex] = useState<number | null>(null);

  const width = 880;
  const left = 54;
  const right = 14;
  const priceTop = 16;
  const priceBottom = Math.round(height * 0.68);
  const volumeTop = priceBottom + 16;
  const volumeBottom = height - 24;
  const plotW = width - left - right;
  const priceH = priceBottom - priceTop;
  const volumeH = volumeBottom - volumeTop;
  const count = bars.length;

  const prices: number[] = [];
  for (const bar of bars) {
    prices.push(bar.high, bar.low);
    for (const series of MA_SERIES) {
      const v = bar[series.key];
      if (v !== null && v !== undefined) prices.push(v);
    }
  }
  let maxPrice = prices.length ? Math.max(...prices) : 1;
  let minPrice = prices.length ? Math.min(...prices) : 0;
  if (maxPrice === minPrice) {
    maxPrice += 1;
    minPrice -= 1;
  }
  const priceRange = maxPrice - minPrice || 1;
  const yPrice = (price: number) => priceTop + ((maxPrice - price) / priceRange) * priceH;
  const maxVolume = Math.max(1, ...bars.map((b) => b.volume || 0));
  const slot = count > 0 ? plotW / count : plotW;
  const xAt = (idx: number) => left + idx * slot + slot / 2;
  const tooltipX = (idx: number) => (idx > count / 2 ? left + 4 : width - right - 214);

  function onMouseMove(e: React.MouseEvent<SVGSVGElement>) {
    if (count === 0) return;
    const rect = e.currentTarget.getBoundingClientRect();
    if (rect.width <= 0) {
      setHoverIndex(nearestIndexFromClientX(e.clientX, 0, width, left, plotW, width, count));
      return;
    }
    setHoverIndex(
      nearestIndexFromClientX(e.clientX, rect.left, rect.width, left, plotW, width, count),
    );
  }

  const hovered =
    hoverIndex !== null && hoverIndex >= 0 && hoverIndex < count ? bars[hoverIndex] : null;
  const markerItems = markers
    .map((m) => ({ marker: m, idx: bars.findIndex((b) => b.trade_date === m.trade_date) }))
    .filter((x) => x.idx >= 0);

  return (
    <div data-testid="kline-chart" className="w-full">
      <div className="mb-2 flex flex-wrap items-center gap-2">
        <div className="flex items-center gap-1">
          <button
            type="button"
            data-testid="kline-mode-candle"
            aria-pressed={mode === "candle"}
            onClick={() => setMode("candle")}
            className={`rounded px-2 py-1 text-xs ${
              mode === "candle"
                ? "bg-slate-900 text-white dark:bg-slate-100 dark:text-slate-900"
                : "border border-slate-300 hover:bg-slate-100 dark:border-white/10 dark:hover:bg-white/[0.06]"
            }`}
          >
            蜡烛图
          </button>
          <button
            type="button"
            data-testid="kline-mode-line"
            aria-pressed={mode === "line"}
            onClick={() => setMode("line")}
            className={`rounded px-2 py-1 text-xs ${
              mode === "line"
                ? "bg-slate-900 text-white dark:bg-slate-100 dark:text-slate-900"
                : "border border-slate-300 hover:bg-slate-100 dark:border-white/10 dark:hover:bg-white/[0.06]"
            }`}
          >
            折线图
          </button>
        </div>
        <div className="flex items-center gap-1">
          {RANGES.map((r) => (
            <button
              key={r.key}
              type="button"
              data-testid={`kline-range-${r.key}`}
              aria-pressed={range === r.key}
              onClick={() => onRangeChange?.(r.key)}
              className={`rounded px-2 py-1 text-xs ${
                range === r.key
                  ? "bg-slate-900 text-white dark:bg-slate-100 dark:text-slate-900"
                  : "border border-slate-300 hover:bg-slate-100 dark:border-white/10 dark:hover:bg-white/[0.06]"
              }`}
            >
              {r.label}
            </button>
          ))}
        </div>
        <div data-testid="ma-legend" className="ml-auto flex flex-wrap items-center gap-2 text-[11px]">
          {MA_SERIES.map((s) => (
            <span key={s.key} className="flex items-center gap-1 text-slate-500">
              <span className="inline-block h-0.5 w-3" style={{ backgroundColor: s.color }} />
              MA{s.window}
            </span>
          ))}
        </div>
      </div>

      {bars.length === 0 ? (
        <div className="py-6 text-center text-sm text-slate-500">暂无 K 线数据</div>
      ) : (
        <div className="w-full overflow-x-auto">
          <svg
            viewBox={`0 0 ${width} ${height}`}
            role="img"
            aria-label="K线图"
            className="h-auto w-full min-w-[680px]"
            onMouseMove={onMouseMove}
            onMouseLeave={() => setHoverIndex(null)}
          >
            {[0, 0.25, 0.5, 0.75, 1].map((t) => (
              <line
                key={`grid-${t}`}
                x1={left}
                x2={width - right}
                y1={priceTop + t * priceH}
                y2={priceTop + t * priceH}
                stroke="currentColor"
                strokeOpacity="0.08"
              />
            ))}
            <text x={left} y={12} fontSize={10} fill="currentColor" fillOpacity="0.55">
              {maxPrice.toFixed(2)}
            </text>
            <text x={left} y={priceBottom + 10} fontSize={10} fill="currentColor" fillOpacity="0.55">
              {minPrice.toFixed(2)}
            </text>
            <text x={left} y={volumeTop - 4} fontSize={10} fill="currentColor" fillOpacity="0.55">
              成交量
            </text>

            {mode === "candle" ? (
              <g data-testid="kline-candles">
                {bars.map((b, i) => {
                  const cx = xAt(i);
                  const candleW = Math.max(1, Math.min(9, slot * 0.62));
                  const up = b.close >= b.open;
                  const color = up ? "#ef4444" : "#10b981";
                  const top = yPrice(Math.max(b.open, b.close));
                  const bottom = yPrice(Math.min(b.open, b.close));
                  return (
                    <g key={b.trade_date}>
                      <line
                        x1={cx}
                        x2={cx}
                        y1={yPrice(b.high)}
                        y2={yPrice(b.low)}
                        stroke={color}
                        strokeWidth="1"
                      />
                      <rect
                        x={cx - candleW / 2}
                        y={top}
                        width={candleW}
                        height={Math.max(1, bottom - top)}
                        fill={color}
                      >
                        <title>
                          {b.trade_date} O={b.open.toFixed(2)} H={b.high.toFixed(2)} L={b.low.toFixed(2)}{" "}
                          C={b.close.toFixed(2)}
                        </title>
                      </rect>
                    </g>
                  );
                })}
              </g>
            ) : (
              <polyline
                data-testid="kline-line"
                fill="none"
                stroke="#3b82f6"
                strokeWidth="1.4"
                points={bars.map((b, i) => `${xAt(i)},${yPrice(b.close)}`).join(" ")}
              />
            )}

            {MA_SERIES.map((series) => {
              const points = bars
                .map((b, i) => {
                  const v = b[series.key];
                  return v === null || v === undefined ? null : `${xAt(i)},${yPrice(v)}`;
                })
                .filter((p): p is string => p !== null)
                .join(" ");
              if (!points) return null;
              return (
                <polyline
                  key={series.key}
                  data-testid={`ma-line-${series.window}`}
                  fill="none"
                  stroke={series.color}
                  strokeWidth="1.2"
                  points={points}
                />
              );
            })}

            <g data-testid="volume-bars">
              {bars.map((b, i) => {
                const cx = xAt(i);
                const barW = Math.max(1, Math.min(9, slot * 0.62));
                const h = ((b.volume || 0) / maxVolume) * Math.max(1, volumeH);
                const up = b.close >= b.open;
                return (
                  <rect
                    key={`vol-${b.trade_date}`}
                    data-testid={`volume-bar-${i}`}
                    x={cx - barW / 2}
                    y={volumeBottom - h}
                    width={barW}
                    height={h}
                    fill={up ? "#ef4444" : "#10b981"}
                    fillOpacity="0.55"
                  />
                );
              })}
            </g>

            {markerItems.map(({ marker, idx }) => {
              const b = bars[idx];
              const cx = xAt(idx);
              const anchorPrice = marker.price > 0 ? marker.price : b.close;
              const my = yPrice(anchorPrice);
              const buy = marker.side === "B";
              const color = buy ? "#ef4444" : "#10b981";
              const offset = buy ? -16 : 16;
              return (
                <g
                  key={`${marker.tx_id}-${marker.side}`}
                  data-testid={`kline-marker-${marker.side}-${marker.tx_id}`}
                >
                  <title>
                    {marker.trade_date} {marker.side === "B" ? "买入" : "卖出"} {marker.quantity} 股 @{" "}
                    {marker.price.toFixed(2)}
                    {marker.note ? ` · ${marker.note}` : ""}
                  </title>
                  <rect
                    x={cx - 9}
                    y={my + offset - 9}
                    width={18}
                    height={16}
                    rx={3}
                    fill={color}
                    fillOpacity="0.9"
                  />
                  <text
                    x={cx}
                    y={my + offset + 3}
                    textAnchor="middle"
                    fontSize={10}
                    fontWeight={700}
                    fill="#ffffff"
                  >
                    {marker.side}
                  </text>
                </g>
              );
            })}

            {hovered && hoverIndex !== null && (
              <g data-testid="kline-crosshair" pointerEvents="none">
                <line
                  x1={xAt(hoverIndex)}
                  x2={xAt(hoverIndex)}
                  y1={priceTop}
                  y2={volumeBottom}
                  stroke="currentColor"
                  strokeOpacity="0.45"
                  strokeDasharray="4 3"
                />
                <line
                  x1={left}
                  x2={width - right}
                  y1={yPrice(hovered.close)}
                  y2={yPrice(hovered.close)}
                  stroke="currentColor"
                  strokeOpacity="0.45"
                  strokeDasharray="4 3"
                />
                <rect
                  x={tooltipX(hoverIndex)}
                  y={priceTop + 4}
                  width={210}
                  height={92}
                  rx={4}
                  fill="#0f172a"
                  fillOpacity="0.88"
                />
                <text
                  x={tooltipX(hoverIndex) + 8}
                  y={priceTop + 20}
                  fontSize={10}
                  fill="#ffffff"
                >
                  {hovered.trade_date}
                </text>
                <text
                  x={tooltipX(hoverIndex) + 8}
                  y={priceTop + 36}
                  fontSize={10}
                  fill="#e2e8f0"
                >
                  O {formatNum(hovered.open)} H {formatNum(hovered.high)} L {formatNum(hovered.low)} C{" "}
                  {formatNum(hovered.close)}
                </text>
                <text
                  x={tooltipX(hoverIndex) + 8}
                  y={priceTop + 52}
                  fontSize={10}
                  fill="#e2e8f0"
                >
                  MA5 {formatNum(hovered.ma5)} MA10 {formatNum(hovered.ma10)} MA20{" "}
                  {formatNum(hovered.ma20)}
                </text>
                <text
                  x={tooltipX(hoverIndex) + 8}
                  y={priceTop + 68}
                  fontSize={10}
                  fill="#e2e8f0"
                >
                  MA60 {formatNum(hovered.ma60)} · 量 {Math.round(hovered.volume).toLocaleString()}
                </text>
              </g>
            )}
          </svg>
        </div>
      )}
    </div>
  );
}

export default KlineChart;


