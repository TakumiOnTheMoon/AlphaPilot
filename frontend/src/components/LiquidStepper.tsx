"use client";

import { useEffect, useId, useRef, useState } from "react";
import useReducedMotion from "@/hooks/useReducedMotion";
import type { ThinkingStepState } from "@/components/ThinkingPill";

export interface LiquidStep {
  key: string;
  label: string;
  state?: ThinkingStepState;
}

const STATE_LABELS: Record<ThinkingStepState, string> = {
  pending: "待执行",
  active: "进行中",
  done: "已完成",
};

/**
 * U24: Liquid Glass stepper.
 * Running: fluid progress pipeline with expandable checklist.
 * Done: collapses to a single line (`已完成 · 2.8s`), click to re-expand.
 */
export default function LiquidStepper({
  status = "running",
  steps = [],
  label = "正在分析…",
  doneLabel,
  elapsedMs,
  defaultExpanded,
  className = "",
  "data-testid": testId = "liquid-stepper",
}: {
  status?: "running" | "done";
  steps?: LiquidStep[];
  label?: string;
  doneLabel?: string;
  elapsedMs?: number;
  defaultExpanded?: boolean;
  className?: string;
  "data-testid"?: string;
}) {
  const reduced = useReducedMotion();
  const [expanded, setExpanded] = useState(defaultExpanded ?? status === "running");
  const startedAtRef = useRef<number>(Date.now());
  const [measuredMs, setMeasuredMs] = useState<number | null>(null);
  const contentId = useId();

  useEffect(() => {
    if (status === "running") {
      startedAtRef.current = Date.now();
      setMeasuredMs(null);
      setExpanded(defaultExpanded ?? true);
    } else {
      setMeasuredMs(elapsedMs ?? Math.max(0, Date.now() - startedAtRef.current));
      setExpanded(defaultExpanded ?? false);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [status]);

  const activeIndex = Math.max(0, steps.findIndex((step) => step.state === "active"));
  const resolvedSteps = steps.map((step, idx) => ({
    ...step,
    resolvedState:
      step.state ??
      (status === "done" ? "done" : idx < activeIndex ? "done" : idx === activeIndex ? "active" : "pending"),
  }));
  const doneCount = resolvedSteps.filter((s) => s.resolvedState === "done").length;
  const activeCount = resolvedSteps.filter((s) => s.resolvedState === "active").length;
  const rawProgress =
    status === "done"
      ? 1
      : steps.length === 0
        ? 0.2
        : Math.min(0.95, (doneCount + activeCount * 0.35) / steps.length);
  const progress = Math.round(rawProgress * 100);
  const durationSec = ((elapsedMs ?? measuredMs ?? 0) / 1000).toFixed(1);
  const headline = status === "done" ? (doneLabel ?? `已完成 · ${durationSec}s`) : label;

  return (
    <div
      data-testid={testId}
      data-status={status}
      data-expanded={expanded ? "true" : "false"}
      data-progress={String(progress)}
      data-reduced-motion={reduced ? "true" : "false"}
      className={`ap-glass-pill ap-glow-ring inline-flex max-w-full flex-col ${className}`}
    >

      <button
        type="button"
        data-testid={`${testId}-toggle`}
        aria-expanded={expanded}
        aria-controls={contentId}
        onClick={() => setExpanded((prev) => !prev)}
        className="flex w-full items-center gap-2 rounded-full px-3.5 py-1.5 text-left text-xs font-medium text-slate-700 dark:text-slate-200"
      >
        {status === "running" ? (
          <span
            aria-hidden="true"
            className={`inline-block h-2 w-2 shrink-0 rounded-full bg-blue-500 ${reduced ? "" : "ap-thinking-dot"}`}
          />
        ) : (
          <svg
            aria-hidden="true"
            viewBox="0 0 16 16"
            className="h-3.5 w-3.5 shrink-0 text-emerald-600 dark:text-emerald-400"
            fill="none"
            stroke="currentColor"
            strokeWidth="2"
          >
            <path d="m3 8 3.5 3.5L13 5" />
          </svg>
        )}
        <span data-testid={`${testId}-status`} className="truncate tabular-nums">
          {headline}
        </span>
        <svg
          aria-hidden="true"
          viewBox="0 0 16 16"
          className={`ml-auto h-3 w-3 shrink-0 text-slate-400 transition-transform ${expanded ? "rotate-180" : ""}`}
          fill="none"
          stroke="currentColor"
          strokeWidth="1.8"
        >
          <path d="m4 6 4 4 4-4" />
        </svg>
      </button>
      <div className="px-3.5">
        <div className="h-0.5 w-full overflow-hidden rounded-full bg-slate-200/70 dark:bg-white/10">
          <span
            data-testid={`${testId}-progress`}
            className={`block h-full rounded-full transition-[width] ${reduced ? "bg-blue-500" : "ap-fluid-bar"}`}
            style={{ width: `${progress}%` }}
          />
        </div>
      </div>
      <div
        id={contentId}
        data-testid={`${testId}-steps`}
        data-open={expanded ? "true" : "false"}
        aria-hidden={!expanded}
        className="ap-collapse-grid"
      >
        <div className="overflow-hidden">
          <ol
            aria-label="分析步骤"
            className="space-y-1.5 border-t border-slate-100 px-3.5 pb-2.5 pt-2 text-[11px] text-slate-500 dark:border-white/[0.06] dark:text-slate-400"
          >
            {resolvedSteps.map((step) => (
              <li
                key={step.key}
                data-testid={`${testId}-step-${step.key}`}
                data-step-state={step.resolvedState}
                className="flex items-center gap-2"
              >
                <span
                  aria-hidden="true"
                  className={`inline-flex h-3.5 w-3.5 shrink-0 items-center justify-center rounded-full border ${
                    step.resolvedState === "done"
                      ? "border-emerald-500 bg-emerald-500 text-white"
                      : step.resolvedState === "active"
                        ? "border-blue-500 bg-blue-500/15"
                        : "border-slate-300 dark:border-white/20"
                  }`}
                >
                  {step.resolvedState === "done" ? (
                    <svg viewBox="0 0 16 16" className="h-2.5 w-2.5" fill="none" stroke="currentColor" strokeWidth="2.4">
                      <path d="m3 8 3.5 3.5L13 5" />
                    </svg>
                  ) : step.resolvedState === "active" ? (
                    <span className={`h-1.5 w-1.5 rounded-full bg-blue-500 ${reduced ? "" : "ap-thinking-dot"}`} />
                  ) : null}
                </span>
                <span className={step.resolvedState === "done" ? "opacity-70" : ""}>{step.label}</span>
                <span className="sr-only">{STATE_LABELS[step.resolvedState]}</span>
              </li>
            ))}
          </ol>
        </div>
      </div>
    </div>
  );
}

