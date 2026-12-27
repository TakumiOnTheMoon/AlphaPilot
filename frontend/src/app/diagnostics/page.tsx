"use client";

import { useCallback, useEffect, useState } from "react";
import AlertRulesPanel from "@/components/AlertRulesPanel";
import NotificationChannelsPanel from "@/components/NotificationChannelsPanel";
import PeriodicReportCard from "@/components/PeriodicReportCard";
import AuthRequiredNotice from "@/components/AuthRequiredNotice";
import RuntimeConfigCard from "@/components/RuntimeConfigCard";
import AnalyticsLeaderboard from "@/components/AnalyticsLeaderboard";
import AlertDryRunPanel from "@/components/AlertDryRunPanel";
import BatchStressCompare from "@/components/BatchStressCompare";
import DataQualityAuditPanel from "@/components/DataQualityAuditPanel";
import SignalMatrixPanel from "@/components/SignalMatrixPanel";
import CorrelationMatrixPanel from "@/components/CorrelationMatrixPanel";
import { ErrorState, LoadingState } from "@/components/StateViews";
import {
  ApiError,
  cleanupDiagnostics,
  fetchAuthMe,
  fetchDiagnosticEvents,
  fetchDiagnosticJobs,
  fetchDiagnosticsSummary,
  type AuthMe,
  type DiagnosticEventItem,
  type DiagnosticJobItem,
  type DiagnosticsSummary,
} from "@/lib/api";
import { formatDateTime } from "@/lib/format";

function errText(err: unknown): string {
  return err instanceof ApiError ? `${err.code}: ${err.message}` : "unknown error";
}

type LoadState = "loading" | "ok" | "error";

export default function DiagnosticsPage() {
  const [state, setState] = useState<LoadState>("loading");
  const [data, setData] = useState<DiagnosticsSummary | null>(null);
  const [auth, setAuth] = useState<AuthMe | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [severity, setSeverity] = useState("");
  const [source, setSource] = useState("");
  const [notice, setNotice] = useState<string | null>(null);
  const [cleaning, setCleaning] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [preview, setPreview] = useState<{ cooldowns: number; events: number } | null>(null);

  async function onDryRun() {
    setCleaning(true);
    setNotice(null);
    try {
      const res = await cleanupDiagnostics(30, true);
      setPreview({ cooldowns: res.expired_cooldowns_removed, events: res.old_events_removed });
      setConfirming(true);
    } catch (err) {
      setNotice(errText(err));
    } finally {
      setCleaning(false);
    }
  }

  const [events, setEvents] = useState<DiagnosticEventItem[]>([]);
  const [nextEventOffset, setNextEventOffset] = useState<number | null>(null);
  const [eventTotal, setEventTotal] = useState(0);
  const [jobs, setJobs] = useState<DiagnosticJobItem[]>([]);
  const [loadingMore, setLoadingMore] = useState(false);

  const load = useCallback(
    async (showLoading = true) => {
      if (showLoading) setState("loading");
      setError(null);
      try {
        const me = await fetchAuthMe().catch(() => null);
        setAuth(me);
        if (me?.auth_required && !me.authenticated) {
          setState("ok");
          return;
        }
        const [summary, ev, jb] = await Promise.all([
          fetchDiagnosticsSummary(),
          fetchDiagnosticEvents({
            severity: severity || undefined,
            source: source || undefined,
            limit: 20,
            offset: 0,
          }),
          fetchDiagnosticJobs({ limit: 10, offset: 0 }),
        ]);
        setData(summary);
        setEvents(ev.items);
        setNextEventOffset(ev.next_offset);
        setEventTotal(ev.total);
        setJobs(jb.items);
        setState("ok");
      } catch (err) {
        setError(errText(err));
        setState("error");
      }
    },
    [severity, source],
  );

  async function loadMoreEvents() {
    if (nextEventOffset === null) return;
    setLoadingMore(true);
    try {
      const res = await fetchDiagnosticEvents({
        severity: severity || undefined,
        source: source || undefined,
        limit: 20,
        offset: nextEventOffset,
      });
      setEvents((prev) => [...prev, ...res.items]);
      setNextEventOffset(res.next_offset);
      setEventTotal(res.total);
    } catch (err) {
      setNotice(errText(err));
    } finally {
      setLoadingMore(false);
    }
  }


  useEffect(() => {
    void load();
  }, [load]);

  async function onCleanup() {
    setCleaning(true);
    setNotice(null);
    try {
      const res = await cleanupDiagnostics(30);
      if (res.status === "skipped") {
        setNotice(`本次清理已跳过（${res.reason ?? "节流/锁保护"}），未删除记录。`);
      } else {
        setNotice(
          `已清理过期冷却键 ${res.expired_cooldowns_removed} 条、超期运行事件 ${res.old_events_removed} 条。`,
        );
      }
      setConfirming(false);
      setPreview(null);
      await load(false);
    } catch (err) {
      setNotice(errText(err));
    } finally {
      setCleaning(false);
    }
  }

  const authRequired = auth !== null && auth.auth_required && !auth.authenticated;

  return (
    <div className="mx-auto max-w-6xl px-4 py-6">
      <PeriodicReportCard />
      <NotificationChannelsPanel />
      <AlertRulesPanel />
      <div className="mb-4 flex flex-wrap items-center gap-2">
        <h1 className="text-xl font-semibold">运维诊断</h1>
        <span className="rounded bg-amber-100 px-2 py-0.5 text-xs font-medium text-amber-800 dark:bg-amber-900 dark:text-amber-200">
          轻量自闭环 · 本地 PostgreSQL
        </span>
        <button
          type="button"
          data-testid="diagnostics-refresh"
          onClick={() => void load()}
          className="ml-auto rounded border border-slate-300 px-3 py-1 text-xs hover:bg-slate-100 dark:border-white/10 dark:hover:bg-white/[0.06]"
        >
          刷新
        </button>
      </div>

      <nav
        data-testid="diagnostics-anchor-nav"
        aria-label="诊断页区块导航"
        className="sticky top-14 z-20 -mx-4 mb-4 flex gap-1.5 overflow-x-auto border-y border-slate-200 bg-white/90 px-4 py-2 backdrop-blur dark:border-white/10 dark:bg-[#131722]/90"
      >
        {[
          { id: "overview", label: "总览" },
          { id: "runtime-config", label: "运行配置" },
          { id: "leaderboard", label: "评分榜" },
          { id: "signal-matrix", label: "信号矩阵" },
          { id: "correlation", label: "相关性矩阵" },
          { id: "batch-stress", label: "批量压测" },
          { id: "alert-dry-run", label: "告警预览" },
          { id: "data-quality", label: "数据巡检" },
          { id: "jobs-events", label: "任务与事件" },
        ].map((item) => (
          <a
            key={item.id}
            href={`#${item.id}`}
            data-testid={`diagnostics-anchor-${item.id}`}
            onClick={(e) => {
              e.preventDefault();
              document.getElementById(item.id)?.scrollIntoView({ behavior: "smooth", block: "start" });
            }}
            className="shrink-0 rounded-full border border-slate-300 px-3 py-1 text-xs text-slate-600 hover:bg-slate-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500 dark:border-white/10 dark:text-slate-300 dark:hover:bg-white/[0.06]"
          >
            {item.label}
          </a>
        ))}
      </nav>

      {state === "loading" && <LoadingState label="加载诊断信息…" />}
      {state === "error" && <ErrorState message={error ?? "加载失败"} onRetry={() => void load()} />}

      {state === "ok" && data && (
        <>
          {authRequired && <AuthRequiredNotice what="运维诊断与清理" />}

          <div id="runtime-config" className="scroll-mt-28">
            <RuntimeConfigCard />
          </div>

          <div id="overview" className="scroll-mt-28">
            <section className="mb-4 grid grid-cols-2 gap-3 sm:grid-cols-4">
              <Card label="DB 延迟(ms)" value={data.db_latency_ms !== null ? String(data.db_latency_ms) : "—"} />
              <Card label="Alembic 版本" value={data.alembic_revision ?? "—"} />
              <Card label="冷却后端" value={data.cooldown_backend} />
              <Card label="有效冷却键" value={String(data.active_cooldown_keys)} />
            </section>

            <section className="mb-4 rounded-xl border border-slate-200 p-3 dark:border-white/10">
              <h2 className="mb-2 text-sm font-medium">关键表行数</h2>
              <div className="grid grid-cols-2 gap-2 text-xs sm:grid-cols-3">
                {data.table_counts.map((t) => (
                  <div key={t.table} className="rounded border border-slate-200 p-2 dark:border-white/10">
                    <div className="text-slate-500">{t.table}</div>
                    <div className="font-semibold tabular-nums">{t.row_count}</div>
                  </div>
                ))}
              </div>
            </section>

            <section className="mb-4 grid grid-cols-1 gap-3 sm:grid-cols-2">
              <SyncCard title="近 24h 同步任务" health={data.sync_24h} />
              <SyncCard title="近 7d 同步任务" health={data.sync_7d} />
            </section>
          </div>

          <div id="leaderboard" className="scroll-mt-28">
            <AnalyticsLeaderboard />
          </div>

          <div id="signal-matrix" className="scroll-mt-28">
            <SignalMatrixPanel />
          </div>

          <div id="alert-dry-run" className="scroll-mt-28">
            <AlertDryRunPanel />
          </div>

          <div id="correlation" className="scroll-mt-28">
            <CorrelationMatrixPanel />
          </div>

          <div id="batch-stress" className="scroll-mt-28">
            <BatchStressCompare />
          </div>

          <div id="data-quality" className="scroll-mt-28">
            <DataQualityAuditPanel />
          </div>

          <div id="jobs-events" className="scroll-mt-28">
          <section className="mb-4 rounded-xl border border-slate-200 p-3 dark:border-white/10">
            <div className="mb-2 flex flex-wrap items-center gap-2">
              <h2 className="text-sm font-medium">近期异常事件</h2>
              <div className="flex flex-wrap items-center gap-1" data-testid="diagnostics-severity-pills">
                {[
                  { value: "", label: "全部" },
                  { value: "info", label: "info" },
                  { value: "warning", label: "warning" },
                  { value: "critical", label: "critical" },
                ].map((pill) => (
                  <button
                    key={pill.value || "all"}
                    type="button"
                    data-testid={`severity-pill-${pill.value || "all"}`}
                    onClick={() => setSeverity(pill.value)}
                    className={`rounded-full px-2.5 py-0.5 text-xs transition-colors ${
                      severity === pill.value
                        ? "bg-slate-900 text-white dark:bg-slate-100 dark:text-slate-900"
                        : "border border-slate-300 text-slate-600 hover:bg-slate-100 dark:border-white/10 dark:text-slate-300 dark:hover:bg-white/[0.06]"
                    }`}
                  >
                    {pill.label}
                  </button>
                ))}
              </div>
              <input
                data-testid="diagnostics-source"
                value={source}
                onChange={(e) => setSource(e.target.value)}
                placeholder="来源过滤，如 http"
                className="w-40 rounded border border-slate-300 px-2 py-1 text-xs dark:border-white/10 dark:bg-white/[0.04]"
              />
              <button
                type="button"
                data-testid="diagnostics-cleanup-preview"
                onClick={() => void onDryRun()}
                disabled={cleaning}
                className="ml-auto rounded border border-slate-300 px-3 py-1 text-xs hover:bg-slate-100 disabled:opacity-40 dark:border-white/10 dark:hover:bg-white/[0.06]"
              >
                预览待清理行数
              </button>
              <button
                type="button"
                data-testid="diagnostics-cleanup"
                onClick={() => setConfirming(true)}
                disabled={cleaning}
                className="rounded border border-red-400 px-3 py-1 text-xs text-red-700 hover:bg-red-50 disabled:opacity-40 dark:text-red-300"
              >
                一键清理过期记录
              </button>
            </div>

            {confirming && (
              <div
                data-testid="diagnostics-cleanup-confirm"
                className="mb-2 flex flex-wrap items-center gap-2 rounded border border-amber-300 bg-amber-50 p-2 text-xs text-amber-800 dark:border-amber-900 dark:bg-amber-950 dark:text-amber-200"
              >
                <span>
                  {preview
                    ? `预览结果：过期冷却键 ${preview.cooldowns} 条、超 30 天运行事件 ${preview.events} 条。确认清理？`
                    : "确认清理过期 alert_cooldowns 与超过 30 天的运行事件？"}
                </span>
                <button
                  type="button"
                  data-testid="diagnostics-cleanup-confirm-yes"
                  aria-label="确认执行过期记录清理"
                  onClick={() => void onCleanup()}
                  disabled={cleaning}
                  className="rounded bg-slate-900 px-2 py-1 text-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500 disabled:opacity-40 dark:bg-slate-100 dark:text-slate-900"
                >
                  {cleaning ? "清理中…" : "确认清理"}
                </button>
                <button
                  type="button"
                  data-testid="diagnostics-cleanup-confirm-no"
                  onClick={() => {
                    setConfirming(false);
                    setPreview(null);
                  }}
                  className="rounded border border-slate-300 px-2 py-1 dark:border-white/10"
                >
                  取消
                </button>
              </div>
            )}

            {notice && (
              <p data-testid="diagnostics-notice" className="mb-2 text-xs text-emerald-600 dark:text-emerald-400">
                {notice}
              </p>
            )}

            {events.length === 0 ? (
              <p data-testid="diagnostics-events-empty" className="text-xs text-slate-500">
                暂无运行事件。
              </p>
            ) : (
              <div className="overflow-x-auto rounded-lg border border-slate-200 dark:border-white/10">
                <table data-testid="diagnostics-events-table" className="w-full text-xs">
                  <thead className="text-slate-500">
                    <tr>
                      <th className="px-2 py-1 text-left whitespace-nowrap">时间</th>
                      <th className="px-2 py-1 text-left whitespace-nowrap">级别</th>
                      <th className="px-2 py-1 text-left whitespace-nowrap">类型</th>
                      <th className="px-2 py-1 text-left whitespace-nowrap">来源</th>
                      <th className="px-2 py-1 text-left whitespace-nowrap">信息</th>
                    </tr>
                  </thead>
                  <tbody className="tabular-nums">
                    {events.map((e) => (
                      <tr key={e.id} className="border-t border-slate-100 dark:border-white/5">
                        <td className="px-2 py-1 whitespace-nowrap font-mono text-[11px] text-slate-500">
                          {e.created_at ? formatDateTime(e.created_at) : "—"}
                        </td>
                        <td className="px-2 py-1">
                          <SeverityBadge severity={e.severity} />
                        </td>
                        <td className="px-2 py-1">{e.event_type}</td>
                        <td className="px-2 py-1 text-slate-500">{e.source}</td>
                        <td className="px-2 py-1">{e.message}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            <div className="mt-2 flex items-center justify-between text-[11px] text-slate-500">
              <span className="tabular-nums">已显示 {events.length} / {eventTotal} 条</span>
              {nextEventOffset !== null && (
                <button
                  type="button"
                  data-testid="diagnostics-load-more"
                  onClick={() => void loadMoreEvents()}
                  disabled={loadingMore}
                  className="rounded border border-slate-300 px-2 py-1 text-xs hover:bg-slate-100 disabled:opacity-40 dark:border-white/10 dark:hover:bg-white/[0.06]"
                >
                  {loadingMore ? "加载中…" : "加载更多"}
                </button>
              )}
            </div>
          </section>

          <section className="mb-4 rounded-xl border border-slate-200 p-3 dark:border-white/10">
            <h2 className="mb-2 text-sm font-medium">任务运行历史</h2>
            {jobs.length === 0 ? (
              <p data-testid="diagnostics-jobs-empty" className="text-xs text-slate-500">
                暂无任务运行记录。
              </p>
            ) : (
              <div className="overflow-x-auto rounded-lg border border-slate-200 dark:border-white/10">
                <table data-testid="diagnostics-jobs-table" className="w-full text-xs">
                  <thead className="text-slate-500">
                    <tr>
                      <th className="px-2 py-1 text-left whitespace-nowrap">开始时间</th>
                      <th className="px-2 py-1 text-left whitespace-nowrap">任务</th>
                      <th className="px-2 py-1 text-left whitespace-nowrap">状态</th>
                      <th className="px-2 py-1 text-right whitespace-nowrap">耗时(ms)</th>
                      <th className="px-2 py-1 text-left">备注</th>
                    </tr>
                  </thead>
                  <tbody className="tabular-nums">
                    {jobs.map((j) => (
                      <tr key={j.id} className="border-t border-slate-100 dark:border-white/5">
                        <td className="px-2 py-1 whitespace-nowrap font-mono text-[11px] text-slate-500">
                          {j.started_at ? formatDateTime(j.started_at) : "—"}
                        </td>
                        <td className="px-2 py-1 whitespace-nowrap">{j.job_name}</td>
                        <td className="px-2 py-1">
                          <SeverityBadge severity={j.status} />
                        </td>
                        <td className="px-2 py-1 text-right">{j.duration_ms ?? "—"}</td>
                        <td className="px-2 py-1 text-red-600 dark:text-red-400">
                          {j.error_message ?? ""}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
          </div>

          {data.notice && <p className="text-[11px] text-slate-500">{data.notice}</p>}
        </>
      )}
    </div>
  );
}

function Card({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-xl border border-slate-200 p-3 dark:border-white/10">
      <div className="text-xs text-slate-500">{label}</div>
      <div className="mt-0.5 font-semibold tabular-nums">{value}</div>
    </div>
  );
}

function SyncCard({
  title,
  health,
}: {
  title: string;
  health: DiagnosticsSummary["sync_24h"];
}) {
  return (
    <div className="rounded-xl border border-slate-200 p-3 dark:border-white/10">
      <div className="mb-1 text-sm font-medium">{title}</div>
      <div className="grid grid-cols-2 gap-2 text-xs tabular-nums">
        <div>
          <span className="text-slate-500">运行次数：</span>
          {health.total_runs}
        </div>
        <div>
          <span className="text-slate-500">成功率：</span>
          {health.success_rate_pct !== null ? `${health.success_rate_pct}%` : "—"}
        </div>
        <div>
          <span className="text-slate-500">平均耗时：</span>
          {health.avg_duration_ms !== null ? `${health.avg_duration_ms}ms` : "—"}
        </div>
        <div className="col-span-2 text-red-600 dark:text-red-400">
          {health.last_failure_message ? `最近失败：${health.last_failure_message}` : "无失败记录"}
        </div>
      </div>
    </div>
  );
}


const SEVERITY_STYLES: Record<string, string> = {
  critical: "bg-red-100 text-red-700 dark:bg-red-900 dark:text-red-200",
  error: "bg-red-100 text-red-700 dark:bg-red-900 dark:text-red-200",
  warning: "bg-amber-100 text-amber-800 dark:bg-amber-900 dark:text-amber-200",
  info: "bg-slate-100 text-slate-600 dark:bg-white/10 dark:text-slate-300",
};

function SeverityBadge({ severity }: { severity: string }) {
  return (
    <span
      className={`rounded px-1.5 py-0.5 font-mono text-[11px] ${SEVERITY_STYLES[severity] ?? SEVERITY_STYLES.info}`}
    >
      {severity}
    </span>
  );
}

