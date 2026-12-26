"use client";

import { useCallback, useEffect, useState } from "react";
import {
  ApiError,
  exportCorrelationMatrixCsv,
  fetchCorrelationMatrix,
  fetchSecurities,
  type CorrelationMatrixResponse,
  type SecuritySummary,
} from "@/lib/api";

const LOOKBACK_OPTIONS = [60, 120, 250] as const;

function errText(err: unknown): string {
  return err instanceof ApiError ? `${err.code}: ${err.message}` : "unknown error";
}

function fmt(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "—";
  return value.toFixed(2);
}

/** Low-saturation semantic heatmap: rose for +1, neutral grey for 0, teal-blue for -1. */
function heatStyle(value: number | null): string {
  if (value === null || !Number.isFinite(value)) {
    return "bg-slate-50 text-slate-400 dark:bg-white/[0.03]";
  }
  const abs = Math.abs(value);
  if (value >= 0.01) {
    const bg = abs >= 0.7 ? "bg-rose-500/20" : abs >= 0.3 ? "bg-rose-500/10" : "bg-rose-500/5";
    return `${bg} text-rose-900 dark:text-rose-200`;
  }
  if (value <= -0.01) {
    const bg = abs >= 0.7 ? "bg-teal-500/20" : abs >= 0.3 ? "bg-teal-500/10" : "bg-teal-500/5";
    return `${bg} text-teal-900 dark:text-teal-200`;
  }
  return "bg-slate-100 text-slate-600 dark:bg-white/[0.05] dark:text-slate-300";
}

/** U08: multi-symbol Pearson correlation heatmap panel on /diagnostics. */
export default function CorrelationMatrixPanel({ securities }: { securities?: SecuritySummary[] }) {
  const [list, setList] = useState<SecuritySummary[]>(securities ?? []);
  const [selected, setSelected] = useState<number[]>([]);
  const [lookback, setLookback] = useState<number>(120);
  const [data, setData] = useState<CorrelationMatrixResponse | null>(null);
  const [busy, setBusy] = useState(false);
  const [exportBusy, setExportBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  useEffect(() => {
    if (securities && securities.length > 0) return;
    fetchSecurities({ limit: 30 })
      .then((res) => setList(Array.isArray(res.items) ? res.items : []))
      .catch(() => undefined);
  }, [securities]);

  useEffect(() => {
    if (securities && securities.length > 0) setList(securities);
  }, [securities]);

  useEffect(() => {
    setSelected((prev) =>
      prev.length > 0
        ? prev
        : list.slice(0, 5).map((s) => s.security_id),
    );
  }, [list]);

  const payload = () => ({ symbols: selected, lookback_days: lookback });

  const run = useCallback(async () => {
    if (selected.length < 2) return;
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const res = await fetchCorrelationMatrix(payload());
      setData(res);
      setNotice(`已计算 ${res.symbols.length} 只标的 · 共同交易日 ${res.overlap_days} 天。`);
    } catch (err) {
      setError(errText(err));
    } finally {
      setBusy(false);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selected, lookback]);

  useEffect(() => {
    if (selected.length >= 2) void run();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selected.length, lookback]);

  function toggleSymbol(id: number) {
    setSelected((prev) =>
      prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id].slice(0, 20),
    );
  }

  async function onExport() {
    if (selected.length < 2) return;
    setExportBusy(true);
    setError(null);
    try {
      await exportCorrelationMatrixCsv(payload());
      setNotice("相关性矩阵 CSV 已导出。");
    } catch (err) {
      setError(errText(err));
    } finally {
      setExportBusy(false);
    }
  }


  return (
    <section
      data-testid="correlation-matrix-panel"
      className="mb-4 rounded-xl border border-slate-200 p-3 dark:border-white/10"
    >
      <div className="mb-2 flex flex-wrap items-center gap-2">
        <h2 className="text-sm font-medium">多标的收益相关性矩阵</h2>
        <div className="flex items-center gap-1" data-testid="correlation-lookback-toggle">
          {LOOKBACK_OPTIONS.map((days) => (
            <button
              key={days}
              type="button"
              data-testid={`correlation-lookback-${days}`}
              onClick={() => setLookback(days)}
              className={`rounded-full border px-2 py-0.5 text-[11px] ${
                lookback === days
                  ? "border-blue-400 bg-blue-50 text-blue-700 dark:border-blue-500/40 dark:bg-blue-500/10 dark:text-blue-300"
                  : "border-slate-200 text-slate-500 dark:border-white/10"
              }`}
            >
              {days}天
            </button>
          ))}
        </div>
        <button
          type="button"
          data-testid="correlation-run"
          onClick={() => void run()}
          disabled={busy || selected.length < 2}
          className="ml-auto rounded bg-slate-900 px-3 py-1 text-xs text-white disabled:opacity-40 dark:bg-slate-100 dark:text-slate-900"
        >
          {busy ? "计算中…" : "计算矩阵"}
        </button>
        <button
          type="button"
          data-testid="correlation-export"
          onClick={() => void onExport()}
          disabled={exportBusy || selected.length < 2}
          className="rounded border border-slate-300 px-3 py-1 text-xs hover:bg-slate-100 disabled:opacity-40 dark:border-white/10 dark:hover:bg-white/[0.06]"
        >
          {exportBusy ? "导出中…" : "导出矩阵 CSV"}
        </button>
      </div>

      {list.length > 0 && (
        <div data-testid="correlation-chips" className="mb-2 flex flex-wrap gap-1">
          {list.slice(0, 20).map((s) => (
            <button
              key={s.security_id}
              type="button"
              data-testid={`correlation-chip-${s.security_id}`}
              aria-pressed={selected.includes(s.security_id)}
              onClick={() => toggleSymbol(s.security_id)}
              className={`rounded-full border px-2 py-0.5 text-[11px] ${
                selected.includes(s.security_id)
                  ? "border-blue-400 bg-blue-50 text-blue-700 dark:border-blue-500/40 dark:bg-blue-500/10 dark:text-blue-300"
                  : "border-slate-200 text-slate-500 dark:border-white/10"
              }`}
            >
              {s.code} {s.name}
            </button>
          ))}
        </div>
      )}

      {error && <p className="mb-2 text-xs text-red-600 dark:text-red-400">{error}</p>}
      {notice && (
        <p data-testid="correlation-notice" className="mb-2 text-xs text-emerald-600 dark:text-emerald-400">
          {notice}
        </p>
      )}

      {data && data.summary && (
        <div data-testid="correlation-summary" className="mb-2 flex flex-wrap gap-2 text-[11px]">
          <span className="rounded border border-slate-200 px-2 py-0.5 tabular-nums dark:border-white/10">
            平均相关 {fmt(data.summary.avg_pairwise_corr)}
          </span>
          <span className="rounded border border-rose-200 px-2 py-0.5 tabular-nums text-rose-700 dark:border-rose-500/25 dark:text-rose-300">
            最高正相关 {data.summary.max_pair ? `${data.summary.max_pair.a}/${data.summary.max_pair.b} ${fmt(data.summary.max_pair.correlation)}` : "—"}
          </span>
          <span className="rounded border border-teal-200 px-2 py-0.5 tabular-nums text-teal-700 dark:border-teal-500/25 dark:text-teal-300">
            最低相关 {data.summary.min_pair ? `${data.summary.min_pair.a}/${data.summary.min_pair.b} ${fmt(data.summary.min_pair.correlation)}` : "—"}
          </span>
        </div>
      )}


      {data && Array.isArray(data.matrix) && data.matrix.length > 0 ? (
        <div className="overflow-x-auto rounded-lg border border-slate-200 dark:border-white/10">
          <table data-testid="correlation-table" className="w-full text-xs tabular-nums">
            <thead className="text-slate-500">
              <tr>
                <th className="px-2 py-1 text-left whitespace-nowrap">标的</th>
                {data.symbols.map((sym) => (
                  <th key={sym} className="px-2 py-1 text-right whitespace-nowrap">
                    {sym}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {data.matrix.map((row, i) => (
                <tr key={data.symbols[i]} className="border-t border-slate-100 dark:border-white/5">
                  <td className="px-2 py-1 whitespace-nowrap font-medium">{data.symbols[i]}</td>
                  {row.map((value, j) => (
                    <td key={`${i}-${j}`} className="px-1 py-1 text-right">
                      <span
                        data-testid={`correlation-cell-${i}-${j}`}
                        className={`inline-block min-w-[3.5rem] rounded px-1.5 py-0.5 text-right ${heatStyle(value)}`}
                      >
                        {fmt(value)}
                      </span>
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <p data-testid="correlation-empty" className="text-xs text-slate-500">
          请至少勾选 2 只标的后计算相关性矩阵。
        </p>
      )}
      <p className="mt-2 text-[11px] text-slate-500">Pearson 日收益率相关 · 重叠不足 20 日显示 — · 不构成投资建议</p>
    </section>
  );
}

