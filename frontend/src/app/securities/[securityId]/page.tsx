"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { EvidenceBriefCard } from "@/components/EvidenceBriefCard";
import { KlineChart } from "@/components/KlineChart";
import LatestSignalsStrip from "@/components/LatestSignalsStrip";
import ResearchNotesPanel from "@/components/ResearchNotesPanel";
import RiskStressPanel from "@/components/RiskStressPanel";
import SymbolAnalyticsCard from "@/components/SymbolAnalyticsCard";
import { ErrorState, LoadingState, QualityBadge } from "@/components/StateViews";
import { quoteKey, useRealtimeQuotes } from "@/hooks/useRealtimeQuotes";
import {
  ApiError,
  addWatchlistItem,
  fetchChartData,
  fetchSecurity,
  fetchWatchlists,
  removeWatchlistItem,
  type ChartDataResponse,
  type ChartRange,
  type SecurityDetail,
} from "@/lib/api";
import { changeColorClass, formatDateTime, formatPercent, formatPrice } from "@/lib/format";

type LoadState = "loading" | "ok" | "error";

export default function SecurityDetailPage({ params }: { params: { securityId: string } }) {
  const sid = Number(params.securityId);

  const [state, setState] = useState<LoadState>("loading");
  const [detail, setDetail] = useState<SecurityDetail | null>(null);
  const [chart, setChart] = useState<ChartDataResponse | null>(null);
  const [chartRange, setChartRange] = useState<ChartRange>("6m");
  const [error, setError] = useState<string | null>(null);
  const [inWatchlist, setInWatchlist] = useState(false);
  const [itemId, setItemId] = useState<number | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    setState("loading");
    setError(null);
    try {
      const [d, c, wls] = await Promise.all([
        fetchSecurity(sid),
        fetchChartData(sid, { range: chartRange }),
        fetchWatchlists(),
      ]);
      setDetail(d);
      setChart(c);
      setChartRange(c.range);
      const found = wls.flatMap((w) => w.items).find((i) => i.security_id === sid);
      setInWatchlist(!!found);
      setItemId(found ? found.id : null);
      setState("ok");
    } catch (err) {
      setError(err instanceof ApiError ? `${err.code}: ${err.message}` : "unknown error");
      setState("error");
    }
  }, [sid, chartRange]);

  useEffect(() => {
    void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [sid]);

  async function onChartRangeChange(next: ChartRange) {
    setChartRange(next);
    try {
      const res = await fetchChartData(sid, { range: next });
      setChart(res);
    } catch (err) {
      setError(err instanceof ApiError ? `${err.code}: ${err.message}` : "unknown error");
    }
  }

  async function toggleWatchlist() {
    setBusy(true);
    try {
      if (inWatchlist && itemId !== null) {
        await removeWatchlistItem(itemId);
      } else {
        await addWatchlistItem(sid);
      }
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? `${err.code}: ${err.message}` : "unknown error");
    } finally {
      setBusy(false);
    }
  }

  const detailKey = detail ? quoteKey(detail.code, detail.exchange) : "";
  const { quotes: realtimeQuotes, flashes: quoteFlashes } = useRealtimeQuotes({
    symbols: detailKey ? [detailKey] : [],
  });
  const liveQuote = detailKey ? realtimeQuotes[detailKey] : undefined;
  const quoteFlash = detailKey ? quoteFlashes[detailKey] : undefined;
  const flashClass =
    quoteFlash === "up" ? "quote-flash-up" : quoteFlash === "down" ? "quote-flash-down" : "";

  let changePct: number | null = null;
  const chartBars = chart?.bars ?? [];
  if (chartBars.length >= 2) {
    const prev = chartBars[chartBars.length - 2].close;
    const last = chartBars[chartBars.length - 1].close;
    if (prev > 0) changePct = ((last - prev) / prev) * 100;
  }

  return (
    <main className="mx-auto max-w-[1400px] p-4 sm:p-6 lg:p-7">
      <div className="mb-4">
        <Link href="/securities" className="text-sm text-slate-500 hover:underline">
          ← 返回搜索
        </Link>
      </div>

      {state === "loading" && <LoadingState />}
      {state === "error" && <ErrorState message={error ?? "unknown"} onRetry={() => void load()} />}

      {state === "ok" && detail && (
        <>
          <div className="mb-4 flex flex-wrap items-center gap-3">
            <h1 className="text-xl font-semibold">
              {detail.name}{" "}
              <span className="text-base font-normal text-slate-500">
                {detail.code}.{detail.exchange}
              </span>
            </h1>
            <QualityBadge status={detail.quality_status} />
            <button
              type="button"
              onClick={() => void toggleWatchlist()}
              disabled={busy}
              className={`ml-auto rounded px-3 py-1.5 text-sm ${
                inWatchlist
                  ? "border border-slate-300 dark:border-white/10"
                  : "bg-slate-900 text-white dark:bg-slate-100 dark:text-slate-900"
              }`}
            >
              {inWatchlist ? "移除自选" : "加入自选"}
            </button>
          </div>

          <section className="mb-6 grid grid-cols-2 gap-3 sm:grid-cols-4">
            <Stat
              label="最新价"
              value={formatPrice(liveQuote?.price ?? detail.latest?.close)}
              className={flashClass}
              data-testid="realtime-detail-price"
            />
            <Stat
              label="涨跌幅"
              value={formatPercent(liveQuote?.change_pct ?? changePct)}
              className={`${changeColorClass(liveQuote?.change_pct ?? changePct)} ${flashClass}`}
              data-testid="realtime-detail-change"
            />
            <Stat label="行业" value={detail.industry ?? "--"} />
            <Stat label="类型 / 状态" value={`${detail.security_type} / ${detail.listing_status}`} />
          </section>

          <LatestSignalsStrip securityId={sid} />

          <h2 className="mb-2 text-lg font-medium">K 线 / 均线与个人买卖点</h2>
          <div className="mb-6 rounded-xl border border-slate-200 p-2 dark:border-white/10">
            <KlineChart
              bars={chartBars}
              markers={chart?.markers ?? []}
              range={chartRange}
              onRangeChange={(next) => void onChartRangeChange(next)}
            />
            {chart?.markers_note && (
              <p data-testid="markers-note" className="mt-1 text-xs text-amber-600 dark:text-amber-400">
                {chart.markers_note}
              </p>
            )}
            <p className="mt-1 text-xs text-slate-500">
              {chartBars.length} 个交易日 · 复权口径 {chart?.adjust_type ?? "none"} · 数据源{" "}
              {chart?.data_source ?? "--"} · 均线 MA5/10/20/60
            </p>
            {chart?.notice && <p className="mt-1 text-[11px] text-slate-500">{chart.notice}</p>}
          </div>

          <h2 className="mb-2 text-lg font-medium">数据溯源</h2>
          {detail.latest ? (
            <div className="overflow-x-auto rounded-xl border border-slate-200 dark:border-white/10">
              <table className="w-full text-sm">
                <tbody>
                  <ProvRow label="source" value={detail.latest.source} />
                  <ProvRow label="source_version" value={detail.latest.source_version ?? "--"} />
                  <ProvRow label="revision" value={String(detail.latest.revision)} />
                  <ProvRow label="business_time" value={detail.latest.business_time} />
                  <ProvRow label="disclosed_at" value={formatDateTime(detail.latest.disclosed_at)} />
                  <ProvRow label="captured_at" value={formatDateTime(detail.latest.captured_at)} />
                  <ProvRow label="quality_status" value={detail.latest.quality_status} />
                  <ProvRow label="is_conflict" value={String(detail.latest.is_conflict)} />
                </tbody>
              </table>
            </div>
          ) : (
            <p className="text-sm text-slate-500">暂无溯源数据</p>
          )}
          <EvidenceBriefCard securityId={sid} />
          <SymbolAnalyticsCard securityId={sid} />
          <RiskStressPanel securityId={sid} />
          <ResearchNotesPanel securityId={sid} />
        </>
      )}
    </main>
  );
}

function Stat({
  label,
  value,
  className,
  "data-testid": testId,
}: {
  label: string;
  value: string;
  className?: string;
  "data-testid"?: string;
}) {
  return (
    <div
      data-testid={testId}
      className="rounded-xl border border-slate-200 p-3 dark:border-white/10"
    >
      <div className="text-xs text-slate-500">{label}</div>
      <div className={`mt-1 inline-block px-1 font-semibold tabular-nums ${className ?? ""}`}>
        {value}
      </div>
    </div>
  );
}

function ProvRow({ label, value }: { label: string; value: string }) {
  return (
    <tr className="border-t border-slate-100 dark:border-white/[0.06]">
      <td className="w-56 px-3 py-2 font-mono text-xs text-slate-500">{label}</td>
      <td className="px-3 py-2 font-mono text-xs">{value}</td>
    </tr>
  );
}

