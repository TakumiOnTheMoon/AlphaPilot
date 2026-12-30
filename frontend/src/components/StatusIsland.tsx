"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import useReducedMotion from "@/hooks/useReducedMotion";
import {
  fetchAlertEvents,
  fetchAuthMe,
  fetchAutoSyncStatus,
  fetchLatestQuotes,
} from "@/lib/api";

export interface StatusIslandState {
  mode: "silent" | "sync" | "alert" | "reconnect";
  summary: string;
  href: "/system" | "/alerts";
  progress?: number;
}

/** U24: Dynamic Island top-right status capsule; silent by default,弹性展开 on active ops. */
export default function StatusIsland({
  state,
  "data-testid": testId = "status-island",
}: {
  state?: StatusIslandState;
  "data-testid"?: string;
}) {
  const reduced = useReducedMotion();
  const [auto, setAuto] = useState<StatusIslandState>({ mode: "silent", summary: "行情静默观察", href: "/system" });

  useEffect(() => {
    if (state) return;
    let active = true;
    async function poll() {
      try {
        const me = await fetchAuthMe();
        if (!active) return;
        if (me.auth_required && !me.authenticated) {
          setAuto({ mode: "silent", summary: "行情静默观察", href: "/system" });
          return;
        }
        const [alerts, sync, quotes] = await Promise.all([
          fetchAlertEvents({ is_read: false, limit: 1 }).catch(() => null),
          fetchAutoSyncStatus().catch(() => null),
          fetchLatestQuotes().catch(() => null),
        ]);
        if (!active) return;
        const unread = alerts?.total ?? 0;
        const syncRunning = sync?.last_status === "running" || sync?.history?.[0]?.status === "running";
        const quotesLive = quotes?.mode === "direct" || quotes?.mode === "ingest";
        if (unread > 0) {
          setAuto({ mode: "alert", summary: `${unread} 条未读告警`, href: "/alerts" });
        } else if (syncRunning) {
          setAuto({ mode: "sync", summary: "盘后同步进行中", href: "/system", progress: 60 });
        } else if (!quotesLive) {
          setAuto({ mode: "silent", summary: "离线研究模式", href: "/system" });
        } else {
          setAuto({ mode: "silent", summary: "实时报价已就绪", href: "/system" });
        }
      } catch {
        if (active) setAuto({ mode: "silent", summary: "行情静默观察", href: "/system" });
      }
    }
    void poll();
    const timer = window.setInterval(() => void poll(), 60_000);
    return () => {
      active = false;
      window.clearInterval(timer);
    };
  }, [state]);

  const current = state ?? auto;
  const expanded = current.mode !== "silent";
  return (
    <div
      data-testid={testId}
      data-mode={current.mode}
      data-expanded={expanded ? "true" : "false"}
      data-reduced-motion={reduced ? "true" : "false"}
      className={`fixed right-3 top-16 z-30 sm:right-5 ${expanded ? "ap-glow-ring" : ""}`}
    >
      <Link
        href={current.href}
        data-testid={`${testId}-link`}
        aria-expanded={expanded}
        aria-label={`${current.summary} · 点击前往${current.href === "/alerts" ? "告警中心" : "系统状态"}`}
        data-active={expanded ? "true" : undefined}
        className={`ap-glass-pill ap-island-shadow flex items-center gap-2 px-3 py-1.5 text-xs text-slate-600 transition-transform dark:text-slate-200 ${
          expanded && !reduced ? "ap-pop" : ""
        }`}
      >
        <span
          aria-hidden="true"
          className={`inline-block h-1.5 w-1.5 shrink-0 rounded-full ${
            current.mode === "alert"
              ? "bg-red-500"
              : current.mode === "sync" || current.mode === "reconnect"
                ? "bg-amber-500"
                : "bg-emerald-500/80"
          }`}
        />
        <span data-testid={`${testId}-summary`} className="truncate tabular-nums">
          {current.summary}
        </span>
        {expanded && <span className="text-[10px] text-blue-600 dark:text-blue-400">→</span>}
      </Link>
      <div
        data-testid={`${testId}-details`}
        data-open={expanded ? "true" : "false"}
        className="ap-collapse-grid"
      >
        <div className="overflow-hidden">
          <div className="mt-1 rounded-xl border border-slate-200/70 px-3 py-1.5 text-[11px] text-slate-500 dark:border-white/10 dark:text-slate-400">
            {current.mode === "sync" && (
              <span data-testid={`${testId}-progress`} className="block h-1 rounded-full bg-blue-500/60">
                <span className="block h-full rounded-full bg-blue-500" style={{ width: `${current.progress ?? 60}%` }} />
              </span>
            )}
            <span className="sr-only">灵动岛状态详情</span>
          </div>
        </div>
      </div>
    </div>
  );
}
