"use client";

import { useCallback, useEffect, useState } from "react";
import AuthRequiredNotice from "@/components/AuthRequiredNotice";
import AutoSyncStatusCard from "@/components/AutoSyncStatusCard";
import DataHealthCheckCard from "@/components/DataHealthCheckCard";
import NotificationStatusCard from "@/components/NotificationStatusCard";
import { DataSourceBanner } from "@/components/DataSourceBanner";
import { SystemSyncPanel } from "@/components/SystemSyncPanel";
import { ErrorState, LoadingState } from "@/components/StateViews";
import {
  ApiError,
  fetchAuthMe,
  fetchDataHealth,
  fetchMcpTools,
  type AuthMe,
  type DataHealthResponse,
  type MCPToolsResponse,
} from "@/lib/api";
import { formatDateTime } from "@/lib/format";

type LoadState = "loading" | "ok" | "error";

export default function SystemHealthPage() {
  const [state, setState] = useState<LoadState>("loading");
  const [data, setData] = useState<DataHealthResponse | null>(null);
  const [mcp, setMcp] = useState<MCPToolsResponse | null>(null);
  const [auth, setAuth] = useState<AuthMe | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [bannerRefresh, setBannerRefresh] = useState(0);

  const load = useCallback(async (showLoading = true) => {
    if (showLoading) setState("loading");
    setError(null);
    try {
      const [health, tools, me] = await Promise.all([
        fetchDataHealth(),
        fetchMcpTools(),
        fetchAuthMe().catch(() => null),
      ]);
      setData(health);
      setMcp(tools);
      setAuth(me);
      setState("ok");
    } catch (err) {
      setError(err instanceof ApiError ? `${err.code}: ${err.message}` : "unknown error");
      setState("error");
    }
  }, []);

  useEffect(() => {
    void load(true);
  }, [load]);

  const locked = Boolean(auth?.auth_required && !auth.authenticated);

  return (
    <main className="mx-auto max-w-[1400px] p-4 sm:p-6 lg:p-7">
      <h1 className="mb-4 text-xl font-semibold">数据健康</h1>
      <DataSourceBanner refreshKey={bannerRefresh} onSynced={() => void load(false)} />
      {locked ? (
        <AuthRequiredNotice what="系统同步、回填与同步审计" />
      ) : (
        <>
          <AutoSyncStatusCard />
          <div className="mt-3">
            <NotificationStatusCard />
          </div>
          <div className="mt-3">
            <DataHealthCheckCard />
          </div>
          <SystemSyncPanel
            onChanged={() => {
              setBannerRefresh((n) => n + 1);
              void load(false);
            }}
          />
        </>
      )}

      {state === "loading" && <LoadingState />}
      {state === "error" && <ErrorState message={error ?? "unknown"} onRetry={() => void load(true)} />}

      {state === "ok" && data && (
        <>
          <section className="mb-6 grid grid-cols-2 gap-3 sm:grid-cols-4">
            <div className="rounded-xl border border-slate-200 p-3 dark:border-white/10">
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
              {!data.provider.is_mock && (
                <div className="mt-1 text-xs text-amber-600 dark:text-amber-400">
                  {data.active_provider_mode ?? data.provider.name} · 个人研究/非商用
                </div>
              )}
            </div>
            <Card label="质量告警条数" value={String(data.quality_alert_count)} />
            <Card label="冲突条数" value={String(data.conflict_count)} />
            <Card label="最新披露时间" value={formatDateTime(data.latest_disclosed_at)} small />
          </section>

          <section
            data-testid="analysis-readiness"
            className="mb-6 grid grid-cols-2 gap-3 sm:grid-cols-5"
          >
            <Card label="股票数量" value={String(data.stock_count ?? 0)} />
            <Card label="可信行情条数" value={String(data.trusted_bar_count ?? 0)} />
            <Card
              label="数据质量通过率"
              value={
                data.quality_ok_pct === null || data.quality_ok_pct === undefined
                  ? "--"
                  : `${data.quality_ok_pct.toFixed(2)}%`
              }
            />
            <Card
              label="可分析标的 (≥61 日)"
              value={String(data.analysis_ready_symbols ?? 0)}
              small
            />
            <Card
              label="最新交易日"
              value={data.latest_trade_date ?? "--"}
              small
            />
          </section>

          <section data-testid="provider-capabilities" className="mb-6 rounded-xl border border-slate-200 p-4 dark:border-white/10">
            <h2 className="mb-2 text-base font-medium">当前数据源能力与风险提示</h2>
            <p className="text-xs text-slate-500">{data.provider.message}</p>
            {data.provider.usage_boundary && (
              <p className="mt-1 text-xs text-amber-700 dark:text-amber-400">
                使用边界：{data.provider.usage_boundary}
              </p>
            )}
            <p className="mt-1 text-xs text-slate-500">
              风险提示：数据源故障或限流时返回结构化错误并降级到 Mock 基线，不覆盖已有记录、不伪造数据；外部站点条款与可用性不受本系统保证。
            </p>
            {data.provider.capabilities && (
              <div className="mt-2 flex flex-wrap gap-1.5 font-mono text-[11px]">
                {Object.entries(data.provider.capabilities).map(([key, value]) => (
                  <span
                    key={key}
                    className="rounded bg-slate-100 px-1.5 py-0.5 text-slate-600 dark:bg-white/[0.04] dark:text-slate-300"
                  >
                    {key}={String(value)}
                  </span>
                ))}
              </div>
            )}
            {data.provider.diagnostics && (
              <p className="mt-2 font-mono text-[11px] text-slate-500">
                diagnostics: calls={String(data.provider.diagnostics.calls ?? 0)} ·
                failures={String(data.provider.diagnostics.failures ?? 0)} ·
                last_error={String(data.provider.diagnostics.last_error ?? "none")}
              </p>
            )}
          </section>

          <h2 className="mb-2 mt-6 text-lg font-medium">MCP 工具白名单（只读）</h2>
          {mcp && (
            <div data-testid="mcp-whitelist" className="mb-6">
              <div className="mb-2 flex flex-wrap gap-2">
                <span className="rounded bg-green-100 px-2 py-0.5 text-xs font-medium text-green-800 dark:bg-green-900 dark:text-green-200">
                  只读
                </span>
                <span className="rounded bg-green-100 px-2 py-0.5 text-xs font-medium text-green-800 dark:bg-green-900 dark:text-green-200">
                  无交易
                </span>
                <span className="rounded bg-green-100 px-2 py-0.5 text-xs font-medium text-green-800 dark:bg-green-900 dark:text-green-200">
                  无 Shell
                </span>
                <span className="text-xs text-slate-500">{mcp.safety_boundary}</span>
              </div>
              <div className="overflow-x-auto rounded-xl border border-slate-200 dark:border-white/10">
                <table className="w-full text-sm">
                  <thead className="bg-slate-50 text-left text-slate-500 dark:bg-white/[0.04]">
                    <tr>
                      <th className="px-3 py-2">工具名</th>
                      <th className="px-3 py-2">说明</th>
                      <th className="px-3 py-2">边界</th>
                    </tr>
                  </thead>
                  <tbody>
                    {mcp.tools.map((t) => (
                      <tr key={t.name} className="border-t border-slate-100 dark:border-white/[0.06]">
                        <td className="px-3 py-2 font-mono text-xs">{t.name}</td>
                        <td className="px-3 py-2">{t.description}</td>
                        <td className="px-3 py-2 text-xs text-green-700 dark:text-green-400">
                          read_only / {t.side_effects}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          <h2 className="mb-2 text-lg font-medium">最近调度任务（job_runs）</h2>
          {data.job_runs.length === 0 ? (
            <p className="text-sm text-slate-500">暂无任务记录</p>
          ) : (
            <div className="overflow-x-auto rounded-xl border border-slate-200 dark:border-white/10">
              <table className="w-full text-sm tabular-nums">
                <thead className="bg-slate-50 text-left text-slate-500 dark:bg-white/[0.04]">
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
                    <tr key={r.id} className="border-t border-slate-100 dark:border-white/[0.06]">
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
    <div className="rounded-xl border border-slate-200 p-3 dark:border-white/10">
      <div className="text-xs text-slate-500">{label}</div>
      <div className={`mt-1 font-semibold tabular-nums ${small ? "text-sm" : "text-lg"}`}>
        {value}
      </div>
    </div>
  );
}
