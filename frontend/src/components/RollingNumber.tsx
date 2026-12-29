"use client";

import { useEffect, useRef, useState } from "react";
import useReducedMotion from "@/hooks/useReducedMotion";
import { DURATIONS_MS } from "@/lib/motion";

/**
 * U23: NumberFlow-inspired per-digit odometer roll.
 *
 * Invariant: the visible text node always holds the exact formatted value so
 * `getByText` / screen readers / tabular-nums alignment remain unchanged.
 * During a value change, changed digits briefly animate in an aria-hidden
 * overlay (old digit slides up, new digit slides up from below), then the
 * overlay is removed. First render and reduced-motion never animate.
 */
export default function RollingNumber({
  value,
  className = "",
}: {
  value: number | string;
  className?: string;
}) {
  const formatted = typeof value === "number" ? String(value) : value;
  const reduced = useReducedMotion();
  const prevRef = useRef<string>(formatted);
  const [transition, setTransition] = useState<{ id: number; from: string; to: string } | null>(
    null,
  );

  useEffect(() => {
    const from = prevRef.current;
    prevRef.current = formatted;
    if (reduced || from === formatted || formatted.length !== from.length) {
      setTransition(null);
      return;
    }
    // Only animate when at least one digit changed and the whole string is numeric-shaped.
    const numericLike = /^-?[\d,.%+\s/-]+$/.test(formatted) && /^-?[\d,.%+\s/-]+$/.test(from);
    if (!numericLike) {
      setTransition(null);
      return;
    }
    setTransition((prev) => ({ id: (prev?.id ?? 0) + 1, from, to: formatted }));
    const timer = window.setTimeout(() => setTransition(null), DURATIONS_MS.tick + 40);
    return () => window.clearTimeout(timer);
  }, [formatted, reduced]);

  return (
    <span className={`relative inline-block tabular-nums ${className}`} data-rolling-number="">
      <span className={transition ? "text-transparent" : ""}>{formatted}</span>
      {transition && (
        <span
          key={transition.id}
          aria-hidden="true"
          data-rolling-overlay=""
          className="pointer-events-none absolute inset-0 inline-flex items-baseline tabular-nums"
        >
          {Array.from(formatted).map((char, idx) => {
            const prevChar = transition.from[idx] ?? char;
            const isDigit = /\d/.test(char) && /\d/.test(prevChar);
            if (!isDigit || char === prevChar) {
              return <span key={idx}>{char}</span>;
            }
            return (
              <span key={idx} className="rolling-digit relative inline-block overflow-hidden align-baseline">
                <span className="rolling-digit-out inline-block" data-prev={prevChar}>
                  {prevChar}
                </span>
                <span className="rolling-digit-in inline-block">{char}</span>
              </span>
            );
          })}
        </span>
      )}
    </span>
  );
}
