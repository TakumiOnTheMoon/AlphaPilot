"use client";

import { useEffect, useRef, useState, type ReactNode } from "react";
import useReducedMotion from "@/hooks/useReducedMotion";
import { DURATIONS_MS } from "@/lib/motion";

export interface InlineAction {
  key: string;
  label: string;
  doneLabel?: string;
  onRun: () => void | Promise<void>;
  testId?: string;
  disabled?: boolean;
  dataAttributes?: Record<string, string>;
  doneContent?: ReactNode;
}

/**
 * U24: floating Liquid Glass inline action capsule with emerald completion glow.
 * Supports self-contained `actions` or wrapper `children` mode (preserves existing button semantics).
 */
export default function InlineActionBar({
  actions,
  children,
  completed = false,
  ariaLabel = "快捷操作",
  className = "",
  "data-testid": testId = "inline-action-bar",
}: {
  actions?: InlineAction[];
  children?: ReactNode;
  completed?: boolean;
  ariaLabel?: string;
  className?: string;
  "data-testid"?: string;
}) {
  const reduced = useReducedMotion();
  const [doneKey, setDoneKey] = useState<string | null>(null);
  const [busyKey, setBusyKey] = useState<string | null>(null);
  const timer = useRef<number | null>(null);

  useEffect(
    () => () => {
      if (timer.current !== null) window.clearTimeout(timer.current);
    },
    [],
  );

  async function run(action: InlineAction) {
    if (busyKey) return;
    setBusyKey(action.key);
    try {
      await action.onRun();
      setDoneKey(action.key);
      if (timer.current !== null) window.clearTimeout(timer.current);
      timer.current = window.setTimeout(() => setDoneKey(null), DURATIONS_MS.success);
    } finally {
      setBusyKey(null);
    }
  }

  const isCompleted = completed || doneKey !== null;

  return (
    <div
      data-testid={testId}
      data-completed={isCompleted ? "true" : "false"}
      data-active={isCompleted ? "true" : undefined}
      data-reduced-motion={reduced ? "true" : "false"}
      role="group"
      aria-label={ariaLabel}
      className={`ap-glass-pill ap-glow-ring inline-flex flex-wrap items-center gap-1 px-1.5 py-1 text-xs ${className}`}
    >
      {children ??
        actions?.map((action) => {
          const done = doneKey === action.key;
          return (
            <button
              key={action.key}
              type="button"
              data-testid={action.testId ?? `${testId}-${action.key}`}
              data-done={done ? "true" : "false"}
              disabled={action.disabled || busyKey !== null}
              onClick={() => void run(action)}
              {...action.dataAttributes}
              className={`ap-press rounded-full px-2.5 py-0.5 text-xs disabled:opacity-40 ${
                done ? "text-emerald-700 dark:text-emerald-300" : "text-slate-600 dark:text-slate-300"
              }`}
            >
              {done ? (
                action.doneContent ?? (
                  <span className={`inline-flex items-center gap-1 ${reduced ? "" : "ap-pop"}`}>
                    <svg aria-hidden="true" viewBox="0 0 16 16" className="h-3 w-3" fill="none" stroke="currentColor" strokeWidth="2">
                      <path d="m3 8 3.5 3.5L13 5" />
                    </svg>
                    {action.doneLabel ?? "已完成"}
                  </span>
                )
              ) : (
                action.label
              )}
            </button>
          );
        })}
    </div>
  );
}
