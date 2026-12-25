"use client";

import { useMemo, useState } from "react";
import {
  ApiError,
  compareStrategies,
  exportCompareStrategiesCsv,
  type BacktestStrategy,
  type CompareStrategiesResponse,
  type CompareStrategyRow,
  type SecuritySummary,
} from "@/lib/api";

function errText(err: unknown): string {
  return err instanceof ApiError ? `${err.code}: ${err.message}` : "unknown error";
}

function fmtPct(value: number | null | undefined, signed = false): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "--";
  const prefix = signed && value > 0 ? "+" : "";
  return `${prefix}${value.toFixed(2)}%`;
}

function fmtRatio(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "--";
  return value.toFixed(2);
}

type SortKey = "total_return_pct" | "annualized_return_pct" | "sharpe_ratio" | "max_drawdown_pct" | "win_rate_pct";

const SORT_COLUMNS: { key: SortKey; label: string; higherBetter: boolean }[] = [
  { key: "total_return_pct", label: "总收益", higherBetter: true },
  { key: "annualized_return_pct", label: "年化", higherBetter: true },
  { key: "sharpe_ratio", label: "夏普", higherBetter: true },
  { key: "max_drawdown_pct", label: "最大回撤", higherBetter: false },
  { key: "win_rate_pct", label: "胜率", higherBetter: true },
];

const STATELESS_APPROX = new Set(["turtle_breakout", "rsi_reversion"]);

/** Phase X / U07: one-click multi-strategy comparison on a single symbol. */
export default function StrategyComparePanel({
  securities,
  onPickStrategy,
}: {
  securities: SecuritySummary[];
  onPickStrategy?: (strategy: BacktestStrategy, securityId: number) => void;
}) {
  const initialSecurity = useMemo(
    () =>
      String(
        (securities.find((s) => s.security_type === "stock") ?? securities[0])?.security_id ?? "",
      ),
    [securities],
  );
  const [securityId, setSecurityId] = useState(initialSecurity);
  const [executionMode, setExecutionMode] = useState<
    "stateless_target_weight" | "stateful_event"
  >("stateless_target_weight");
  const [data, setData] = useState<CompareStrategiesResponse | null>(null);
  const [picked, setPicked] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [sortKey, setSortKey] = useState<SortKey>("sharpe_ratio");
  const [sortDesc, setSortDesc] = useState(true);
  const [expanded, setExpanded] = useState<string | null>(null);

  async function onRun() {
    if (!securityId) {
      setError("请选择标的");
      return;
    }
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const res = await compareStrategies({
        symbol: Number(securityId),
        execution_mode: executionMode,
      });
      setData(res);
      setPicked(null);
      setNotice(`已对比 ${res.rows.length} 个策略（${res.code ?? ""}）。仅历史模拟，不构成投资建议。`);
    } catch (err) {
      setError(errText(err));
    } finally {
      setBusy(false);
    }
  }

  async function onExport() {
    if (!securityId) return;
    setError(null);
    try {
      await exportCompareStrategiesCsv({
        symbol: Number(securityId),
        execution_mode: executionMode,
      });
      setNotice("对比 CSV 已导出（含 BOM 与公式注入防护）。");
    } catch (err) {
      setError(errText(err));
    }
  }

  const rows = useMemo<CompareStrategyRow[]>(() => {
    if (!data) return [];
    const copy = [...data.rows];
    copy.sort((a, b) => {
      const av = Number(a.metrics[sortKey] ?? 0);
      const bv = Number(b.metrics[sortKey] ?? 0);
      return sortDesc ? bv - av : av - bv;
    });
    return copy;
  }, [data, sortKey, sortDesc]);

  function toggleSort(key: SortKey) {
    if (key === sortKey) {
      setSortDesc((d) => !d);
    } else {
      setSortKey(key);
      const col = SORT_COLUMNS.find((c) => c.key === key);
      setSortDesc(col?.higherBetter ?? true);
    }
  }

  const inputClass =
    "w-full rounded border border-slate-300 px-2 py-1.5 text-sm dark:border-white/10 dark:bg-white/[0.04]";

  return (
    <section
      data-testid="strategy-compare-panel"
      className="mb-6 rounded-xl border border-slate-200 p-4 dark:border-white/10"
    >
      <h2 className="mb-1 text-lg font-medium">多策略横向对比</h2>
      <p className="mb-3 text-xs text-slate-500">
        一键在相同标的/区间/费用与 A 股规则下对比全部 5 个内置策略；全部为无状态目标仓位（T 收盘信号 / T+1 开盘成交），
        <span className="font-medium">turtle_breakout</span> 与 <span className="font-medium">rsi_reversion</span> 为无状态近似口径。
        仅历史模拟，不构成投资建议。
      </p>

      <div className="flex flex-wrap items-end gap-3">
        <label className="w-64 text-xs">
          <span className="mb-1 block text-slate-500">标的</span>
          <select
            data-testid="compare-security"
            value={securityId}
            onChange={(e) => setSecurityId(e.target.value)}
            className={inputClass}
          >
            <option value="">选择标的…</option>
            {securities.map((s) => (
              <option key={s.security_id} value={s.security_id}>
                {s.code} {s.name}
              </option>
            ))}
          </select>
        </label>
        <label className="w-48 text-xs">
          <span className="mb-1 block text-slate-500">执行口径</span>
          <select
            data-testid="compare-execution-mode"
            value={executionMode}
            onChange={(e) =>
              setExecutionMode(e.target.value as "stateless_target_weight" | "stateful_event")
            }
            className={inputClass}
          >
            <option value="stateless_target_weight">无状态目标仓位</option>
            <option value="stateful_event">严格状态机</option>
          </select>
        </label>
        <button
          type="button"
          data-testid="compare-strategies-run"
          onClick={() => void onRun()}
          disabled={busy}
          className="rounded bg-slate-900 px-3 py-1.5 text-sm text-white disabled:opacity-40 dark:bg-slate-100 dark:text-slate-900"
        >
          {busy ? "对比中…" : "一键对比全部策略"}
        </button>
        <button
          type="button"
          data-testid="compare-strategies-export"
          onClick={() => void onExport()}
          disabled={!securityId}
          className="rounded border border-slate-300 px-3 py-1.5 text-sm hover:bg-slate-100 disabled:opacity-40 dark:border-white/10 dark:hover:bg-white/[0.06]"
        >
          导出对比 CSV
        </button>
        {data?.best_sharpe_strategy && (
          <span
            data-testid="compare-best-badge"
            className="rounded-full border border-emerald-200 bg-emerald-50 px-2 py-0.5 text-[11px] text-emerald-700 dark:border-emerald-500/25 dark:bg-emerald-500/10 dark:text-emerald-300"
          >
            最优夏普：{data.best_sharpe_strategy}
          </span>
        )}
        {picked && (
          <span data-testid="compare-picked-notice" className="text-xs text-blue-600 dark:text-blue-400">
            已预填 {picked} 至主回测表单
          </span>
        )}
        {notice && (
          <span data-testid="compare-notice" className="text-xs text-emerald-600 dark:text-emerald-400">
            {notice}
          </span>
        )}
        {error && (
          <span data-testid="compare-error" className="text-xs text-red-600 dark:text-red-400">
            {error}
          </span>
        )}
      </div>

      {data && rows.length > 0 && (
        <div className="mt-4 overflow-x-auto rounded-lg border border-slate-200 dark:border-white/10">
          <table data-testid="compare-table" className="w-full text-xs">
            <thead className="text-slate-500">
              <tr>
                <th className="px-2 py-1 text-left">策略</th>
                {SORT_COLUMNS.map((c) => (
                  <th key={c.key} className="px-2 py-1 text-right">
                    <button
                      type="button"
                      data-testid={`compare-sort-${c.key}`}
                      onClick={() => toggleSort(c.key)}
                      className="hover:underline"
                    >
                      {c.label}
                      {sortKey === c.key ? (sortDesc ? " ↓" : " ↑") : ""}
                    </button>
                  </th>
                ))}
                <th className="px-2 py-1 text-right">交易次数</th>
                <th className="px-2 py-1 text-left">状态</th>
                <th className="px-2 py-1 text-left">口径</th>
                <th className="px-2 py-1 text-right">回填</th>
              </tr>
            </thead>
            <tbody className="tabular-nums">
              {rows.map((row) => {
                const m = row.metrics;
                const insufficient = row.status === "insufficient_data";
                const bestSharpe = data.best_sharpe_strategy ?? data.best_sharpe;
                const lowestDd = data.lowest_drawdown_strategy ?? data.lowest_drawdown;
                const isBestSharpe = !insufficient && bestSharpe === row.strategy;
                const isLowestDd = !insufficient && lowestDd === row.strategy;
                const pick = () => {
                  if (!securityId) return;
                  setPicked(row.strategy);
                  onPickStrategy?.(row.strategy, Number(securityId));
                };
                return (
                  <tr
                    key={row.strategy}
                    data-testid={`compare-row-${row.strategy}`}
                    className="border-t border-slate-100 dark:border-white/5"
                  >
                    <td className="px-2 py-1">
                      <span className="font-medium">{row.label}</span>{" "}
                      <span className="text-slate-500">{row.strategy}</span>
                    </td>
                    <td className="px-2 py-1 text-right">{insufficient ? "--" : fmtPct(m.total_return_pct, true)}</td>
                    <td className="px-2 py-1 text-right">{insufficient ? "--" : fmtPct(m.annualized_return_pct, true)}</td>
                    <td
                      className={`px-2 py-1 text-right ${
                        isBestSharpe ? "font-semibold text-emerald-600 dark:text-emerald-400" : ""
                      }`}
                    >
                      {insufficient ? "--" : fmtRatio(m.sharpe_ratio)}
                      {isBestSharpe ? " ★" : ""}
                    </td>
                    <td
                      className={`px-2 py-1 text-right ${
                        isLowestDd ? "font-semibold text-emerald-600 dark:text-emerald-400" : ""
                      }`}
                    >
                      {insufficient ? "--" : fmtPct(m.max_drawdown_pct)}
                      {isLowestDd ? " ★" : ""}
                    </td>
                    <td className="px-2 py-1 text-right">{insufficient ? "--" : fmtPct(m.win_rate_pct)}</td>
                    <td className="px-2 py-1 text-right">{insufficient ? "--" : m.trade_count}</td>
                    <td className="px-2 py-1">
                      <span
                        data-testid={`compare-status-${row.strategy}`}
                        className={`rounded px-1.5 py-0.5 text-[10px] ${
                          insufficient
                            ? "bg-amber-50 text-amber-700 dark:bg-amber-500/10 dark:text-amber-300"
                            : "bg-emerald-50 text-emerald-700 dark:bg-emerald-500/10 dark:text-emerald-300"
                        }`}
                      >
                        {insufficient ? "数据不足" : "已回测"}
                      </span>
                    </td>
                    <td className="px-2 py-1">
                      {STATELESS_APPROX.has(row.strategy) ? (
                        <button
                          type="button"
                          data-testid={`caveat-badge-${row.strategy}`}
                          onClick={() =>
                            setExpanded((cur) => (cur === row.strategy ? null : row.strategy))
                          }
                          title={row.caveat}
                          className="rounded bg-amber-100 px-1.5 py-0.5 text-[11px] font-medium text-amber-800 dark:bg-amber-900 dark:text-amber-200"
                        >
                          无状态近似
                        </button>
                      ) : (
                        <span className="text-[11px] text-slate-500">
                          {executionMode === "stateful_event" ? "严格状态机" : "无状态目标仓位"}
                        </span>
                      )}
                    </td>
                    <td className="px-2 py-1 text-right">
                      <button
                        type="button"
                        data-testid={`compare-pick-${row.strategy}`}
                        onClick={pick}
                        className="rounded border border-slate-300 px-2 py-0.5 text-[11px] hover:bg-slate-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500 dark:border-white/10 dark:hover:bg-white/[0.06]"
                      >
                        预填回测
                      </button>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}

      {expanded && data && (
        <p
          data-testid="caveat-detail"
          className="mt-2 rounded border border-amber-200 bg-amber-50 p-2 text-xs text-amber-800 dark:border-amber-900 dark:bg-amber-950 dark:text-amber-200"
        >
          {data.rows.find((r) => r.strategy === expanded)?.caveat}
        </p>
      )}

      {data?.notice && <p className="mt-2 text-[11px] text-slate-500">{data.notice}</p>}
    </section>
  );
}

