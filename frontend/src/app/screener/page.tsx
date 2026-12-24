"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { EmptyState, ErrorState, LoadingState, QualityBadge } from "@/components/StateViews";
import {
  ApiError,
  addWatchlistItem,
  fetchAuthMe,
  fetchScreener,
  type AuthMe,
  type ScreenerItem,
  type ScreenerParams,
  type ScreenerResponse,
} from "@/lib/api";
import { changeColorClass, formatPrice, formatVolume, pnlColorClass } from "@/lib/format";

const BOARDS = [
  { value: "ALL", label: "全部板块" },
  { value: "MAIN", label: "主板" },
  { value: "GEM", label: "创业板" },
  { value: "STAR", label: "科创板" },
  { value: "BSE", label: "北交所" },
];

function errText(err: unknown): string {
  return err instanceof ApiError ? `${err.code}: ${err.message}` : "unknown error";
}

/** Phase O stock screener: read-only filters over stored daily bars (no network). */
export default function ScreenerPage() {
  const [state, setState] = useState<"loading" | "ok" | "error">("loading");
  const [error, setError] = useState<string | null>(null);
  const [data, setData] = useState<ScreenerResponse | null>(null);
  const [auth, setAuth] = useState<AuthMe | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [selectedIds, setSelectedIds] = useState<number[]>([]);

  function toggleSelected(id: number, checked: boolean) {
    setSelectedIds((prev) => {
      if (checked) {
        if (prev.includes(id) || prev.length >= 10) return prev;
        return [...prev, id];
      }
      return prev.filter((v) => v !== id);
    });
  }

  function portfolioBacktestHref(ids: number[]): string {
    return `/backtest?mode=portfolio&symbols=${ids.join(",")}`;
  }

  const [board, setBoard] = useState("ALL");
  const [includeSt, setIncludeSt] = useState(true);
  const [onlySt, setOnlySt] = useState(false);
  const [changeMin, setChangeMin] = useState("");
  const [changeMax, setChangeMax] = useState("");
  const [momentumDays, setMomentumDays] = useState("20");
  const [momentumMin, setMomentumMin] = useState("");
  const [momentumMax, setMomentumMax] = useState("");
  const [aboveMa20, setAboveMa20] = useState<"any" | "yes" | "no">("any");
  const [sort, setSort] = useState<ScreenerParams["sort"]>("change_pct");
  const [order, setOrder] = useState<"asc" | "desc">("desc");

  function buildParams(): ScreenerParams {
    const num = (raw: string): number | undefined => {
      const v = Number(raw);
      return raw.trim() === "" || !Number.isFinite(v) ? undefined : v;
    };
    return {
      board: board === "ALL" ? undefined : board,
      include_st: includeSt,
      only_st: onlySt || undefined,
      change_min: num(changeMin),
      change_max: num(changeMax),
      momentum_days: Number.isInteger(Number(momentumDays)) && Number(momentumDays) >= 1 ? Number(momentumDays) : 20,
      momentum_min: num(momentumMin),
      momentum_max: num(momentumMax),
      above_ma20: aboveMa20 === "any" ? undefined : aboveMa20 === "yes",
      sort,
      order,
      limit: 100,
    };
  }

  const load = useCallback(async (params: ScreenerParams) => {
    setState("loading");
    setError(null);
    try {
      const [res, me] = await Promise.all([fetchScreener(params), fetchAuthMe().catch(() => null)]);
      setData(res);
      setAuth(me);
      setState("ok");
    } catch (err) {
      setError(errText(err));
      setState("error");
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    void load(buildParams());
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const locked = Boolean(auth?.auth_required && !auth.authenticated);

  async function onSearch() {
    setNotice(null);
    await load(buildParams());
  }

  async function onAddToWatchlist(item: ScreenerItem) {
    setNotice(null);
    if (locked) {
      setNotice("请先登录后再加入自选（登录后可管理自选股）。");
      return;
    }
    setBusy(true);
    try {
      await addWatchlistItem(item.security_id);
      setNotice(`已加入自选：${item.code} ${item.name}`);
    } catch (err) {
      setNotice(errText(err));
    } finally {
      setBusy(false);
    }
  }
  return (
    <main className="mx-auto max-w-6xl p-4 sm:p-6">
      <div className="mb-4 flex flex-wrap items-center gap-3">
        <h1 className="text-xl font-semibold">选股器</h1>
        <span className="rounded bg-amber-100 px-2 py-0.5 text-xs font-medium text-amber-800 dark:bg-amber-900 dark:text-amber-200">
          只读筛选 · 不含实时行情
        </span>
      </div>
      <p className="mb-4 text-xs text-slate-500">
        {data?.note ??
          "对已入库标准化日线做只读筛选（板块含 ST、涨跌幅区间、N 日动量、是否站上 MA20、排序），不联网、不触发交易。"}
      </p>

      <form
        data-testid="screener-form"
        onSubmit={(e) => {
          e.preventDefault();
          void onSearch();
        }}
        className="mb-4 rounded-lg border border-slate-200 p-4 dark:border-slate-700"
      >
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-4 lg:grid-cols-6">
          <Field label="板块">
            <select
              data-testid="scr-board"
              value={board}
              onChange={(e) => setBoard(e.target.value)}
              className="w-full rounded border border-slate-300 px-2 py-1.5 text-sm dark:border-slate-600 dark:bg-slate-800"
            >
              {BOARDS.map((b) => (
                <option key={b.value} value={b.value}>
                  {b.label}
                </option>
              ))}
            </select>
          </Field>
          <Field label="ST 处理">
            <div className="flex items-center gap-3 py-1 text-xs">
              <label className="flex items-center gap-1">
                <input
                  type="checkbox"
                  data-testid="scr-include-st"
                  checked={includeSt}
                  onChange={(e) => setIncludeSt(e.target.checked)}
                />
                含 ST
              </label>
              <label className="flex items-center gap-1">
                <input
                  type="checkbox"
                  data-testid="scr-only-st"
                  checked={onlySt}
                  onChange={(e) => setOnlySt(e.target.checked)}
                />
                仅 ST
              </label>
            </div>
          </Field>
          <Field label="涨跌幅最小 (%)">
            <input
              inputMode="decimal"
              data-testid="scr-change-min"
              value={changeMin}
              onChange={(e) => setChangeMin(e.target.value)}
              placeholder="例如 -5"
              className="w-full rounded border border-slate-300 px-2 py-1.5 text-sm dark:border-slate-600 dark:bg-slate-800"
            />
          </Field>
          <Field label="涨跌幅最大 (%)">
            <input
              inputMode="decimal"
              data-testid="scr-change-max"
              value={changeMax}
              onChange={(e) => setChangeMax(e.target.value)}
              placeholder="例如 10"
              className="w-full rounded border border-slate-300 px-2 py-1.5 text-sm dark:border-slate-600 dark:bg-slate-800"
            />
          </Field>
          <Field label="动量天数 N">
            <input
              inputMode="numeric"
              data-testid="scr-momentum-days"
              value={momentumDays}
              onChange={(e) => setMomentumDays(e.target.value)}
              className="w-full rounded border border-slate-300 px-2 py-1.5 text-sm dark:border-slate-600 dark:bg-slate-800"
            />
          </Field>
          <Field label="N 日动量最小 (%)">
            <input
              inputMode="decimal"
              data-testid="scr-momentum-min"
              value={momentumMin}
              onChange={(e) => setMomentumMin(e.target.value)}
              placeholder="例如 5"
              className="w-full rounded border border-slate-300 px-2 py-1.5 text-sm dark:border-slate-600 dark:bg-slate-800"
            />
          </Field>
          <Field label="N 日动量最大 (%)">
            <input
              inputMode="decimal"
              data-testid="scr-momentum-max"
              value={momentumMax}
              onChange={(e) => setMomentumMax(e.target.value)}
              placeholder="可选"
              className="w-full rounded border border-slate-300 px-2 py-1.5 text-sm dark:border-slate-600 dark:bg-slate-800"
            />
          </Field>
          <Field label="MA20">
            <select
              data-testid="scr-above-ma20"
              value={aboveMa20}
              onChange={(e) => setAboveMa20(e.target.value as "any" | "yes" | "no")}
              className="w-full rounded border border-slate-300 px-2 py-1.5 text-sm dark:border-slate-600 dark:bg-slate-800"
            >
              <option value="any">不限</option>
              <option value="yes">站上 MA20</option>
              <option value="no">低于 MA20</option>
            </select>
          </Field>
          <Field label="排序字段">
            <select
              data-testid="scr-sort"
              value={sort}
              onChange={(e) => setSort(e.target.value as ScreenerParams["sort"])}
              className="w-full rounded border border-slate-300 px-2 py-1.5 text-sm dark:border-slate-600 dark:bg-slate-800"
            >
              <option value="change_pct">涨跌幅</option>
              <option value="momentum_pct">N 日动量</option>
              <option value="close">最新价</option>
              <option value="score">综合评分</option>
            </select>
          </Field>
          <Field label="排序方向">
            <select
              data-testid="scr-order"
              value={order}
              onChange={(e) => setOrder(e.target.value as "asc" | "desc")}
              className="w-full rounded border border-slate-300 px-2 py-1.5 text-sm dark:border-slate-600 dark:bg-slate-800"
            >
              <option value="desc">降序</option>
              <option value="asc">升序</option>
            </select>
          </Field>
          {/* FIELDS_MARKER */}
        </div>
        <div className="mt-3 flex flex-wrap items-center gap-3">
          <button
            type="submit"
            data-testid="scr-submit"
            disabled={busy || state === "loading"}
            className="rounded bg-slate-900 px-4 py-1.5 text-sm text-white disabled:opacity-40 dark:bg-slate-100 dark:text-slate-900"
          >
            {state === "loading" ? "筛选中…" : "筛选"}
          </button>
          {locked && (
            <span data-testid="scr-login-hint" className="text-xs text-amber-600 dark:text-amber-400">
              未登录仅可浏览筛选结果；登录后可「加入自选」。
            </span>
          )}
          {notice && (
            <span data-testid="scr-notice" className="text-xs text-amber-600 dark:text-amber-400">
              {notice}
            </span>
          )}
        </div>
      </form>
      {state === "loading" && <LoadingState />}
      {state === "error" && <ErrorState message={error ?? "unknown"} onRetry={() => void onSearch()} />}

      {state === "ok" && data && (
        <>
          <div className="mb-2 flex flex-wrap items-center gap-3 text-xs text-slate-500">
            <span data-testid="scr-total">共 {data.total} 只符合条件</span>
            {data.as_of && <span>数据日期 {data.as_of}</span>}
          </div>
          {data.items.length === 0 ? (
            <EmptyState message="没有符合条件的标的" hint="放宽涨跌幅/动量/MA20 条件后重试。" />
          ) : (
            <>
              <div
                data-testid="scr-selection-bar"
                className="mb-2 flex flex-wrap items-center gap-3 text-xs"
              >
                <span data-testid="scr-selected-count" className="text-slate-600 dark:text-slate-300">
                  已选 {selectedIds.length}/10
                </span>
                {selectedIds.length >= 2 && selectedIds.length <= 10 ? (
                  <Link
                    href={portfolioBacktestHref(selectedIds)}
                    data-testid="scr-to-portfolio-backtest"
                    className="rounded bg-slate-900 px-3 py-1 text-white hover:opacity-90 dark:bg-slate-100 dark:text-slate-900"
                  >
                    一键带入多标的组合回测（{selectedIds.length} 只）
                  </Link>
                ) : (
                  <span className="text-slate-500">勾选 2~10 只后可一键带入多标的组合回测</span>
                )}
                {selectedIds.length > 0 && (
                  <button
                    type="button"
                    data-testid="scr-clear-selection"
                    onClick={() => setSelectedIds([])}
                    className="rounded border border-slate-300 px-2 py-1 hover:bg-slate-100 dark:border-slate-600 dark:hover:bg-slate-800"
                  >
                    清除选择
                  </button>
                )}
              </div>
              <div className="overflow-x-auto rounded-lg border border-slate-200 dark:border-slate-700">
                <table data-testid="screener-table" className="w-full text-sm tabular-nums">
                  <thead className="bg-slate-50 text-left text-slate-500 dark:bg-slate-800">
                    <tr>
                      <th className="px-2 py-2">
                        <span className="sr-only">选择</span>
                      </th>
                      <th className="px-3 py-2">代码</th>
                    <th className="px-3 py-2">名称</th>
                    <th className="px-3 py-2">板块</th>
                    <th className="px-3 py-2 text-right">最新价</th>
                    <th className="px-3 py-2 text-right">涨跌幅</th>
                    <th className="px-3 py-2 text-right">N 日动量</th>
                    <th className="px-3 py-2 text-right">MA20</th>
                    <th className="px-3 py-2">站上 MA20</th>
                    <th className="px-3 py-2 text-right">成交量</th>
                    <th className="px-3 py-2 text-right">评分</th>
                    <th className="px-3 py-2">质量</th>
                    <th className="px-3 py-2 text-right">操作</th>
                  </tr>
                </thead>
                <tbody>
                  {data.items.map((it) => (
                    <tr
                      key={it.security_id}
                      data-testid={`screener-row-${it.security_id}`}
                      className="border-t border-slate-100 dark:border-slate-800"
                    >
                      <td className="px-2 py-2">
                        <input
                          type="checkbox"
                          data-testid={`screener-select-${it.security_id}`}
                          aria-label={`选择 ${it.code}`}
                          checked={selectedIds.includes(it.security_id)}
                          onChange={(e) => toggleSelected(it.security_id, e.target.checked)}
                          disabled={
                            !selectedIds.includes(it.security_id) && selectedIds.length >= 10
                          }
                        />
                      </td>
                      <td className="px-3 py-2">{it.code}</td>
                      <td className="px-3 py-2">
                        <Link href={`/securities/${it.security_id}`} className="hover:underline">
                          {it.name}
                        </Link>
                        {it.is_st && (
                          <span className="ml-1 rounded bg-red-100 px-1 text-[10px] text-red-700 dark:bg-red-900 dark:text-red-200">
                            ST
                          </span>
                        )}
                      </td>
                      <td className="px-3 py-2">{it.board_type}</td>
                      <td className="px-3 py-2 text-right">{formatPrice(it.latest_close)}</td>
                      <td className={`px-3 py-2 text-right ${changeColorClass(it.change_pct)}`}>
                        {it.change_pct === null
                          ? "--"
                          : `${it.change_pct > 0 ? "+" : ""}${it.change_pct.toFixed(2)}%`}
                      </td>
                      <td className={`px-3 py-2 text-right ${changeColorClass(it.momentum_pct)}`}>
                        {it.momentum_pct === null
                          ? "--"
                          : `${it.momentum_pct > 0 ? "+" : ""}${it.momentum_pct.toFixed(2)}%`}
                      </td>
                      <td className="px-3 py-2 text-right">
                        {it.ma20 === null ? "--" : it.ma20.toFixed(2)}
                      </td>
                      <td className="px-3 py-2">
                        {it.above_ma20 === null ? "--" : it.above_ma20 ? "是" : "否"}
                      </td>
                      <td className="px-3 py-2 text-right">{formatVolume(it.volume)}</td>
                      <td className="px-3 py-2 text-right">
                        {it.score === null ? "--" : it.score.toFixed(1)}
                      </td>
                      <td className="px-3 py-2">
                        <QualityBadge status={it.quality_status} />
                      </td>
                      <td className="px-3 py-2 text-right">
                        <span className="inline-flex flex-wrap justify-end gap-1">
                          <Link
                            href={`/backtest?symbol=${it.security_id}`}
                            data-testid={`screener-backtest-${it.security_id}`}
                            className="rounded border border-slate-300 px-2 py-0.5 text-xs hover:bg-slate-100 dark:border-slate-600 dark:hover:bg-slate-800"
                          >
                            一键回测
                          </Link>
                          <Link
                            href={`/alerts?symbol=${it.security_id}`}
                            data-testid={`screener-alert-${it.security_id}`}
                            className="rounded border border-slate-300 px-2 py-0.5 text-xs hover:bg-slate-100 dark:border-slate-600 dark:hover:bg-slate-800"
                          >
                            新建告警
                          </Link>
                          <Link
                            href={`/securities/${it.security_id}#research-notes`}
                            data-testid={`screener-notes-${it.security_id}`}
                            className="rounded border border-slate-300 px-2 py-0.5 text-xs hover:bg-slate-100 dark:border-slate-600 dark:hover:bg-slate-800"
                          >
                            相关笔记
                          </Link>
                          <button
                            type="button"
                            data-testid={`screener-add-${it.security_id}`}
                            onClick={() => void onAddToWatchlist(it)}
                            disabled={busy}
                            className="rounded border border-slate-300 px-2 py-0.5 text-xs hover:bg-slate-100 disabled:opacity-40 dark:border-slate-600 dark:hover:bg-slate-800"
                          >
                            加入自选
                          </button>
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            </>
          )}
        </>
      )}
    </main>
  );
}

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <label className="block text-xs text-slate-600 dark:text-slate-300">
      <span className="mb-1 block">{label}</span>
      {children}
    </label>
  );
}
