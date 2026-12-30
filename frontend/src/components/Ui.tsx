"use client";

import { useEffect, useRef, useState, type ReactNode } from "react";
import RollingNumber from "@/components/RollingNumber";
import useReducedMotion from "@/hooks/useReducedMotion";

export const surfaceClass =
  "rounded-xl border border-slate-200 bg-white shadow-sm dark:border-white/10 dark:bg-[#131722]";
export const inputClass =
  "w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-sm text-slate-900 outline-none transition-colors placeholder:text-slate-400 focus:border-blue-500 focus:ring-2 focus:ring-blue-500/20 dark:border-white/10 dark:bg-white/[0.04] dark:text-slate-100";
export const primaryButtonClass =
  "ap-press rounded-lg bg-slate-900 px-3 py-1.5 text-sm font-medium text-white hover:opacity-90 disabled:opacity-40 dark:bg-white dark:text-slate-900";
export const secondaryButtonClass =
  "ap-press rounded-lg border border-slate-200 px-3 py-1.5 text-sm text-slate-600 hover:bg-slate-100 disabled:opacity-40 dark:border-white/10 dark:text-slate-300 dark:hover:bg-white/[0.06]";

export function Card({
  children,
  className = "",
  ...rest
}: React.HTMLAttributes<HTMLDivElement> & { children: ReactNode }) {
  return (
    <div className={`${surfaceClass} ${className}`} {...rest}>
      {children}
    </div>
  );
}

export function SectionCard({
  title,
  subtitle,
  actions,
  children,
  className = "",
  "data-testid": testId,
}: {
  title: ReactNode;
  subtitle?: ReactNode;
  actions?: ReactNode;
  children: ReactNode;
  className?: string;
  "data-testid"?: string;
}) {
  return (
    <section data-testid={testId} className={`${surfaceClass} ${className}`}>
      <div className="flex flex-wrap items-start justify-between gap-2 border-b border-slate-100 px-4 py-3 dark:border-white/[0.06]">
        <div>
          <h2 className="text-sm font-semibold tracking-tight text-slate-900 dark:text-slate-100">{title}</h2>
          {subtitle && <p className="mt-0.5 text-xs text-slate-500 dark:text-slate-400">{subtitle}</p>}
        </div>
        {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
      </div>
      <div className="p-4">{children}</div>
    </section>
  );
}

export function StatGrid({
  children,
  cols = 4,
  className = "",
}: {
  children: ReactNode;
  cols?: 2 | 3 | 4;
  className?: string;
}) {
  const map = {
    2: "grid-cols-1 sm:grid-cols-2",
    3: "grid-cols-1 sm:grid-cols-3",
    4: "grid-cols-2 lg:grid-cols-4",
  } as const;
  return <div className={`grid gap-3 ${map[cols]} ${className}`}>{children}</div>;
}

export function StatCard({
  label,
  value,
  hint,
  tone = "default",
}: {
  label: ReactNode;
  value: ReactNode;
  hint?: ReactNode;
  tone?: "default" | "up" | "down" | "muted";
}) {
  const toneClass =
    tone === "up"
      ? "text-red-600 dark:text-red-400"
      : tone === "down"
        ? "text-green-600 dark:text-emerald-400"
        : tone === "muted"
          ? "text-slate-500 dark:text-slate-400"
          : "text-slate-900 dark:text-slate-100";
  return (
    <div className={`${surfaceClass} px-4 py-3`}>
      <div className="text-[11px] uppercase tracking-wide text-slate-500 dark:text-slate-400">{label}</div>
      <div className={`mt-1 truncate text-xl font-semibold tabular-nums ${toneClass}`}>
        {typeof value === "number" || typeof value === "string" ? (
          <RollingNumber value={value} />
        ) : (
          value
        )}
      </div>
      {hint && <div className="mt-0.5 text-[11px] text-slate-500 dark:text-slate-400">{hint}</div>}
    </div>
  );
}

type PillBox = { left: number; top: number; width: number; height: number };

function useMorphIndicator<T extends string>(
  value: T,
  keys: readonly T[],
  listRef: React.RefObject<HTMLDivElement>,
  buttonRefs: React.MutableRefObject<Record<string, HTMLButtonElement | null>>,
): PillBox | null {
  const [pill, setPill] = useState<PillBox | null>(null);
  const keySignature = keys.join("|");

  // Motion-inspired FLIP measurement: animate one shared pill via transform/width
  // on the --ap-ease-layout / --ap-ease-spring curves instead of per-button jumps.
  useEffect(() => {
    const measure = () => {
      const btn = buttonRefs.current[value];
      if (!btn) return;
      setPill({
        left: btn.offsetLeft,
        top: btn.offsetTop,
        width: btn.offsetWidth,
        height: btn.offsetHeight,
      });
    };
    measure();
    if (typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(measure);
    if (listRef.current) observer.observe(listRef.current);
    return () => observer.disconnect();
  }, [value, keySignature, listRef, buttonRefs]);

  return pill;
}

export function TabGroup<T extends string>({
  tabs,
  value,
  onChange,
  ariaLabel,
  accentGlow = false,
}: {
  tabs: Array<{ key: T; label: string }>;
  value: T;
  onChange: (key: T) => void;
  ariaLabel?: string;
  accentGlow?: boolean;
}) {
  const listRef = useRef<HTMLDivElement | null>(null);
  const buttonRefs = useRef<Record<string, HTMLButtonElement | null>>({});
  const reduced = useReducedMotion();
  const pill = useMorphIndicator(
    value,
    tabs.map((tab) => tab.key),
    listRef,
    buttonRefs,
  );

  return (
    <div
      ref={listRef}
      role="tablist"
      aria-label={ariaLabel}
      className="relative inline-flex flex-wrap items-center gap-1 rounded-xl border border-slate-200 bg-slate-100/70 p-1 dark:border-white/10 dark:bg-white/[0.04]"
    >
      {pill && pill.width > 0 && (
        <span
          aria-hidden="true"
          data-testid="tab-active-pill"
          data-accent-glow={accentGlow ? "true" : undefined}
          data-reduced-motion={reduced ? "true" : undefined}
          className="ap-tab-indicator ap-pill-surface ap-glass-pill ap-island-shadow pointer-events-none absolute rounded-lg"
          style={{
            transform: `translateX(${pill.left}px)`,
            top: `${pill.top}px`,
            width: `${pill.width}px`,
            height: `${pill.height}px`,
          }}
        />
      )}
      {tabs.map((tab) => {
        const active = tab.key === value;
        return (
          <button
            key={tab.key}
            ref={(el) => {
              buttonRefs.current[tab.key] = el;
            }}
            type="button"
            role="tab"
            aria-selected={active}
            data-testid={`tab-${tab.key}`}
            onClick={() => onChange(tab.key)}
            className={`relative z-10 rounded-lg px-3 py-1.5 text-xs font-medium transition-colors ${
              active
                ? "text-slate-900 dark:text-white"
                : "text-slate-500 hover:text-slate-900 dark:text-slate-400 dark:hover:text-slate-100"
            }`}
          >
            {tab.label}
          </button>
        );
      })}
    </div>
  );
}

/** U24: Morph Pill for compact level/range toggles; preserves aria-pressed semantics. */
export function MorphPill<T extends string>({
  options,
  value,
  onChange,
  ariaLabel,
  accentGlow = true,
  className = "",
}: {
  options: Array<{ key: T; label: string; testId?: string }>;
  value: T;
  onChange: (key: T) => void;
  ariaLabel?: string;
  accentGlow?: boolean;
  className?: string;
}) {
  const listRef = useRef<HTMLDivElement | null>(null);
  const buttonRefs = useRef<Record<string, HTMLButtonElement | null>>({});
  const reduced = useReducedMotion();
  const pill = useMorphIndicator(
    value,
    options.map((option) => option.key),
    listRef,
    buttonRefs,
  );

  return (
    <div
      ref={listRef}
      role="group"
      aria-label={ariaLabel}
      className={`relative inline-flex items-center gap-0.5 rounded-full border border-slate-200 bg-slate-100/70 p-0.5 dark:border-white/10 dark:bg-white/[0.04] ${className}`}
    >
      {pill && pill.width > 0 && (
        <span
          aria-hidden="true"
          data-testid="morph-pill-indicator"
          data-accent-glow={accentGlow ? "true" : undefined}
          data-reduced-motion={reduced ? "true" : undefined}
          className="ap-tab-indicator ap-pill-surface ap-glass-pill ap-island-shadow pointer-events-none absolute rounded-full"
          style={{
            transform: `translateX(${pill.left}px)`,
            top: `${pill.top}px`,
            width: `${pill.width}px`,
            height: `${pill.height}px`,
          }}
        />
      )}
      {options.map((option) => {
        const active = option.key === value;
        return (
          <button
            key={option.key}
            ref={(el) => {
              buttonRefs.current[option.key] = el;
            }}
            type="button"
            data-testid={option.testId}
            aria-pressed={active}
            onClick={() => onChange(option.key)}
            className={`relative z-10 rounded-full px-2.5 py-0.5 text-xs transition-colors ${
              active
                ? "text-slate-900 dark:text-white"
                : "text-slate-500 hover:text-slate-900 dark:text-slate-400 dark:hover:text-slate-100"
            }`}
          >
            {option.label}
          </button>
        );
      })}
    </div>
  );
}

export function Badge({
  children,
  tone = "neutral",
  className = "",
  ...rest
}: React.HTMLAttributes<HTMLSpanElement> & {
  tone?: "neutral" | "up" | "down" | "warn" | "info" | "muted";
}) {
  const map = {
    neutral: "border-slate-200 bg-slate-100 text-slate-700 dark:border-white/10 dark:bg-white/[0.06] dark:text-slate-300",
    up: "border-red-200 bg-red-50 text-red-700 dark:border-red-500/20 dark:bg-red-500/10 dark:text-red-300",
    down:
      "border-emerald-200 bg-emerald-50 text-emerald-700 dark:border-emerald-500/20 dark:bg-emerald-500/10 dark:text-emerald-300",
    warn: "border-amber-200 bg-amber-50 text-amber-700 dark:border-amber-500/20 dark:bg-amber-500/10 dark:text-amber-300",
    info: "border-blue-200 bg-blue-50 text-blue-700 dark:border-blue-500/20 dark:bg-blue-500/10 dark:text-blue-300",
    muted: "border-transparent bg-slate-100 text-slate-500 dark:bg-white/[0.04] dark:text-slate-400",
  } as const;
  return (
    <span
      className={`inline-flex items-center rounded-full border px-2 py-0.5 text-[11px] font-medium tabular-nums ${map[tone]} ${className}`}
      {...rest}
    >
      {children}
    </span>
  );
}

export function TableShell({
  children,
  className = "",
}: {
  children: ReactNode;
  className?: string;
}) {
  return (
    <div className={`overflow-x-auto rounded-xl border border-slate-200 dark:border-white/10 ${className}`}>
      <table className="w-full text-sm tabular-nums">{children}</table>
    </div>
  );
}

export function EmptyHint({ children }: { children: ReactNode }) {
  return (
    <div className="rounded-xl border border-dashed border-slate-200 px-4 py-6 text-center text-xs text-slate-500 dark:border-white/10 dark:text-slate-400">
      {children}
    </div>
  );
}

