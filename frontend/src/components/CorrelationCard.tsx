"use client";

import { useEffect, useRef, useState } from "react";
import CorrelationMatrixChart from "@/components/CorrelationMatrixChart";
import {
  ApiError,
  CORRELATION_WINDOWS,
  type CorrelationResponse,
  type CorrelationWindow,
} from "@/lib/api";

/** Phase R-3: correlation matrix card with 60/120/250-day window switch. */
export default function CorrelationCard({
  title,
  fetcher,
  symbolCount,
  depsKey = "",
  emptyHint,
}: {
  title: string;
  fetcher: (window: CorrelationWindow) => Promise<CorrelationResponse>;
  symbolCount: number;
  depsKey?: string | number;
  emptyHint?: string;
}) {
  const [window, setWindow] = useState<CorrelationWindow>(60);
  const [state, setState] = useState<"idle" | "loading" | "ok" | "error">("idle");
  const [data, setData] = useState<CorrelationResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const fetcherRef = useRef(fetcher);
  fetcherRef.current = fetcher;
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    if (symbolCount < 2) {
      setData(null);
      setState("idle");
      setError(null);
      return;
    }
    let cancelled = false;
    setState("loading");
    setError(null);
    fetcherRef
      .current(window)
      .then((res) => {
        if (cancelled) return;
        setData(res);
        setState("ok");
      })
      .catch((err) => {
        if (cancelled) return;
        setError(err instanceof ApiError ? `${err.code}: ${err.message}` : "unknown error");
        setState("error");
      });
    return () => {
      cancelled = true;
    };
  }, [window, symbolCount, depsKey, reloadKey]);

  return (
    <section
      data-testid="correlation-card"
      className="mb-6 rounded-xl border border-slate-200 p-4 dark:border-white/10"
    >
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <h2 className="text-base font-medium">{title}</h2>
        <div className="flex items-center gap-1" role="group" aria-label="相关性窗口">
          {CORRELATION_WINDOWS.map((w) => (
            <button
              key={w}
              type="button"
              data-testid={`corr-window-${w}`}
              onClick={() => setWindow(w)}
              aria-pressed={window === w}
              className={`rounded px-2 py-1 text-xs ${
                window === w
                  ? "bg-slate-900 text-white dark:bg-slate-100 dark:text-slate-900"
                  : "border border-slate-300 hover:bg-slate-100 dark:border-white/10 dark:hover:bg-white/[0.06]"
              }`}
            >
              {w} 日
            </button>
          ))}
        </div>
      </div>

      {symbolCount < 2 ? (
        <p data-testid="correlation-hint" className="text-xs text-slate-500">
          {emptyHint ?? "至少需要 2 只标的后才能计算相关性矩阵。"}
        </p>
      ) : (
        <>
          {state === "loading" && (
            <p data-testid="correlation-loading" className="text-xs text-slate-500">
              计算相关性矩阵中…
            </p>
          )}
          {state === "error" && (
            <div data-testid="correlation-error" className="flex items-center gap-2 text-xs text-red-600 dark:text-red-400">
              <span>{error ?? "加载失败"}</span>
              <button
                type="button"
                onClick={() => setReloadKey((n) => n + 1)}
                className="rounded border border-slate-300 px-2 py-0.5 hover:bg-slate-100 dark:border-white/10 dark:hover:bg-white/[0.06]"
              >
                重试
              </button>
            </div>
          )}
          {state === "ok" &&
            data &&
            (data.insufficient_data ||
              !Array.isArray(data.matrix) ||
              data.matrix.length === 0 ||
              !Array.isArray(data.symbols)) && (
              <p
                data-testid="correlation-insufficient"
                className="text-xs text-amber-600 dark:text-amber-400"
              >
                {data.note || "共同有效交易日不足，暂无相关性矩阵。"}
              </p>
            )}
          {state === "ok" &&
            data &&
            !data.insufficient_data &&
            Array.isArray(data.matrix) &&
            data.matrix.length > 0 &&
            Array.isArray(data.symbols) && (
            <>
              <CorrelationMatrixChart
                symbols={data.symbols}
                matrix={data.matrix}
                highPairs={data.high_correlation_pairs}
              />
              <p data-testid="correlation-meta" className="mt-2 text-xs text-slate-500">
                窗口 {data.window} 日 · 共同交易日 {data.common_dates} · 有效收益样本{" "}
                {data.returns_used} · 区间 {data.start_date ?? "--"} ~ {data.end_date ?? "--"}
              </p>
              <p className="mt-1 text-[11px] text-slate-500">{data.note}</p>
            </>
          )}
        </>
      )}
    </section>
  );
}
