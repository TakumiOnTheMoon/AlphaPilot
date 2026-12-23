"use client";

import { useCallback, useEffect, useState } from "react";
import { ErrorState, LoadingState } from "@/components/StateViews";
import { ApiError, fetchDataHealth, type DataHealthResponse } from "@/lib/api";
import { formatDateTime } from "@/lib/format";

type LoadState = "loading" | "ok" | "error";

export default function SystemHealthPage() {
  const [state, setState] = useState<LoadState>("loading");
  const [data, setData] = useState<DataHealthResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setState("loading");
    setError(null);
    try {
      setData(await fetchDataHealth());
      setState("ok");
    } catch (err) {
      setError(err instanceof ApiError ? `${err.code}: ${err.message}` : "unknown error");
      setState("error");
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  return (
    <main className="mx-auto max-w-6xl p-4 sm:p-6">
      <h1 className="mb-4 text-xl font-semibold">数据健康</h1>

      {state === "loading" && <LoadingState />}
      {state === "error" && <ErrorState message={error ?? "unknown"} onRetry={() => void load()} />}

      {state === "ok" && data && (
        <>
          <section className="mb-6 grid grid-cols-2 gap-3 sm:grid-cols-4">
            <div className="rounded-lg border border-slate-200 p-3 dark:border-slate-700">
              <div className="text-xs text-slate-500">Provider</div>
              <div className="mt-1 font-semibold">
                {data.provider.name}{" "}
                <span
                  className={`ml-1 rounded px-1.5 py-0.5 text-xs ${
                    data.provider.healthy
                      ? "bg-green-100 text-green-800 dark:bg-green-900 dark:text-green-200"
                      : "bg-red-100 text-red-800 dark:bg-red-900 dark:text-red-200"
                  }`}
                >
                  {data.provider.healthy ? "healthy" : "unhealthy"}
                </span>
              </div>
              {data.provider.is_mock && (
                <div className="mt-1 text-xs text-amber-600 dark:text-amber-400">Mock Provider</div>
              )}
            </div>
            <Card label="质量告警条数" value={String(data.quality_alert_count)} />
            <Card label="冲突条数" value={String(data.conflict_count)} />
            <Card label="最新披露时间" value={formatDateTime(data.latest_disclosed_at)} small />
          </section>

          <h2 className="mb-2 text-lg font-medium">最近调度任务（job_runs）</h2>
          {data.job_runs.length === 0 ? (
            <p className="text-sm text-slate-500">暂无任务记录</p>
          ) : (
            <div className="overflow-x-auto rounded-lg border border-slate-200 dark:border-slate-700">
              <table className="w-full text-sm tabular-nums">
                <thead className="bg-slate-50 text-left text-slate-500 dark:bg-slate-800">
                  <tr>
                    <th className="px-3 py-2">ID</th>
                    <th className="px-3 py-2">任务</th>
                    <th className="px-3 py-2">状态</th>
                    <th className="px-3 py-2 text-right">尝试</th>
                    <th className="px-3 py-2 text-right">行数</th>
                    <th className="px-3 py-2">开始时间</th>
                  </tr>
                </thead>
                <tbody>
                  {data.job_runs.map((r) => (
                    <tr key={r.id} className="border-t border-slate-100 dark:border-slate-800">
                      <td className="px-3 py-2">{r.id}</td>
                      <td className="px-3 py-2">{r.job_name}</td>
                      <td className="px-3 py-2">{r.status}</td>
                      <td className="px-3 py-2 text-right">{r.attempt}</td>
                      <td className="px-3 py-2 text-right">{r.rows_processed}</td>
                      <td className="px-3 py-2">{formatDateTime(r.started_at)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </>
      )}
    </main>
  );
}

function Card({ label, value, small }: { label: string; value: string; small?: boolean }) {
  return (
    <div className="rounded-lg border border-slate-200 p-3 dark:border-slate-700">
      <div className="text-xs text-slate-500">{label}</div>
      <div className={`mt-1 font-semibold tabular-nums ${small ? "text-sm" : "text-lg"}`}>
        {value}
      </div>
    </div>
  );
}
