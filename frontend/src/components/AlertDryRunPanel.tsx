"use client";

import { useState } from "react";
import { ApiError, runAlertDryRun, type AlertDryRunResponse } from "@/lib/api";

function errText(err: unknown): string {
  return err instanceof ApiError ? `${err.code}: ${err.message}` : "unknown error";
}

/** F04: read-only alert dry-run preview (never sends notifications). */
export default function AlertDryRunPanel() {
  const [tag, setTag] = useState("");
  const [data, setData] = useState<AlertDryRunResponse | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function onRun() {
    setBusy(true);
    setError(null);
    try {
      const res = await runAlertDryRun({
        tag: tag.trim() || undefined,
      });
      setData(res);
    } catch (err) {
      setError(errText(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section
      data-testid="alert-dry-run-panel"
      className="mb-4 rounded-xl border border-slate-200 p-3 dark:border-white/10"
    >
      <div className="mb-2 flex flex-wrap items-center gap-2">
        <h2 className="text-sm font-medium">告警 Dry-Run 预览</h2>
        <span className="text-[11px] text-slate-500">只读 · 不发通知 / 不改冷却</span>
        <input
          data-testid="dry-run-tag"
          aria-label="Dry-Run 标签筛选"
          value={tag}
          onChange={(e) => setTag(e.target.value)}
          placeholder="自选标签（可选）"
          className="w-36 rounded border border-slate-300 px-2 py-1 text-xs focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500 dark:border-white/10 dark:bg-white/[0.04]"
        />
        <button
          type="button"
          data-testid="dry-run-preview"
          aria-label="运行告警 Dry-Run 预览"
          onClick={() => void onRun()}
          disabled={busy}
          className="ml-auto rounded bg-slate-900 px-3 py-1 text-xs text-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500 disabled:opacity-40 dark:bg-slate-100 dark:text-slate-900"
        >
          {busy ? "预览中…" : "预览命中规则"}
        </button>
      </div>

      {error && (
        <p data-testid="dry-run-error" className="mb-2 text-xs text-red-600 dark:text-red-400">
          {error}
        </p>
      )}
      {data && (
        <>
          <p data-testid="dry-run-summary" className="mb-2 text-xs text-slate-500 tabular-nums">
            扫描 {data.scanned_symbols} 只标的 / {data.rules_scanned} 条规则 · 预计触发 {data.would_trigger} 条 · 冷却中 {data.cooling_down} 条
          </p>
          {data.items.length === 0 ? (
            <p data-testid="dry-run-empty" className="text-xs text-slate-500">
              当前无预计命中的告警规则。
            </p>
          ) : (
            <div className="overflow-x-auto rounded-lg border border-slate-200 dark:border-white/10">
              <table data-testid="dry-run-table" className="w-full text-xs tabular-nums">
                <thead className="text-slate-500">
                  <tr>
                    <th className="px-2 py-1 text-left whitespace-nowrap">标的</th>
                    <th className="px-2 py-1 text-left whitespace-nowrap">规则</th>
                    <th className="px-2 py-1 text-right whitespace-nowrap">当前价</th>
                    <th className="px-2 py-1 text-left">模拟消息</th>
                  </tr>
                </thead>
                <tbody>
                  {data.items.map((it) => (
                    <tr key={`${it.rule_id}-${it.security_id}`} className="border-t border-slate-100 dark:border-white/5">
                      <td className="px-2 py-1 whitespace-nowrap">
                        {it.code ?? it.security_id ?? "-"} {it.name ?? ""}
                      </td>
                      <td className="px-2 py-1 whitespace-nowrap">{it.rule_name}</td>
                      <td className="px-2 py-1 text-right">
                        {it.current_price === null ? "—" : it.current_price.toFixed(2)}
                      </td>
                      <td className="px-2 py-1">{it.message}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </>
      )}
    </section>
  );
}
