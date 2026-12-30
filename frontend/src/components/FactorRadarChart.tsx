"use client";

import { useEffect, useRef, useState } from "react";
import useReducedMotion from "@/hooks/useReducedMotion";
import { DURATIONS_MS, EASINGS } from "@/lib/motion";

export interface RadarAxis {
  key: string;
  label: string;
  value: number; // normalized 0..100
  raw?: string;
}

/** U24: native SVG 5-axis radar with smooth vertex morph and centered score hub. */
export default function FactorRadarChart({
  axes,
  score,
  title = "五维因子雷达",
  "data-testid": testId = "factor-radar-chart",
}: {
  axes: RadarAxis[];
  score?: number | null;
  title?: string;
  "data-testid"?: string;
}) {
  const reduced = useReducedMotion();
  const values = axes.map((a) => Math.max(0, Math.min(100, Number.isFinite(a.value) ? a.value : 0)));
  const valuesKey = values.join("|");
  const [rendered, setRendered] = useState<number[]>(values);
  const renderedRef = useRef<number[]>(values);
  const [hovered, setHovered] = useState<number | null>(null);

  useEffect(() => {
    const from = renderedRef.current.length === values.length ? renderedRef.current : values;
    if (reduced) {
      renderedRef.current = values;
      setRendered(values);
      return;
    }
    const start = performance.now();
    let raf = 0;
    const step = (now: number) => {
      const t = Math.min(1, (now - start) / DURATIONS_MS.layout);
      const eased = EASINGS.layout(t);
      const next = values.map((target, i) => (from[i] ?? target) + (target - (from[i] ?? target)) * eased);
      renderedRef.current = next;
      setRendered(next);
      if (t < 1) raf = requestAnimationFrame(step);
    };
    raf = requestAnimationFrame(step);
    return () => cancelAnimationFrame(raf);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [valuesKey, reduced]);

  if (axes.length < 3) {
    return (
      <div data-testid={testId} className="text-xs text-slate-500">
        暂无雷达数据
      </div>
    );
  }

  const cx = 110;
  const cy = 110;
  const radius = 72;
  const angle = (i: number) => -Math.PI / 2 + (i * 2 * Math.PI) / axes.length;
  const point = (i: number, ratio: number) => ({
    x: cx + Math.cos(angle(i)) * radius * ratio,
    y: cy + Math.sin(angle(i)) * radius * ratio,
  });
  const polygon = rendered
    .map((v, i) => {
      const p = point(i, v / 100);
      return `${p.x.toFixed(1)},${p.y.toFixed(1)}`;
    })
    .join(" ");
  const active = hovered !== null ? axes[hovered] : null;

  return (
    <div data-testid={testId} data-reduced-motion={reduced ? "true" : "false"} className="ap-glass-pill inline-block p-2">
      <svg
        viewBox="0 0 220 220"
        className="h-52 w-52"
        role="img"
        aria-label={active ? `${title}：${active.label} ${active.raw ?? active.value.toFixed(1)}` : title}
      >
        {[0.25, 0.5, 0.75, 1].map((r) => (
          <polygon
            key={r}
            points={axes.map((_, i) => { const p = point(i, r); return `${p.x.toFixed(1)},${p.y.toFixed(1)}`; }).join(" ")}
            fill="none"
            stroke="currentColor"
            strokeOpacity={0.12}
            strokeWidth={1}
          />
        ))}
        {axes.map((axis, i) => {
          const p = point(i, 1);
          const label = point(i, 1.24);
          return (
            <g key={axis.key}>
              <line x1={cx} y1={cy} x2={p.x} y2={p.y} stroke="currentColor" strokeOpacity={0.14} />
              <text
                x={label.x}
                y={label.y}
                fontSize={9}
                textAnchor="middle"
                dominantBaseline="middle"
                fill="currentColor"
                fillOpacity={hovered === i ? 1 : 0.65}
                className={hovered === i ? "font-semibold" : ""}
              >
                {axis.label}
              </text>
            </g>
          );
        })}
        <polygon
          data-testid={`${testId}-polygon`}
          points={polygon}
          fill="rgba(59, 130, 246, 0.22)"
          stroke="#2563eb"
          strokeWidth={1.8}
          strokeLinejoin="round"
        />
        {rendered.map((v, i) => {
          const p = point(i, v / 100);
          return (
            <circle
              key={axes[i].key}
              data-testid={`${testId}-vertex-${axes[i].key}`}
              cx={p.x}
              cy={p.y}
              r={hovered === i ? 4.5 : 2.8}
              fill={hovered === i ? "#0ea5e9" : "#2563eb"}
              onMouseEnter={() => setHovered(i)}
              onMouseLeave={() => setHovered(null)}
            >
              <title>{`${axes[i].label}: ${axes[i].raw ?? v.toFixed(1)}`}</title>
            </circle>
          );
        })}
        <circle cx={cx} cy={cy} r={23} className="fill-white/90 dark:fill-[#131722]" stroke="#2563eb" strokeOpacity={0.35} />
        <text x={cx} y={cy - 3} textAnchor="middle" fontSize={8} fill="currentColor" fillOpacity={0.6}>
          {active ? active.label : title}
        </text>
        <text x={cx} y={cy + 10} textAnchor="middle" fontSize={12} fontWeight={600} fill="currentColor" className="tabular-nums">
          {active ? (active.raw ?? active.value.toFixed(1)) : score === null || score === undefined ? "--" : score.toFixed(1)}
        </text>
      </svg>
    </div>
  );
}
