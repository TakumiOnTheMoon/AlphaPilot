"use client";

import { useCallback, useEffect, useState } from "react";
import { Badge, SectionCard, secondaryButtonClass } from "@/components/Ui";
import {
  ApiError,
  fetchSystemDataHealth,
  type SystemDataHealthResponse,
} from "@/lib/api";
import { formatDateTime } from "@/lib/format";

function errText(err: unknown): string {
  return err instanceof ApiError ? `${err.code}: ${err.message}` : "unknown error";
}

/** Phase V Stage 3: local DB coverage, missing trading days and 7d sync/alert health. */
export default function DataHealthCheckCard() {
  const [data, setData] = useState<SystemDataHealthResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [nonce, setNonce] = useState(0);

  const load = useCallback(async () => {
    setBusy(true);
    setError(null);
    try {
      setData(await fetchSystemDataHealth());
    } catch (err) {
      setError(errText(err));
    } finally {
      setBusy(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load, nonce]);

  const healthy = data?.status === "healthy";
  return (
    <SectionCard
      data-testid="data-health-check-card"
      title="数据健康体检"
      subtitle="本地库规模、日期覆盖、近期缺失交易日与近 7 天同步/告警可观测性（只读）。"
      actions={
        <button
          type="button"
          data-testid="data-health-refresh"
          onClick={() => setNonce((n) => n + 1)}
          disabled={busy}
          className={secondaryButtonClass}
        >
          {busy ? "检查中…" : "一键刷新"}
        </button>
      }
    >
      {error && (
        <p data-testid="data-health-error" className="mb-2 text-xs text-amber-600 dark:text-amber-400">
          {error}
        </p>
      )}
      {!data && !error && <p className="text-xs text-slate-500">正在体检本地数据…</p>}
      {data && (
        <>
          <div className="mb-3 flex flex-wrap items-center gap-2">
            <span data-testid="data-health-status">
              <Badge tone={healthy ? "down" : "warn"}>
                {healthy ? "健康" : "待关注"}
              </Badge>
            </span>
            <span className="text-xs text-slate-500">
              检查时间 {formatDateTime(data.as_of)}
            </span>
          </div>
          <div className="mb-3 grid grid-cols-2 gap-2 text-xs sm:grid-cols-5">
            <Metric label="股票总数" value={String(data.stock_count ?? 0)} testId="data-health-stocks" />
            <Metric label="日 K 总条数" value={String(data.bar_count ?? 0)} testId="data-health-bars" />
            <Metric
              label="近 7 天同步成功率"
              value={
                data.sync_success_rate_7d === null || data.sync_success_rate_7d === undefined
                  ? "--"
                  : `${data.sync_success_rate_7d.toFixed(1)}%`
              }
              testId="data-health-sync-rate"
            />
            <Metric label="近 7 天告警命中" value={String(data.alert_hits_7d ?? 0)} testId="data-health-alert-hits" />
            <Metric
              label={`近期缺失交易日 (${data.recent_window_days ?? 10})`}
              value={String(data.missing_trading_days ?? 0)}
              testId="data-health-missing"
            />
          </div>
          <div data-testid="data-health-coverage" className="rounded border border-slate-200 p-2 text-xs tabular-nums dark:border-white/10">
            日期覆盖：{data.earliest_trade_date ?? "--"} ~ {data.latest_trade_date ?? "--"}
            <span className="ml-3 text-slate-500">
              同步成功 {data.sync_success_count_7d} / 失败 {data.sync_failed_count_7d} / 锁跳过{" "}
              {data.sync_skipped_count_7d}
            </span>
          </div>
          {data.missing_dates?.length > 0 && (
            <p data-testid="data-health-missing-dates" className="mt-2 text-xs text-amber-700 dark:text-amber-400">
              缺失日期：{data.missing_dates.join(", ")}
            </p>
          )}
          {data.reasons?.length > 0 && (
            <ul data-testid="data-health-reasons" className="mt-2 list-disc pl-5 text-xs text-amber-700 dark:text-amber-400">
              {data.reasons.map((reason) => (
                <li key={reason}>{reason}</li>
              ))}
            </ul>
          )}
          <p className="mt-2 text-[11px] text-slate-500">{data.note}</p>
        </>
      )}
    </SectionCard>
  );
}

function Metric({ label, value, testId }: { label: string; value: string; testId: string }) {
  return (
    <div className="rounded-lg border border-slate-200 p-2 dark:border-white/10">
      <div className="text-[11px] text-slate-500">{label}</div>
      <div data-testid={testId} className="mt-0.5 font-semibold tabular-nums">
        {value}
      </div>
    </div>
  );
}
