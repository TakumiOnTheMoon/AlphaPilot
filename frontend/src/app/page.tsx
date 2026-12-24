"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { DataSourceBanner } from "@/components/DataSourceBanner";
import { ErrorState, LoadingState } from "@/components/StateViews";
import {
  ApiError,
  fetchHealth,
  fetchMarketOverview,
  type HealthResponse,
  type MarketOverview,
} from "@/lib/api";
import { changeColorClass, formatDateTime, formatPercent, formatPrice } from "@/lib/format";

type LoadState = "loading" | "ok" | "error";

export default function MarketOverviewPage() {
  const [state, setState] = useState<LoadState>("loading");
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [overview, setOverview] = useState<MarketOverview | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setState("loading");
    setError(null);
    try {
      const [h, o] = await Promise.all([fetchHealth(), fetchMarketOverview()]);
      setHealth(h);
      setOverview(o);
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
    <main className="mx-auto max-w-[1400px] p-4 sm:p-6 lg:p-7">
      <div className="mb-4 flex items-center justify-between">
        <h1 className="text-xl font-semibold">市场总览</h1>
        <span
          data-testid="health-indicator"
          className={`rounded px-2 py-1 text-xs ${
            health?.status === "ok"
              ? "bg-green-100 text-green-800 dark:bg-green-900 dark:text-green-200"
              : "bg-slate-200 text-slate-700 dark:bg-white/[0.08] dark:text-slate-200"
          }`}
        >
          后端: {health?.status ?? "…"}
        </span>
      </div>

      <DataSourceBanner onSynced={() => void load()} />

      {state === "loading" && <LoadingState />}
      {state === "error" && <ErrorState message={error ?? "unknown"} onRetry={() => void load()} />}

      {state === "ok" && overview && (
        <>
          <section className="mb-6 grid grid-cols-2 gap-3 sm:grid-cols-4">
            <Card label="标的数" value={String(overview.universe_size)} />
            <Card label="指数数" value={String(overview.index_count)} />
            <Card label="最新披露时间" value={formatDateTime(overview.latest_disclosed_at)} small />
            <Card
              label="质量告警 / 冲突"
              value={`${overview.quality_alert_count} / ${overview.conflict_count}`}
            />
          </section>
          <div className="mb-4 text-xs text-slate-500">
            最近任务: {overview.last_job_status ?? "--"} · 行情数据来源以上方徽章为准（Mock 为演示数据，
            非真实行情）。
          </div>



          <h2 className="mb-2 text-lg font-medium">主要指数</h2>
          <div className="mb-6 overflow-x-auto rounded-xl border border-slate-200 dark:border-white/10">
            <table className="w-full text-sm tabular-nums">
              <thead className="bg-slate-50 text-left text-slate-500 dark:bg-white/[0.04]">
                <tr>
                  <th className="px-3 py-2">名称</th>
                  <th className="px-3 py-2 text-right">最新价</th>
                  <th className="px-3 py-2 text-right">涨跌幅</th>
                </tr>
              </thead>
              <tbody>
                {overview.indices.map((s) => (
                  <tr key={s.security_id} className="border-t border-slate-100 dark:border-white/[0.06]">
                    <td className="px-3 py-2">
                      <Link href={`/securities/${s.security_id}`} className="hover:underline">
                        {s.name}
                      </Link>
                    </td>
                    <td className="px-3 py-2 text-right">{formatPrice(s.latest_close)}</td>
                    <td className={`px-3 py-2 text-right ${changeColorClass(s.change_pct)}`}>
                      {formatPercent(s.change_pct)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <h2 className="mb-2 text-lg font-medium">涨跌异动（核心标的）</h2>
          <div className="overflow-x-auto rounded-xl border border-slate-200 dark:border-white/10">
            <table className="w-full text-sm tabular-nums">
              <thead className="bg-slate-50 text-left text-slate-500 dark:bg-white/[0.04]">
                <tr>
                  <th className="px-3 py-2">代码</th>
                  <th className="px-3 py-2">名称</th>
                  <th className="px-3 py-2">行业</th>
                  <th className="px-3 py-2 text-right">最新价</th>
                  <th className="px-3 py-2 text-right">涨跌幅</th>
                </tr>
              </thead>
              <tbody>
                {overview.top_movers.map((s) => (
                  <tr key={s.security_id} className="border-t border-slate-100 dark:border-white/[0.06]">
                    <td className="px-3 py-2">{s.code}</td>
                    <td className="px-3 py-2">
                      <Link href={`/securities/${s.security_id}`} className="hover:underline">
                        {s.name}
                      </Link>
                    </td>
                    <td className="px-3 py-2 text-slate-500">{s.industry ?? "--"}</td>
                    <td className="px-3 py-2 text-right">{formatPrice(s.latest_close)}</td>
                    <td className={`px-3 py-2 text-right ${changeColorClass(s.change_pct)}`}>
                      {formatPercent(s.change_pct)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </main>
  );
}

function Card({ label, value, small }: { label: string; value: string; small?: boolean }) {
  return (
    <div className="rounded-xl border border-slate-200 p-3 dark:border-white/10">
      <div className="text-xs text-slate-500">{label}</div>
      <div className={`mt-1 font-semibold tabular-nums ${small ? "text-sm" : "text-lg"}`}>
        {value}
      </div>
    </div>
  );
}
