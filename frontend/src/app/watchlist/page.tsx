"use client";

import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";
import { EmptyState, ErrorState, LoadingState, QualityBadge } from "@/components/StateViews";
import AuthRequiredNotice from "@/components/AuthRequiredNotice";
import CorrelationCard from "@/components/CorrelationCard";
import { quoteKey, useRealtimeQuotes } from "@/hooks/useRealtimeQuotes";
import {
  ApiError,
  addWatchlistItem,
  exportWatchlistCsv,
  fetchAuthMe,
  fetchMarketCorrelation,
  fetchSecurities,
  fetchWatchlists,
  removeWatchlistItem,
  removeWatchlistTag,
  updateWatchlistItem,
  type AuthMe,
  type SecuritySummary,
  type WatchlistItemOut,
} from "@/lib/api";
import { changeColorClass, formatPercent, formatPrice } from "@/lib/format";
import { inputClass, primaryButtonClass, secondaryButtonClass } from "@/components/Ui";

type LoadState = "loading" | "ok" | "error";

export default function WatchlistPage() {
  const [state, setState] = useState<LoadState>("loading");
  const [items, setItems] = useState<WatchlistItemOut[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [securities, setSecurities] = useState<SecuritySummary[]>([]);
  const [selected, setSelected] = useState<string>("");
  const [busy, setBusy] = useState(false);
  const [auth, setAuth] = useState<AuthMe | null>(null);
  const [tagFilter, setTagFilter] = useState<string>("");
  const [editingId, setEditingId] = useState<number | null>(null);
  const [editTags, setEditTags] = useState("");
  const [editNote, setEditNote] = useState("");
  const [editBusy, setEditBusy] = useState(false);
  const [exportNotice, setExportNotice] = useState<string | null>(null);

  function itemTags(item: WatchlistItemOut): string[] {
    return item.tags ?? item.tags_json ?? [];
  }

  const allTags = Array.from(new Set(items.flatMap((it) => itemTags(it))));
  const visibleItems = tagFilter ? items.filter((it) => itemTags(it).includes(tagFilter)) : items;
  const realtimeSymbols = useMemo(
    () => items.map((it) => quoteKey(it.code, it.exchange)),
    [items],
  );
  const { quotes: realtimeQuotes, flashes: quoteFlashes } = useRealtimeQuotes({
    symbols: realtimeSymbols,
  });

  function startEdit(item: WatchlistItemOut) {
    setEditingId(item.id);
    setEditTags(itemTags(item).join(", "));
    setEditNote(item.note ?? "");
  }

  async function onSaveEdit(itemId: number) {
    setEditBusy(true);
    setError(null);
    try {
      const tags = editTags
        .split(/[,，]/)
        .map((t) => t.trim())
        .filter(Boolean);
      await updateWatchlistItem(itemId, { note: editNote.trim() ? editNote.trim() : null, tags });
      setEditingId(null);
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? `${err.code}: ${err.message}` : "unknown error");
    } finally {
      setEditBusy(false);
    }
  }

  async function onRemoveTag(itemId: number, tag: string) {
    setError(null);
    try {
      await removeWatchlistTag(itemId, tag);
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? `${err.code}: ${err.message}` : "unknown error");
    }
  }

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
      <div className="mb-4 flex flex-wrap items-center gap-3">
        <h1 className="text-xl font-semibold">自选股</h1>
        {!locked && (
          <button
            type="button"
            data-testid="export-watchlist-csv"
            onClick={() =>
              void exportWatchlistCsv()
                .then(() => setExportNotice("自选股 CSV 已导出。"))
                .catch((err) =>
                  setExportNotice(err instanceof ApiError ? `${err.code}: ${err.message}` : "导出失败"),
                )
            }
            className="ml-auto rounded border border-slate-300 px-3 py-1 text-xs hover:bg-slate-100 dark:border-white/10 dark:hover:bg-white/[0.06]"
          >
            导出自选 CSV
          </button>
        )}
      </div>
      {exportNotice && (
        <p data-testid="export-watchlist-notice" className="mb-2 text-xs text-slate-500">
          {exportNotice}
        </p>
      )}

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

      {state === "ok" && allTags.length > 0 && (
        <div data-testid="tag-filter" className="mb-3 flex flex-wrap items-center gap-1.5 text-xs">
          <span className="text-slate-500 dark:text-slate-400">标签筛选：</span>
          <button
            type="button"
            data-testid="tag-filter-全部"
            onClick={() => setTagFilter("")}
            className={`rounded-full border px-2.5 py-1 ${
              tagFilter === ""
                ? "border-blue-500 bg-blue-50 text-blue-700 dark:bg-blue-500/15 dark:text-blue-300"
                : "border-slate-200 text-slate-600 dark:border-white/10 dark:text-slate-300"
            }`}
          >
            全部
          </button>
          {allTags.map((tag) => (
            <button
              key={tag}
              type="button"
              data-testid={`tag-filter-${tag}`}
              onClick={() => setTagFilter(tag === tagFilter ? "" : tag)}
              className={`rounded-full border px-2.5 py-1 ${
                tagFilter === tag
                  ? "border-blue-500 bg-blue-50 text-blue-700 dark:bg-blue-500/15 dark:text-blue-300"
                  : "border-slate-200 text-slate-600 dark:border-white/10 dark:text-slate-300"
              }`}
            >
              {tag}
            </button>
          ))}
        </div>
      )}

      {state === "ok" && items.length > 0 && visibleItems.length === 0 && (
        <EmptyState message="当前标签下暂无自选股" hint="切换标签筛选或为自选股添加该标签。" />
      )}

      {state === "ok" && visibleItems.length > 0 && (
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
                <th className="px-3 py-2">标签</th>
                <th className="px-3 py-2">备注</th>
                <th className="px-3 py-2 text-right">操作</th>
              </tr>
            </thead>
            <tbody>
              {visibleItems.map((it) => {
                const liveKey = quoteKey(it.code, it.exchange);
                const liveQuote = realtimeQuotes[liveKey];
                const livePrice = liveQuote?.price ?? it.latest_close;
                const liveChange = liveQuote?.change_pct ?? it.change_pct;
                const flash = quoteFlashes[liveKey];
                const flashClass = flash === "up" ? "quote-flash-up" : flash === "down" ? "quote-flash-down" : "";
                return (
                <tr key={it.id} className="border-t border-slate-100 dark:border-white/[0.06]">
                  <td className="px-3 py-2">{it.code}</td>
                  <td className="px-3 py-2">
                    <Link href={`/securities/${it.security_id}`} className="hover:underline">
                      {it.name}
                    </Link>
                  </td>
                  <td className="px-3 py-2 text-slate-500">{it.industry ?? "--"}</td>
                  <td className="px-3 py-2 text-right">
                    <span
                      data-testid={`realtime-price-${it.id}`}
                      className={`inline-block px-1 tabular-nums ${flashClass}`}
                    >
                      {formatPrice(livePrice)}
                    </span>
                  </td>
                  <td className={`px-3 py-2 text-right ${changeColorClass(liveChange)}`}>
                    <span className={`inline-block px-1 tabular-nums ${flashClass}`}>
                      {formatPercent(liveChange)}
                    </span>
                  </td>
                  <td className="px-3 py-2">
                    <QualityBadge status={it.quality_status} />
                  </td>
                  <td className="px-3 py-2">
                    {editingId === it.id ? (
                      <input
                        data-testid="watchlist-tag-input"
                        value={editTags}
                        onChange={(e) => setEditTags(e.target.value)}
                        placeholder="标签，逗号分隔"
                        className={inputClass}
                      />
                    ) : (
                      <div data-testid={`watchlist-tags-${it.id}`} className="flex flex-wrap gap-1">
                        {itemTags(it).length === 0 ? (
                          <span className="text-xs text-slate-400">--</span>
                        ) : (
                          itemTags(it).map((tag) => (
                            <span
                              key={tag}
                              className="inline-flex items-center gap-1 rounded-full border border-slate-200 bg-slate-50 px-2 py-0.5 text-[11px] dark:border-white/10 dark:bg-white/[0.04]"
                            >
                              {tag}
                              {!locked && (
                                <button
                                  type="button"
                                  aria-label={`移除标签 ${tag}`}
                                  data-testid={`watchlist-tag-remove-${it.id}-${tag}`}
                                  onClick={() => void onRemoveTag(it.id, tag)}
                                  className="text-slate-400 hover:text-red-500"
                                >
                                  ×
                                </button>
                              )}
                            </span>
                          ))
                        )}
                      </div>
                    )}
                  </td>
                  <td className="max-w-[220px] px-3 py-2 text-xs text-slate-600 dark:text-slate-300">
                    {editingId === it.id ? (
                      <input
                        data-testid="watchlist-note-input"
                        value={editNote}
                        onChange={(e) => setEditNote(e.target.value)}
                        placeholder="备注"
                        className={inputClass}
                      />
                    ) : (
                      <span className="line-clamp-2">{it.note || "--"}</span>
                    )}
                  </td>
                  <td className="px-3 py-2 text-right">
                    {!locked && (
                      <div className="flex justify-end gap-1">
                        {editingId === it.id ? (
                          <>
                            <button
                              type="button"
                              data-testid={`watchlist-save-${it.id}`}
                              onClick={() => void onSaveEdit(it.id)}
                              disabled={editBusy}
                              className={primaryButtonClass}
                            >
                              {editBusy ? "保存中…" : "保存"}
                            </button>
                            <button
                              type="button"
                              onClick={() => setEditingId(null)}
                              className={secondaryButtonClass}
                            >
                              取消
                            </button>
                          </>
                        ) : (
                          <>
                            <button
                              type="button"
                              data-testid={`watchlist-edit-${it.id}`}
                              onClick={() => startEdit(it)}
                              className={secondaryButtonClass}
                            >
                              编辑
                            </button>
                            <button
                              type="button"
                              onClick={() => void onRemove(it.id)}
                              disabled={busy}
                              className={secondaryButtonClass}
                            >
                              移除
                            </button>
                          </>
                        )}
                      </div>
                    )}
                  </td>
                </tr>
                );
              })}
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
