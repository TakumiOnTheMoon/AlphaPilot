"use client";

import type { DrawdownPeriod } from "@/lib/api";

/** Phase R-2: Top 3 drawdown episodes table (peak -> trough -> recovery). */
export default function TopDrawdownsTable({
  drawdowns,
}: {
  drawdowns: DrawdownPeriod[];
}) {
  if (!drawdowns || drawdowns.length === 0) {
    return (
      <div data-testid="top-drawdowns-empty" className="text-xs text-slate-500">
        区间内未出现回撤（或样本不足）
      </div>
    );
  }
  return (
    <div className="overflow-x-auto rounded border border-slate-200 dark:border-white/10">
      <table data-testid="top-drawdowns-table" className="w-full text-xs tabular-nums">
        <thead className="bg-slate-50 text-left text-slate-500 dark:bg-white/[0.04]">
          <tr>
            <th className="px-2 py-1">#</th>
            <th className="px-2 py-1 text-right">回撤深度</th>
            <th className="px-2 py-1">峰值日</th>
            <th className="px-2 py-1">谷底日</th>
            <th className="px-2 py-1">修复日</th>
            <th className="px-2 py-1 text-right">修复天数</th>
            <th className="px-2 py-1">状态</th>
          </tr>
        </thead>
        <tbody>
          {drawdowns.map((ep, idx) => (
            <tr
              key={`${ep.start_date}-${ep.trough_date}-${idx}`}
              data-testid={`drawdown-row-${idx}`}
              className="border-t border-slate-100 dark:border-white/[0.06]"
            >
              <td className="px-2 py-1">{idx + 1}</td>
              <td className="px-2 py-1 text-right text-red-600 dark:text-red-400">
                -{ep.depth_pct.toFixed(2)}%
              </td>
              <td className="px-2 py-1">{ep.start_date}</td>
              <td className="px-2 py-1">{ep.trough_date}</td>
              <td className="px-2 py-1">{ep.recovery_date ?? "--"}</td>
              <td className="px-2 py-1 text-right">{ep.recovery_days}</td>
              <td className="px-2 py-1">
                {ep.recovered ? (
                  <span className="rounded bg-green-100 px-1.5 py-0.5 text-[11px] text-green-800 dark:bg-green-900 dark:text-green-200">
                    已修复
                  </span>
                ) : (
                  <span className="rounded bg-amber-100 px-1.5 py-0.5 text-[11px] text-amber-800 dark:bg-amber-900 dark:text-amber-200">
                    未修复
                  </span>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
