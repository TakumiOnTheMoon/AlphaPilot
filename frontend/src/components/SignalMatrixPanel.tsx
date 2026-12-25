"use client";

import { useCallback, useEffect, useState } from "react";
import {
  ApiError,
  exportSignalMatrixCsv,
  fetchSecurities,
  fetchSignalMatrix,
  type SecuritySummary,
  type SignalMatrixPayload,
  type SignalMatrixResponse,
} from "@/lib/api";

const STRATEGY_COLUMNS = [
  { key: "MA_CROSS", label: "双均线" },
  { key: "MOMENTUM", label: "动量" },
  { key: "bollinger_reversion", label: "布林" },
  { key: "turtle_breakout", label: "海龟" },
  { key: "rsi_reversion", label: "RSI" },
];

const STATUS_STYLES: Record<string, string> = {
  long: "bg-emerald-100 text-emerald-700 dark:bg-emerald-500/15 dark:text-emerald-300",
  flat: "bg-slate-100 text-slate-500 dark:bg-white/[0.06] dark:text-slate-400",
  insufficient_data: "bg-amber-50 text-amber-600 dark:bg-amber-500/10 dark:text-amber-300",
};

const STATUS_LABELS: Record<string, string> = {
  long: "多头",
  flat: "空仓",
  insufficient_data: "—",
};

function errText(err: unknown): string {
  return err instanceof ApiError ? `${err.code}: ${err.message}` : "unknown error";
}

/** U07: multi-symbol 5-strategy signal matrix with resonance ranking and CSV export. */
export default function SignalMatrixPanel({ securities }: { securities?: SecuritySummary[] }) {
  const [list, setList] = useState<SecuritySummary[]>(securities ?? []);
  const [selected, setSelected] = useState<number[]>([]);
  const [tag, setTag] = useState("");
  const [mode, setMode] = useState<"stateless" | "stateful_event">("stateless");
  const [data, setData] = useState<SignalMatrixResponse | null>(null);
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
        : list
            .filter((s) => s.security_type === "stock")
            .slice(0, 8)
            .map((s) => s.security_id),
    );
  }, [list]);

  const payload = (): SignalMatrixPayload => ({
    symbols: tag.trim() ? undefined : selected,
    tag: tag.trim() || undefined,
    execution_mode: mode,
  });

  const run = useCallback(async () => {
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const res = await fetchSignalMatrix(payload());
      setData(res);
      setNotice(`已计算 ${res.total_symbols} 只标的 · 多头共振合计 ${res.total_long} 项。`);
    } catch (err) {
      setError(errText(err));
    } finally {
      setBusy(false);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selected, tag, mode]);

  useEffect(() => {
    if (list.length > 0 && selected.length > 0) void run();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [list.length, selected.length, mode]);

  function toggleSymbol(id: number) {
    setSelected((prev) =>
      prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id].slice(0, 30),
    );
  }

  async function onExport() {
    setExportBusy(true);
    setError(null);
    try {
      await exportSignalMatrixCsv(payload());
      setNotice("矩阵 CSV 已导出。");
    } catch (err) {
      setError(errText(err));
    } finally {
      setExportBusy(false);
    }
  }


  return (
    <section
      data-testid="signal-matrix-panel"
      className="mb-4 rounded-xl border border-slate-200 p-3 dark:border-white/10"
    >
      <div className="mb-2 flex flex-wrap items-center gap-2">
        <h2 className="text-sm font-medium">多标的 5 策略信号矩阵</h2>
        <select
          data-testid="signal-matrix-mode"
          aria-label="信号口径"
          value={mode}
          onChange={(e) => setMode(e.target.value as "stateless" | "stateful_event")}
          className="rounded border border-slate-300 px-2 py-1 text-xs dark:border-white/10 dark:bg-white/[0.04]"
        >
          <option value="stateless">stateless</option>
          <option value="stateful_event">stateful_event</option>
        </select>
        <input
          data-testid="signal-matrix-tag"
          aria-label="自选标签筛选"
          value={tag}
          onChange={(e) => setTag(e.target.value)}
          placeholder="自选标签（可选）"
          className="w-36 rounded border border-slate-300 px-2 py-1 text-xs dark:border-white/10 dark:bg-white/[0.04]"
        />
        <button
          type="button"
          data-testid="signal-matrix-run"
          onClick={() => void run()}
          disabled={busy}
          className="ml-auto rounded bg-slate-900 px-3 py-1 text-xs text-white disabled:opacity-40 dark:bg-slate-100 dark:text-slate-900"
        >
          {busy ? "计算中…" : "计算矩阵"}
        </button>
        <button
          type="button"
          data-testid="signal-matrix-export"
          onClick={() => void onExport()}
          disabled={exportBusy}
          className="rounded border border-slate-300 px-3 py-1 text-xs hover:bg-slate-100 disabled:opacity-40 dark:border-white/10 dark:hover:bg-white/[0.06]"
        >
          {exportBusy ? "导出中…" : "导出矩阵 CSV"}
        </button>
      </div>

      {list.length > 0 && (
        <div data-testid="signal-matrix-chips" className="mb-2 flex flex-wrap gap-1">
          {list.slice(0, 20).map((s) => (
            <button
              key={s.security_id}
              type="button"
              data-testid={`signal-matrix-chip-${s.security_id}`}
              aria-pressed={selected.includes(s.security_id)}
              onClick={() => toggleSymbol(s.security_id)}
              className={`rounded-full border px-2 py-0.5 text-[11px] transition-colors ${
                selected.includes(s.security_id)
                  ? "border-blue-400 bg-blue-50 text-blue-700 dark:border-blue-500/40 dark:bg-blue-500/10 dark:text-blue-300"
                  : "border-slate-200 text-slate-500 dark:border-white/10 dark:text-slate-400"
              }`}
            >
              {s.code} {s.name}
            </button>
          ))}
        </div>
      )}

      {error && <p className="mb-2 text-xs text-red-600 dark:text-red-400">{error}</p>}
      {notice && (
        <p data-testid="signal-matrix-notice" className="mb-2 text-xs text-emerald-600 dark:text-emerald-400">
          {notice}
        </p>
      )}

      {data && Array.isArray(data.items) && data.items.length > 0 ? (
        <div className="overflow-x-auto rounded-lg border border-slate-200 dark:border-white/10">
          <table data-testid="signal-matrix-table" className="w-full text-xs tabular-nums">
            <thead className="text-slate-500">
              <tr>
                <th className="px-2 py-1 text-left whitespace-nowrap">标的</th>
                <th className="px-2 py-1 text-right whitespace-nowrap">多头共振</th>
                {STRATEGY_COLUMNS.map((c) => (
                  <th key={c.key} className="px-2 py-1 text-center whitespace-nowrap">
                    {c.label}
                  </th>
                ))}
                <th className="px-2 py-1 text-left whitespace-nowrap">截至</th>
              </tr>
            </thead>
            <tbody>
              {data.items.map((row) => {
                const statusByStrategy = new Map<string, string>(
                  row.signals.map((s) => [s.strategy, s.status]),
                );
                return (
                  <tr key={row.symbol} className="border-t border-slate-100 dark:border-white/5">
                    <td className="px-2 py-1 whitespace-nowrap">
                      {row.code ?? row.symbol} {row.name ?? ""}
                    </td>
                    <td
                      data-testid={`signal-matrix-resonance-${row.symbol}`}
                      className={`px-2 py-1 text-right font-semibold ${
                        row.long_count >= 3
                          ? "text-emerald-600 dark:text-emerald-400"
                          : "text-slate-600 dark:text-slate-300"
                      }`}
                    >
                      {row.long_count}/5
                    </td>
                    {STRATEGY_COLUMNS.map((c) => {
                      const status = statusByStrategy.get(c.key) ?? "insufficient_data";
                      return (
                        <td key={c.key} className="px-2 py-1 text-center">
                          <span
                            className={`inline-block rounded px-1.5 py-0.5 text-[10px] ${
                              STATUS_STYLES[status] ?? STATUS_STYLES.flat
                            }`}
                          >
                            {STATUS_LABELS[status] ?? status}
                          </span>
                        </td>
                      );
                    })}
                    <td className="px-2 py-1 whitespace-nowrap text-slate-500">
                      {row.as_of_date ?? "—"}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      ) : (
        <p data-testid="signal-matrix-empty" className="text-xs text-slate-500">
          暂无矩阵数据，请勾选标的后计算。
        </p>
      )}
      <p className="mt-2 text-[11px] text-slate-500">默认参数研究速览 · 不构成买卖建议</p>
    </section>
  );
}

