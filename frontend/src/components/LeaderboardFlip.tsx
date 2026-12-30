"use client";

import { useEffect, useLayoutEffect, useRef, type ReactNode } from "react";
import useReducedMotion from "@/hooks/useReducedMotion";
import { DURATIONS_MS, EASING_CSS } from "@/lib/motion";

const useIsoLayoutEffect = typeof window !== "undefined" ? useLayoutEffect : useEffect;

/**
 * U24: native getBoundingClientRect FLIP animation for leaderboard/screener row reordering.
 * Works on `<tbody>` or `<div>`; children must expose `data-flip-key` on each row.
 */
export default function LeaderboardFlip({
  orderKey,
  children,
  as = "div",
  className = "",
  "data-testid": testId = "leaderboard-flip",
}: {
  orderKey: string;
  children: ReactNode;
  as?: "div" | "tbody";
  className?: string;
  "data-testid"?: string;
}) {
  const reduced = useReducedMotion();
  const containerRef = useRef<HTMLElement | null>(null);
  const prevRects = useRef<Map<string, number>>(new Map());
  const prevOrder = useRef<string>(orderKey);

  useIsoLayoutEffect(() => {
    const el = containerRef.current;
    if (!el) return;
    const rows = Array.from(el.querySelectorAll<HTMLElement>("[data-flip-key]"));
    const nextRects = new Map<string, number>();
    for (const row of rows) {
      const key = row.dataset.flipKey;
      if (!key) continue;
      const top = row.getBoundingClientRect().top;
      nextRects.set(key, top);
      if (reduced || prevOrder.current === orderKey) continue;
      const prevTop = prevRects.current.get(key);
      if (prevTop === undefined) continue;
      const delta = prevTop - top;
      if (Math.abs(delta) < 1) continue;
      row.style.transition = "none";
      row.style.transform = `translate3d(0, ${delta}px, 0)`;
      requestAnimationFrame(() => {
        row.style.transition = `transform ${DURATIONS_MS.layout}ms ${EASING_CSS.layout}`;
        row.style.transform = "";
      });
    }
    prevRects.current = nextRects;
    prevOrder.current = orderKey;
  }, [orderKey, reduced, children]);

  const Tag = as as "div";
  return (
    <Tag ref={containerRef as never} data-testid={testId} data-flip-order={orderKey} className={className}>
      {children}
    </Tag>
  );
}
