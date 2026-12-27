"use client";

import { useState } from "react";
import RegimeRibbon from "@/components/RegimeRibbon";
import { fetchWatchlists, postRegimeAnalyze, type RegimeAnalyzeResponse } from "@/lib/api";

/** U13: on-demand regime ribbon embedded on /backtest (zero network until opened). */
export default function RegimeRibbonCard() {
  const [data, setData] = useState<RegimeAnalyzeResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function load() {
    setLoading(true);
    setError(null);
    try {
      const lists = await fetchWatchlists();
      const symbols = (lists[0]?.items ?? []).map((i) => i.security_id).slice(0, 20);
      if (symbols.length < 2) {
        setError("自选池不足 2 只标的");
        return;
      }
      setData(await postRegimeAnalyze({ symbols, high_vol_cash_ratio: 0.5 }));
    } catch {
      setError("市场状态加载失败");
    } finally {
      setLoading(false);
    }
  }

  return (
    <details
      data-testid="backtest-regime-card"
      className="mb-4 rounded-xl border border-slate-200 p-3 dark:border-white/10"
      onToggle={(e) => {
        if (e.currentTarget.open && !data && !loading) void load();
      }}
    >
      <summary className="cursor-pointer text-xs text-slate-600 dark:text-slate-300">
        市场环境状态（Trend × Volatility Ribbon）
      </summary>
      <div className="mt-2">
        {loading && <p className="text-xs text-slate-500">计算中…</p>}
        {error && <p className="text-xs text-amber-600">{error}</p>}
        {data && <RegimeRibbon data={data} />}
      </div>
    </details>
  );
}
