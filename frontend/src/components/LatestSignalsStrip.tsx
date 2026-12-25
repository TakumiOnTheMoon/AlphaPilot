"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { fetchLatestSignals, type LatestSignalsResponse } from "@/lib/api";

const STATUS_STYLES: Record<string, string> = {
  long: "border-emerald-200 bg-emerald-50 text-emerald-700 dark:border-emerald-500/25 dark:bg-emerald-500/10 dark:text-emerald-300",
  flat: "border-slate-200 bg-slate-50 text-slate-600 dark:border-white/10 dark:bg-white/[0.04] dark:text-slate-300",
  insufficient_data:
    "border-amber-200 bg-amber-50 text-amber-700 dark:border-amber-500/25 dark:bg-amber-500/10 dark:text-amber-300",
};

const STATUS_LABELS: Record<string, string> = {
  long: "多头",
  flat: "空仓",
  insufficient_data: "数据不足",
};

/** F06: lightweight 5-strategy latest signal capsule strip on the security detail page. */
export default function LatestSignalsStrip({ securityId }: { securityId: number }) {
  const [data, setData] = useState<LatestSignalsResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    setError(null);
    fetchLatestSignals(securityId)
      .then((res) => {
        if (active) setData(res);
      })
      .catch(() => {
        if (active) setError("暂无最新策略信号");
      });
    return () => {
      active = false;
    };
  }, [securityId]);

  if (error) {
    return (
      <div data-testid="latest-signals-strip" className="mb-4 text-xs text-slate-500">
        {error}
      </div>
    );
  }
  if (!data) return null;

  return (
    <section
      data-testid="latest-signals-strip"
      className="mb-4 rounded-xl border border-slate-200 p-3 dark:border-white/10"
    >
      <div className="mb-2 flex flex-wrap items-center gap-2">
        <h2 className="text-sm font-medium">5 策略最新信号</h2>
        <span className="text-[11px] text-slate-500">
          默认参数 · 截至 {data.as_of_date ?? "暂无数据"} · 仅研究速览
        </span>
      </div>
      <div className="flex flex-wrap items-center gap-1.5">
        {data.items.map((item) => (
          <Link
            key={item.strategy}
            data-testid={`signal-capsule-${item.strategy}`}
            href={`/backtest?symbol=${securityId}&strategy=${encodeURIComponent(item.strategy)}`}
            title={`${item.label}：${item.description}`}
            aria-label={`${item.label}：${STATUS_LABELS[item.status] ?? item.status}，前往回测`}
            className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[11px] transition-opacity hover:opacity-80 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500 ${
              STATUS_STYLES[item.status] ?? STATUS_STYLES.flat
            }`}
          >
            <span className="font-medium">{item.label}</span>
            <span className="opacity-75">{STATUS_LABELS[item.status] ?? item.status}</span>
          </Link>
        ))}
      </div>
      <p className="mt-2 text-[11px] text-slate-500">点击胶囊可直达对应策略回测 · 不构成买卖建议</p>
    </section>
  );
}
