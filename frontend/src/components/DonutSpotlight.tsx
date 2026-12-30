"use client";

import { useState } from "react";
import useReducedMotion from "@/hooks/useReducedMotion";

export interface DonutSegment {
  key: string;
  label: string;
  value: number;
  amount?: number;
  color?: string;
}

const PALETTE = ["#2563eb", "#7c3aed", "#059669", "#d97706", "#dc2626", "#0891b2", "#64748b", "#9333ea"];

/** U24: native SVG donut spotlight — hover/focus enlarges a slice and dims the rest. */
export default function DonutSpotlight({
  segments,
  totalLabel = "持仓合计",
  formatAmount,
  "data-testid": testId = "donut-spotlight",
}: {
  segments: DonutSegment[];
  totalLabel?: string;
  formatAmount?: (value: number) => string;
  "data-testid"?: string;
}) {
  const reduced = useReducedMotion();
  const [activeKey, setActiveKey] = useState<string | null>(null);
  const valid = segments.filter((s) => Number.isFinite(s.value) && s.value > 0);
  const total = valid.reduce((sum, s) => sum + s.value, 0);
  const radius = 54;
  const circumference = 2 * Math.PI * radius;
  const fmt = formatAmount ?? ((v: number) => v.toFixed(2));
  const active = valid.find((s) => s.key === activeKey) ?? null;

  if (total <= 0) {
    return (
      <div data-testid={testId} className="text-xs text-slate-500">
        暂无持仓分布数据
      </div>
    );
  }

  let cumulative = 0;
  return (
    <div data-testid={testId} data-reduced-motion={reduced ? "true" : "false"} className="ap-glass-pill inline-flex flex-wrap items-center gap-3 p-2">
      <svg viewBox="0 0 160 160" className="h-40 w-40" role="img" aria-label="持仓分布聚光环形图">
        <circle cx={80} cy={80} r={radius} fill="none" stroke="currentColor" strokeOpacity={0.08} strokeWidth={18} />
        {valid.map((seg, idx) => {
          const fraction = seg.value / total;
          const dash = Math.max(0, fraction * circumference - 1.5);
          const offset = -cumulative * circumference;
          cumulative += fraction;
          const isActive = activeKey === seg.key;
          const dimmed = activeKey !== null && !isActive;
          return (
            <circle
              key={seg.key}
              data-testid={`${testId}-slice-${seg.key}`}
              data-active={isActive ? "true" : "false"}
              cx={80}
              cy={80}
              r={radius}
              fill="none"
              stroke={seg.color ?? PALETTE[idx % PALETTE.length]}
              strokeWidth={isActive ? 22 : 18}
              strokeDasharray={`${dash} ${circumference - dash}`}
              strokeDashoffset={offset}
              transform="rotate(-90 80 80)"
              opacity={dimmed ? 0.28 : 1}
              tabIndex={0}
              onMouseEnter={() => setActiveKey(seg.key)}
              onMouseLeave={() => setActiveKey(null)}
              onFocus={() => setActiveKey(seg.key)}
              onBlur={() => setActiveKey(null)}
              style={{ cursor: "pointer", transition: reduced ? "none" : "opacity 240ms ease, stroke-width 240ms ease" }}
            >
              <title>{`${seg.label}: ${(fraction * 100).toFixed(1)}% (${fmt(seg.amount ?? seg.value)})`}</title>
            </circle>
          );
        })}
        <text x={80} y={72} textAnchor="middle" fontSize={9} fill="currentColor" fillOpacity={0.6}>
          {active ? active.label : totalLabel}
        </text>
        <text x={80} y={87} textAnchor="middle" fontSize={15} fontWeight={600} fill="currentColor" className="tabular-nums" data-testid={`${testId}-center-pct`}>
          {active ? `${((active.value / total) * 100).toFixed(1)}%` : fmt(total)}
        </text>
        {active && (
          <text x={80} y={101} textAnchor="middle" fontSize={9} fill="currentColor" fillOpacity={0.7} className="tabular-nums" data-testid={`${testId}-center-amount`}>
            {fmt(active.amount ?? active.value)}
          </text>
        )}
      </svg>
      <ul className="min-w-[120px] space-y-1 text-[11px]">
        {valid.map((seg, idx) => (
          <li
            key={seg.key}
            data-testid={`${testId}-legend-${seg.key}`}
            onMouseEnter={() => setActiveKey(seg.key)}
            onMouseLeave={() => setActiveKey(null)}
            className={`flex items-center gap-1.5 tabular-nums ${activeKey === seg.key ? "font-semibold" : "text-slate-500 dark:text-slate-400"}`}
          >
            <span aria-hidden="true" className="inline-block h-2 w-2 rounded-full" style={{ background: seg.color ?? PALETTE[idx % PALETTE.length] }} />
            <span className="min-w-0 flex-1 truncate">{seg.label}</span>
            <span>{((seg.value / total) * 100).toFixed(1)}%</span>
          </li>
        ))}
      </ul>
    </div>
  );
}
