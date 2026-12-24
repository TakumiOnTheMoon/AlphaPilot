"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { EmptyState, ErrorState, LoadingState, QualityBadge } from "@/components/StateViews";
import AuthRequiredNotice from "@/components/AuthRequiredNotice";
import CorrelationCard from "@/components/CorrelationCard";
import {
  ApiError,
  addWatchlistItem,
  fetchAuthMe,
  fetchMarketCorrelation,
  fetchSecurities,
  fetchWatchlists,
  removeWatchlistItem,
  type AuthMe,
  type SecuritySummary,
  type WatchlistItemOut,
} from "@/lib/api";
import { changeColorClass, formatPercent, formatPrice } from "@/lib/format";

type LoadState = "loading" | "ok" | "error";

export default function WatchlistPage() {
  const [state, setState] = useState<LoadState>("loading");
  const [items, setItems] = useState<WatchlistItemOut[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [securities, setSecurities] = useState<SecuritySummary[]>([]);
  const [selected, setSelected] = useState<string>("");
  const [busy, setBusy] = useState(false);
  const [auth, setAuth] = useState<AuthMe | null>(null);

  const load = useCallback(async () => {
    setState("loading");
    setError(null);
    try {
      const wls = await fetchWatchlists();
      const first = wls.length > 0 ? wls[0] : null;
      setItems(first ? first.items : []);
      setState("ok");
    } catch (err) {
      setError(err instanceof ApiError ? `${err.code}: ${err.message}` : "unknown error");
      setState("error");
    }
  }, []);

  useEffect(() => {
    void load();
    fetchSecurities({ limit: 100 })
      .then((res) => setSecurities(res.items))
      .catch(() => undefined);
    fetchAuthMe()
      .then((me) => setAuth(me))
      .catch(() => undefined);
  }, [load]);

  const locked = Boolean(auth?.auth_required && !auth.authenticated);

  async function onAdd() {
    if (!selected) return;
    setBusy(true);
    try {
      await addWatchlistItem(Number(selected));
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? `${err.code}: ${err.message}` : "unknown error");
    } finally {
      setBusy(false);
    }
  }

  async function onRemove(itemId: number) {
    setBusy(true);
    try {
      await removeWatchlistItem(itemId);
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? `${err.code}: ${err.message}` : "unknown error");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="mx-auto max-w-[1400px] p-4 sm:p-6 lg:p-7">
      <h1 className="mb-4 text-xl font-semibold">自选股</h1>

      {locked ? (
        <AuthRequiredNotice what="自选股管理" />
      ) : (
        <div className="mb-4 flex flex-wrap items-center gap-2">
          <select
            value={selected}
            onChange={(e) => setSelected(e.target.value)}
            aria-label="选择要添加的标的"
            className="rounded border border-slate-300 px-3 py-1.5 text-sm dark:border-white/10 dark:bg-white/[0.04]"
          >
            <option value="">选择标的…</option>
            {securities.map((s) => (
              <option key={s.security_id} value={s.security_id}>
                {s.code} {s.name}
              </option>
            ))}
          </select>
          <button
            type="button"
            onClick={() => void onAdd()}
            disabled={!selected || busy}
            className="rounded bg-slate-900 px-3 py-1.5 text-sm text-white disabled:opacity-40 dark:bg-slate-100 dark:text-slate-900"
          >
            添加自选
          </button>
        </div>
      )}

      {state === "loading" && <LoadingState />}
      {state === "error" && <ErrorState message={error ?? "unknown"} onRetry={() => void load()} />}

      {state === "ok" && items.length === 0 && (
        <EmptyState
          message="自选股为空"
          hint="从上方选择标的并点击「添加自选」，或确认后端已执行 seed（python -m app.worker.seed_mock）"
        />
      )}

      {state === "ok" && items.length > 0 && (
        <div className="mb-6 overflow-x-auto rounded-xl border border-slate-200 dark:border-white/10">
          <table className="w-full text-sm tabular-nums">
            <thead className="bg-slate-50 text-left text-slate-500 dark:bg-white/[0.04]">
              <tr>
                <th className="px-3 py-2">代码</th>
                <th className="px-3 py-2">名称</th>
                <th className="px-3 py-2">行业</th>
                <th className="px-3 py-2 text-right">最新价</th>
                <th className="px-3 py-2 text-right">涨跌幅</th>
                <th className="px-3 py-2">质量</th>
                <th className="px-3 py-2 text-right">操作</th>
              </tr>
            </thead>
            <tbody>
              {items.map((it) => (
                <tr key={it.id} className="border-t border-slate-100 dark:border-white/[0.06]">
                  <td className="px-3 py-2">{it.code}</td>
                  <td className="px-3 py-2">
                    <Link href={`/securities/${it.security_id}`} className="hover:underline">
                      {it.name}
                    </Link>
                  </td>
                  <td className="px-3 py-2 text-slate-500">{it.industry ?? "--"}</td>
                  <td className="px-3 py-2 text-right">{formatPrice(it.latest_close)}</td>
                  <td className={`px-3 py-2 text-right ${changeColorClass(it.change_pct)}`}>
                    {formatPercent(it.change_pct)}
                  </td>
                  <td className="px-3 py-2">
                    <QualityBadge status={it.quality_status} />
                  </td>
                  <td className="px-3 py-2 text-right">
                    {!locked && (
                      <button
                        type="button"
                        onClick={() => void onRemove(it.id)}
                        disabled={busy}
                        className="rounded border border-slate-300 px-2 py-1 text-xs hover:bg-slate-100 disabled:opacity-40 dark:border-white/10 dark:hover:bg-white/[0.06]"
                      >
                        移除
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {state === "ok" && (
        <CorrelationCard
          title="自选股相关性矩阵"
          symbolCount={items.length}
          depsKey={items.map((it) => it.security_id).join(",")}
          emptyHint="自选股至少需要 2 只标的才能计算相关性矩阵。"
          fetcher={(window) =>
            fetchMarketCorrelation({
              symbols: items.map((it) => it.security_id),
              window,
            })
          }
        />
      )}
    </main>
  );
}
