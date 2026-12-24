"use client";

import { useCallback, useEffect, useState } from "react";
import AuthRequiredNotice from "@/components/AuthRequiredNotice";
import { EmptyState, ErrorState, LoadingState } from "@/components/StateViews";
import {
  ApiError,
  fetchAuthMe,
  fetchDailyDigest,
  fetchDailyDigests,
  generateDailyDigest,
  type AuthMe,
  type DailyDigest,
} from "@/lib/api";
import { formatDateTime } from "@/lib/format";

type LoadState = "loading" | "ok" | "error";

function errText(err: unknown): string {
  return err instanceof ApiError ? `${err.code}: ${err.message}` : "unknown error";
}

export default function DigestPage() {
  const [state, setState] = useState<LoadState>("loading");
  const [error, setError] = useState<string | null>(null);
  const [auth, setAuth] = useState<AuthMe | null>(null);
  const [digests, setDigests] = useState<DailyDigest[]>([]);
  const [selected, setSelected] = useState<DailyDigest | null>(null);
  const [tradeDate, setTradeDate] = useState("");
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);

  const load = useCallback(async () => {
    setState("loading");
    setError(null);
    try {
      const me = await fetchAuthMe().catch(() => null);
      setAuth(me);
      if (me?.auth_required && !me.authenticated) {
        setDigests([]);
        setSelected(null);
        setState("ok");
        return;
      }
      const res = await fetchDailyDigests({ limit: 30, offset: 0 });
      setDigests(res.items);
      setSelected((prev) => {
        if (prev && res.items.some((d) => d.id === prev.id)) return prev;
        return res.items[0] ?? null;
      });
      setState("ok");
    } catch (err) {
      setError(errText(err));
      setState("error");
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const locked = Boolean(auth?.auth_required && !auth.authenticated);

  async function onGenerate() {
    if (locked || busy) return;
    setBusy(true);
    setNotice(null);
    try {
      const digest = await generateDailyDigest(tradeDate.trim() || undefined);
      setNotice(`已生成 ${digest.trade_date} 每日简报`);
      setTradeDate("");
      const res = await fetchDailyDigests({ limit: 30, offset: 0 });
      setDigests(res.items);
      setSelected(digest);
    } catch (err) {
      setNotice(errText(err));
    } finally {
      setBusy(false);
    }
  }

  async function onSelect(tradeDateValue: string) {
    const fallback = digests.find((d) => d.trade_date === tradeDateValue) ?? null;
    try {
      setSelected(await fetchDailyDigest(tradeDateValue));
    } catch {
      setSelected(fallback);
    }
  }

  return (
    <main className="mx-auto max-w-[1400px] p-4 sm:p-6 lg:p-7">
      <div className="mb-4 flex flex-wrap items-center gap-3">
        <h1 className="text-xl font-semibold">每日简报</h1>
        <span className="rounded bg-slate-100 px-2 py-0.5 text-xs text-slate-600 dark:bg-white/[0.04] dark:text-slate-300">
          确定性汇总 · 不含新闻/财务数据
        </span>
      </div>
      <p className="mb-4 text-xs text-slate-500">
        仅基于系统已入库行情、自选股、本地账本与提醒事件生成；不伪造数据、不构成投资建议、不接入券商交易。
      </p>

      {locked && <AuthRequiredNotice what="每日简报生成与查看" />}

      {state === "loading" && <LoadingState />}
      {state === "error" && <ErrorState message={error ?? "unknown"} onRetry={() => void load()} />}

      {state === "ok" && !locked && (
        <>
          <form
            data-testid="digest-generate-form"
            onSubmit={(e) => {
              e.preventDefault();
              void onGenerate();
            }}
            className="mb-4 flex flex-wrap items-end gap-3 rounded-xl border border-slate-200 p-4 dark:border-white/10"
          >
            <label className="block text-xs text-slate-600 dark:text-slate-300">
              <span className="mb-1 block">简报日期（可选，留空取最近交易日）</span>
              <input
                type="date"
                aria-label="简报日期"
                value={tradeDate}
                onChange={(e) => setTradeDate(e.target.value)}
                className="rounded border border-slate-300 px-2 py-1.5 text-sm dark:border-white/10 dark:bg-white/[0.04]"
              />
            </label>
            <button
              type="submit"
              data-testid="digest-generate-button"
              disabled={busy}
              className="rounded bg-slate-900 px-3 py-1.5 text-sm text-white disabled:opacity-40 dark:bg-slate-100 dark:text-slate-900"
            >
              {busy ? "生成中…" : "生成简报"}
            </button>
            {notice && (
              <span data-testid="digest-notice" className="text-xs text-amber-600 dark:text-amber-400">
                {notice}
              </span>
            )}
          </form>

          <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
            <aside className="lg:col-span-1">
              <h2 className="mb-2 text-base font-medium">历史简报（{digests.length}）</h2>
              {digests.length === 0 ? (
                <EmptyState message="暂无每日简报" hint="点击「生成简报」创建最近交易日的简报。" />
              ) : (
                <div data-testid="digest-list" className="space-y-2">
                  {digests.map((d) => (
                    <button
                      key={d.id}
                      type="button"
                      data-testid={`digest-list-item-${d.trade_date}`}
                      onClick={() => void onSelect(d.trade_date)}
                      className={`block w-full rounded-lg border p-3 text-left text-sm ${
                        selected?.trade_date === d.trade_date
                          ? "border-slate-900 dark:border-slate-100"
                          : "border-slate-200 hover:bg-slate-50 dark:border-white/10 dark:hover:bg-white/[0.06]"
                      }`}
                    >
                      <div className="font-medium">{d.trade_date}</div>
                      <div className="truncate text-xs text-slate-500">{d.title}</div>
                      <div className="mt-1 text-[11px] text-slate-500">
                        数据源 {d.data_source} · 生成于 {formatDateTime(d.generated_at)}
                      </div>
                    </button>
                  ))}
                </div>
              )}
            </aside>

            <section className="lg:col-span-2">
              {selected ? (
                <article
                  data-testid="digest-detail"
                  className="rounded-xl border border-slate-200 p-4 dark:border-white/10"
                >
                  <div className="flex flex-wrap items-center gap-2">
                    <h2 className="text-lg font-medium">{selected.title}</h2>
                    <span className="rounded bg-slate-100 px-2 py-0.5 text-xs dark:bg-white/[0.04]">
                      {selected.trade_date}
                    </span>
                    <span className="ml-auto text-xs text-slate-500">
                      数据源 {selected.data_source} · {formatDateTime(selected.generated_at)}
                    </span>
                  </div>
                  <p className="mt-2 text-sm">{selected.summary}</p>

                  {selected.warnings.length > 0 && (
                    <ul
                      data-testid="digest-warnings"
                      className="mt-3 list-disc space-y-1 rounded border border-amber-200 bg-amber-50 p-2 pl-5 text-xs text-amber-900 dark:border-amber-800 dark:bg-amber-950 dark:text-amber-100"
                    >
                      {selected.warnings.map((w, idx) => (
                        <li key={idx}>{w}</li>
                      ))}
                    </ul>
                  )}

                  <div className="mt-4 space-y-4">
                    {selected.sections.map((section) => (
                      <div key={section.key} data-testid={`digest-section-${section.key}`}>
                        <h3 className="mb-1 text-base font-medium">{section.title}</h3>
                        <ul className="list-disc space-y-1 pl-5 text-sm text-slate-700 dark:text-slate-300">
                          {section.lines.map((line, idx) => (
                            <li key={idx}>{line}</li>
                          ))}
                        </ul>
                      </div>
                    ))}
                  </div>

                  <p className="mt-4 text-[11px] text-slate-500">
                    证据引用 {selected.evidence_refs.length} 条 · 仅历史事实汇总，不构成投资建议。
                  </p>
                </article>
              ) : (
                <EmptyState message="选择或生成一份简报" />
              )}
            </section>
          </div>
        </>
      )}
    </main>
  );
}

