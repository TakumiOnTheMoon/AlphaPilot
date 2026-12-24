"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { EvidenceBriefCard } from "@/components/EvidenceBriefCard";
import { PriceChart } from "@/components/PriceChart";
import ResearchNotesPanel from "@/components/ResearchNotesPanel";
import { ErrorState, LoadingState, QualityBadge } from "@/components/StateViews";
import {
  ApiError,
  addWatchlistItem,
  fetchSecurity,
  fetchSecurityBars,
  fetchWatchlists,
  removeWatchlistItem,
  type BarPoint,
  type SecurityDetail,
} from "@/lib/api";
import { changeColorClass, formatDateTime, formatPercent, formatPrice } from "@/lib/format";

type LoadState = "loading" | "ok" | "error";

export default function SecurityDetailPage({ params }: { params: { securityId: string } }) {
  const sid = Number(params.securityId);

  const [state, setState] = useState<LoadState>("loading");
  const [detail, setDetail] = useState<SecurityDetail | null>(null);
  const [bars, setBars] = useState<BarPoint[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [inWatchlist, setInWatchlist] = useState(false);
  const [itemId, setItemId] = useState<number | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    setState("loading");
    setError(null);
    try {
      const [d, b, wls] = await Promise.all([
        fetchSecurity(sid),
        fetchSecurityBars(sid, { limit: 130 }),
        fetchWatchlists(),
      ]);
      setDetail(d);
      setBars(b.items);
      const found = wls.flatMap((w) => w.items).find((i) => i.security_id === sid);
      setInWatchlist(!!found);
      setItemId(found ? found.id : null);
      setState("ok");
    } catch (err) {
      setError(err instanceof ApiError ? `${err.code}: ${err.message}` : "unknown error");
      setState("error");
    }
  }, [sid]);

  useEffect(() => {
    void load();
  }, [load]);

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

  let changePct: number | null = null;
  if (bars.length >= 2) {
    const prev = bars[bars.length - 2].close;
    const last = bars[bars.length - 1].close;
    if (prev > 0) changePct = ((last - prev) / prev) * 100;
  }

  return (
    <main className="mx-auto max-w-6xl p-4 sm:p-6">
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
                  ? "border border-slate-300 dark:border-slate-600"
                  : "bg-slate-900 text-white dark:bg-slate-100 dark:text-slate-900"
              }`}
            >
              {inWatchlist ? "移除自选" : "加入自选"}
            </button>
          </div>

          <section className="mb-6 grid grid-cols-2 gap-3 sm:grid-cols-4">
            <Stat label="最新价" value={formatPrice(detail.latest?.close)} />
            <Stat
              label="涨跌幅"
              value={formatPercent(changePct)}
              className={changeColorClass(changePct)}
            />
            <Stat label="行业" value={detail.industry ?? "--"} />
            <Stat label="类型 / 状态" value={`${detail.security_type} / ${detail.listing_status}`} />
          </section>

          <h2 className="mb-2 text-lg font-medium">K 线 / 收盘价趋势</h2>
          <div className="mb-6 rounded-lg border border-slate-200 p-2 dark:border-slate-700">
            <PriceChart bars={bars} />
            <p className="mt-1 text-xs text-slate-500">
              {bars.length} 个交易日 · 复权口径 none · 数据源 mock（演示数据）
            </p>
          </div>

          <h2 className="mb-2 text-lg font-medium">数据溯源</h2>
          {detail.latest ? (
            <div className="overflow-x-auto rounded-lg border border-slate-200 dark:border-slate-700">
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
}: {
  label: string;
  value: string;
  className?: string;
}) {
  return (
    <div className="rounded-lg border border-slate-200 p-3 dark:border-slate-700">
      <div className="text-xs text-slate-500">{label}</div>
      <div className={`mt-1 font-semibold tabular-nums ${className ?? ""}`}>{value}</div>
    </div>
  );
}

function ProvRow({ label, value }: { label: string; value: string }) {
  return (
    <tr className="border-t border-slate-100 dark:border-slate-800">
      <td className="w-56 px-3 py-2 font-mono text-xs text-slate-500">{label}</td>
      <td className="px-3 py-2 font-mono text-xs">{value}</td>
    </tr>
  );
}

