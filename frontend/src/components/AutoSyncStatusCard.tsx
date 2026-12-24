"use client";

import { useCallback, useEffect, useState } from "react";
import { Badge, SectionCard, primaryButtonClass } from "@/components/Ui";
import {
  ApiError,
  fetchAutoSyncStatus,
  triggerAutoSyncRun,
  type AutoSyncStatusResponse,
} from "@/lib/api";
import { formatDateTime } from "@/lib/format";

const MODE_LABELS: Record<string, string> = {
  direct: "直连（Direct）",
  ingest: "推送（Ingest）",
  disabled: "关闭",
};

function errText(err: unknown): string {
  return err instanceof ApiError ? `${err.code}: ${err.message}` : "unknown error";
}

function isStatusResponse(value: unknown): value is AutoSyncStatusResponse {
  return Boolean(value && typeof value === "object" && "enabled" in value && "cron" in value);
}

function StatusBadge({ status }: { status: string }) {
  const tone =
    status === "success"
      ? "down"
      : status === "failed"
        ? "up"
        : status === "skipped"
          ? "warn"
          : "neutral";
  return <Badge tone={tone}>{status}</Badge>;
}

/** Phase T: auto sync pipeline + realtime quote mode status card on /system. */
export default function AutoSyncStatusCard() {
  const [status, setStatus] = useState<AutoSyncStatusResponse | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const res = await fetchAutoSyncStatus();
      if (isStatusResponse(res)) {
        setStatus(res);
        setLoadError(null);
      } else {
        setStatus(null);
        setLoadError("自动同步状态不可用");
      }
    } catch (err) {
      setLoadError(errText(err));
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  async function onRunNow() {
    setBusy(true);
    setNotice(null);
    try {
      const res = await triggerAutoSyncRun();
      setNotice(res.message || `执行完成（${res.status}）`);
      await load();
    } catch (err) {
      setNotice(errText(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <SectionCard
      data-testid="auto-sync-card"
      title="自动同步与实时报价"
      subtitle="盘后自动同步流水线（增量日线 → 告警评估 → 每日简报）与双模式实时报价配置。"
      actions={
        <button
          type="button"
          data-testid="auto-sync-run-button"
          onClick={() => void onRunNow()}
          disabled={busy}
          className={primaryButtonClass}
        >
          {busy ? "同步中…" : "立即同步"}
        </button>
      }
    >
      {loadError && (
        <p data-testid="auto-sync-error" className="mb-2 text-xs text-amber-600 dark:text-amber-400">
          {loadError}
        </p>
      )}
      {notice && (
        <p data-testid="auto-sync-notice" className="mb-2 text-xs text-blue-600 dark:text-blue-400">
          {notice}
        </p>
      )}
      {status ? (
        <>
          <div className="mb-3 grid grid-cols-2 gap-2 sm:grid-cols-4">
            <div className="rounded-lg border border-slate-200 p-2 text-xs dark:border-white/10">
              <div className="text-slate-500">自动同步</div>
              <div data-testid="auto-sync-enabled-badge" className="mt-1 font-semibold">
                <Badge tone={status.enabled ? "down" : "muted"}>
                  {status.enabled ? "已启用" : "未启用"}
                </Badge>
              </div>
            </div>
            <div className="rounded-lg border border-slate-200 p-2 text-xs dark:border-white/10">
              <div className="text-slate-500">Cron 计划（{status.timezone}）</div>
              <div data-testid="auto-sync-cron" className="mt-1 font-mono font-semibold">
                {status.cron}
              </div>
            </div>
            <div className="rounded-lg border border-slate-200 p-2 text-xs dark:border-white/10">
              <div className="text-slate-500">下次运行</div>
              <div data-testid="auto-sync-next-run" className="mt-1 font-semibold tabular-nums">
                {status.next_run_at ? formatDateTime(status.next_run_at) : "未启用 / --"}
              </div>
            </div>
            <div className="rounded-lg border border-slate-200 p-2 text-xs dark:border-white/10">
              <div className="text-slate-500">实时报价模式</div>
              <div data-testid="realtime-mode-badge" className="mt-1 font-semibold">
                <Badge tone={status.realtime_quotes_mode === "disabled" ? "muted" : "info"}>
                  {MODE_LABELS[status.realtime_quotes_mode ?? "disabled"] ??
                    status.realtime_quotes_mode}
                </Badge>
              </div>
            </div>
          </div>
          <div
            data-testid="auto-sync-history"
            className="overflow-x-auto rounded-xl border border-slate-200 dark:border-white/10"
          >
            {status.history.length === 0 ? (
              <p className="px-3 py-4 text-xs text-slate-500">暂无自动同步历史</p>
            ) : (
              <table className="w-full text-sm tabular-nums">
                <thead className="bg-slate-50 text-left text-[11px] text-slate-500 dark:bg-white/[0.04] dark:text-slate-400">
                  <tr>
                    <th className="px-3 py-2">ID</th>
                    <th className="px-3 py-2">触发</th>
                    <th className="px-3 py-2">状态</th>
                    <th className="px-3 py-2">开始时间</th>
                    <th className="px-3 py-2 text-right">耗时(ms)</th>
                    <th className="px-3 py-2 text-right">新增</th>
                    <th className="px-3 py-2 text-right">更新</th>
                    <th className="px-3 py-2">错误</th>
                  </tr>
                </thead>
                <tbody>
                  {status.history.slice(0, 20).map((run) => (
                    <tr
                      key={run.id}
                      data-testid={`auto-sync-row-${run.id}`}
                      className="border-t border-slate-100 dark:border-white/[0.06]"
                    >
                      <td className="px-3 py-2">#{run.id}</td>
                      <td className="px-3 py-2">{run.trigger_type}</td>
                      <td className="px-3 py-2">
                        <StatusBadge status={run.status} />
                      </td>
                      <td className="px-3 py-2">{formatDateTime(run.started_at)}</td>
                      <td className="px-3 py-2 text-right">{run.duration_ms ?? "--"}</td>
                      <td className="px-3 py-2 text-right">{run.records_added}</td>
                      <td className="px-3 py-2 text-right">{run.records_updated}</td>
                      <td className="max-w-[240px] truncate px-3 py-2 text-xs text-slate-500">
                        {run.error_message ?? "--"}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
        </>
      ) : (
        !loadError && <p className="text-xs text-slate-500">自动同步状态加载中…</p>
      )}
    </SectionCard>
  );
}
