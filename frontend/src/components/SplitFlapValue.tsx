"use client";

import { useEffect, useRef, useState } from "react";
import useReducedMotion from "@/hooks/useReducedMotion";
import { DURATIONS_MS } from "@/lib/motion";

/**
 * U24: lightweight mechanical split-flap digits for core index / asset values.
 * Visual characters are real text nodes (tabular-nums, screen-reader & test safe);
 * only changed digit characters flap, and reduced-motion disables the flip entirely.
 */
export default function SplitFlapValue({
  value,
  className = "",
  "data-testid": testId = "split-flap-value",
}: {
  value: string | number;
  className?: string;
  "data-testid"?: string;
}) {
  const reduced = useReducedMotion();
  const formatted = typeof value === "number" ? String(value) : value;
  const prevRef = useRef<string>(formatted);
  const [flip, setFlip] = useState<{ id: number; from: string } | null>(null);
  const timer = useRef<number | null>(null);

  useEffect(
    () => () => {
      if (timer.current !== null) window.clearTimeout(timer.current);
    },
    [],
  );

  useEffect(() => {
    const from = prevRef.current;
    if (from !== formatted && !reduced) {
      setFlip({ id: Date.now() + Math.random(), from });
      if (timer.current !== null) window.clearTimeout(timer.current);
      timer.current = window.setTimeout(() => setFlip(null), DURATIONS_MS.layout + 40);
    }
    prevRef.current = formatted;
  }, [formatted, reduced]);

  return (
    <span
      data-testid={testId}
      data-flipping={flip ? "true" : "false"}
      data-reduced-motion={reduced ? "true" : "false"}
      aria-label={formatted}
      className={`inline-flex items-center gap-px tabular-nums ${className}`}
    >
      {Array.from(formatted).map((char, idx) => {
        const prevChar = flip?.from[idx] ?? char;
        const changed = Boolean(flip) && /\d/.test(char) && /\d/.test(prevChar) && char !== prevChar;
        return (
          <span
            key={`${flip?.id ?? "stable"}-${idx}`}
            aria-hidden="true"
            data-flap-changed={changed ? "true" : undefined}
            className={`inline-flex min-w-[0.62em] items-center justify-center rounded-[3px] border border-slate-200/70 bg-slate-50/80 px-0.5 leading-tight dark:border-white/10 dark:bg-white/[0.05] ${
              changed ? "ap-flap-in" : ""
            }`}
          >
            {char}
          </span>
        );
      })}
    </span>
  );
}
