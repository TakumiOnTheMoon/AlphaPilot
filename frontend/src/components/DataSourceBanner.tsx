"use client";

import { useCallback, useEffect, useState } from "react";
import {
  ApiError,
  fetchDataSource,
  triggerSyncNow,
  type DataSourceResponse,
} from "@/lib/api";
import { dataSourceBadgeMeta, syncRemainingSeconds, syncStatusLabel } from "@/lib/data-source";
import { formatDateTime } from "@/lib/format";

interface Props {
  compact?: boolean;
  onSynced?: () => void;
  refreshKey?: number;
}

export function DataSourceBanner({ compact = false, onSynced, refreshKey = 0 }: Props) {
  const [data, setData] = useState<DataSourceResponse | null>(null);
  const [syncing, setSyncing] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [now, setNow] = useState(() => Date.now());

  const load = useCallback(async () => {
    try {
      const res = await fetchDataSource();
      setData(res);
    } catch {
      // Graceful fallback: keep the safe Mock badge.
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load, refreshKey]);

  const remaining = syncRemainingSeconds(
    data?.last_sync?.started_at,
    data?.cooldown_sec ?? 0,
    now,
  );
  useEffect(() => {
    if (remaining <= 0) return;
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, [remaining]);

  const meta = dataSourceBadgeMeta(data);
  const isMock = !data || data.is_mock !== false;
  const last = data?.last_sync ?? null;
  const lastSyncBad = last !== null && (last.status === "partial" || last.status === "failed");

  async function onSync() {
    setSyncing(true);
    setNotice(null);
    setError(null);
    try {
      const res = await triggerSyncNow();
      setNotice(res.message);
      await load();
      onSynced?.();
    } catch (err) {
      setError(err instanceof ApiError ? `${err.code}: ${err.message}` : "同步失败");
    } finally {
      setNow(Date.now());
      setSyncing(false);
    }
  }

  return (
    <div
      data-testid="data-source-banner"
      className={`rounded-xl border border-slate-200 dark:border-white/10 ${
        compact ? "mb-4 px-3 py-2" : "mb-6 p-4"
      }`}
    >
      <div className="flex flex-wrap items-center gap-2">
        <span
          data-testid="data-source-badge"
          title={meta.title}
          className={`rounded px-2 py-0.5 text-xs font-medium ${meta.className}`}
        >
          {meta.label}
        </span>
        {isMock ? (
          <span className="text-xs text-slate-500">
            演示数据，非真实行情；{" "}
            {compact ? "" : "外部数据源需显式启用（仅限个人研究/非商用）。"}
          </span>
        ) : (
          <span className="text-xs text-slate-500">
            {data?.provider_healthy ? "数据源可用" : `数据源不可用：${data?.provider_message ?? "--"}`}
            {compact ? "" : ` · 调度: ${data?.sync_enabled ? data?.sync_cron : "未启用"}`}
            {` · 最近同步: ${
              last
                ? `${formatDateTime(last.started_at)}（${syncStatusLabel(last.status)}，写入 ${last.bars_written} 条）`
                : "暂无"
            }`}
          </span>
        )}
        {!isMock && (
          <button
            type="button"
            data-testid="sync-now-button"
            onClick={() => void onSync()}
            disabled={syncing || remaining > 0}
            className="ml-auto rounded border border-slate-300 px-2 py-1 text-xs hover:bg-slate-100 disabled:cursor-not-allowed disabled:opacity-50 dark:border-white/10 dark:hover:bg-white/[0.06]"
          >
            {syncing ? "同步中…" : remaining > 0 ? `冷却中 (${remaining}s)` : "立即同步"}
          </button>
        )}
      </div>
      {lastSyncBad && last && (
        <div data-testid="sync-warning" className="mt-2 text-xs text-amber-700 dark:text-amber-300">
          最近一次同步{syncStatusLabel(last.status)}：{last.errors.length} 个标的失败
          {last.errors[0] ? `（${last.errors[0].target}: ${last.errors[0].error}）` : ""}
        </div>
      )}
      {notice && (
        <div data-testid="sync-message" className="mt-2 text-xs text-green-700 dark:text-green-400">
          {notice}
        </div>
      )}
      {error && (
        <div data-testid="sync-message" className="mt-2 text-xs text-red-700 dark:text-red-400">
          {error}
        </div>
      )}
    </div>
  );
}
