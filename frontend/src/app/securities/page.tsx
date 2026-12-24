"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { EmptyState, ErrorState, LoadingState, QualityBadge } from "@/components/StateViews";
import { ApiError, fetchSecurities, type SecuritySummary } from "@/lib/api";
import { changeColorClass, formatPercent, formatPrice } from "@/lib/format";

type LoadState = "loading" | "ok" | "error";

export default function SecuritiesPage() {
  const [state, setState] = useState<LoadState>("loading");
  const [items, setItems] = useState<SecuritySummary[]>([]);
  const [total, setTotal] = useState(0);
  const [error, setError] = useState<string | null>(null);

  const [q, setQ] = useState("");
  const [industry, setIndustry] = useState("");
  const [market, setMarket] = useState("");

  // debounce keyword
  const [debouncedQ, setDebouncedQ] = useState("");
  useEffect(() => {
    const t = setTimeout(() => setDebouncedQ(q), 300);
    return () => clearTimeout(t);
  }, [q]);

  useEffect(() => {
    let cancelled = false;
    async function run() {
      setState("loading");
      setError(null);
      try {
        const res = await fetchSecurities({
          q: debouncedQ || undefined,
          industry: industry || undefined,
          market: market || undefined,
          limit: 100,
        });
        if (!cancelled) {
          setItems(res.items);
          setTotal(res.total);
          setState("ok");
        }
      } catch (err) {
        if (!cancelled) {
          setError(err instanceof ApiError ? `${err.code}: ${err.message}` : "unknown error");
          setState("error");
        }
      }
    }
    void run();
    return () => {
      cancelled = true;
    };
  }, [debouncedQ, industry, market]);

  return (
    <main className="mx-auto max-w-[1400px] p-4 sm:p-6 lg:p-7">
      <h1 className="mb-4 text-xl font-semibold">标的搜索</h1>

      <div className="mb-4 flex flex-wrap gap-2">
        <input
          type="search"
          value={q}
          onChange={(e) => setQ(e.target.value)}
          placeholder="按代码/名称搜索（如 600000 / 茅台）"
          aria-label="搜索标的"
          className="w-full rounded border border-slate-300 px-3 py-1.5 text-sm sm:w-64 dark:border-white/10 dark:bg-white/[0.04]"
        />
        <select
          value={industry}
          onChange={(e) => setIndustry(e.target.value)}
          aria-label="行业筛选"
          className="rounded border border-slate-300 px-3 py-1.5 text-sm dark:border-white/10 dark:bg-white/[0.04]"
        >
          <option value="">全部行业</option>
          {["银行", "白酒", "保险", "证券", "有色金属", "电力", "光伏", "汽车", "电池", "电子", "家用电器", "指数"].map(
            (ind) => (
              <option key={ind} value={ind}>
                {ind}
              </option>
            ),
          )}
        </select>
        <input
          value={market}
          onChange={(e) => setMarket(e.target.value)}
          placeholder="市场 (CN)"
          aria-label="市场筛选"
          className="w-28 rounded border border-slate-300 px-3 py-1.5 text-sm dark:border-white/10 dark:bg-white/[0.04]"
        />
        <span className="self-center text-xs text-slate-500">
          共 {state === "ok" ? total : "…"} 条
        </span>
      </div>

      {state === "loading" && <LoadingState />}
      {state === "error" && <ErrorState message={error ?? "unknown"} />}

      {state === "ok" && items.length === 0 && (
        <EmptyState message="没有匹配的标的" hint="请调整关键词或筛选条件" />
      )}

      {state === "ok" && items.length > 0 && (
        <div className="overflow-x-auto rounded-xl border border-slate-200 dark:border-white/10">
          <table className="w-full text-sm tabular-nums">
            <thead className="bg-slate-50 text-left text-slate-500 dark:bg-white/[0.04]">
              <tr>
                <th className="px-3 py-2">代码</th>
                <th className="px-3 py-2">名称</th>
                <th className="px-3 py-2">行业</th>
                <th className="px-3 py-2 text-right">最新价</th>
                <th className="px-3 py-2 text-right">涨跌幅</th>
                <th className="px-3 py-2">质量</th>
              </tr>
            </thead>
            <tbody>
              {items.map((s) => (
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
                  <td className="px-3 py-2">
                    <QualityBadge status={s.quality_status} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </main>
  );
}
