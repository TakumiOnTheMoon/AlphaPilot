"use client";

import { useState } from "react";
import type { ReconciliationReport } from "@/lib/api";
import { formatMoney, pnlColorClass } from "@/lib/format";

function triggerDownload(filename: string, content: string, type: string) {
  const blob = new Blob([content], { type });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

/** Build a CSV of the reconciliation summary + positions (pure, testable). */
export function buildReconciliationCsv(report: ReconciliationReport): string {
  const rows: string[][] = [
    ["section", "key", "value"],
    ["summary", "as_of", report.as_of ?? ""],
    ["summary", "period_start", report.period_start ?? ""],
    ["summary", "period_end", report.period_end ?? ""],
    ["summary", "is_balanced", String(report.is_balanced)],
    ["summary", "difference", String(report.difference)],
    ["summary", "tolerance", String(report.tolerance)],
    ["summary", "left_side", String(report.left_side)],
    ["summary", "right_side", String(report.right_side)],
    ["summary", "cash", String(report.cash)],
    ["summary", "total_market_value", String(report.total_market_value)],
    ["summary", "total_cost", String(report.total_cost)],
    ["summary", "realized_pnl", String(report.realized_pnl)],
    [
      "summary",
      "unrealized_pnl",
      report.unrealized_pnl === null ? "" : String(report.unrealized_pnl),
    ],
    ["summary", "dividends", String(report.dividends)],
    ["summary", "fees", String(report.fees)],
    ["summary", "transaction_count", String(report.transaction_count)],
    [],
    [
      "position",
      "code",
      "name",
      "quantity",
      "avg_cost",
      "total_cost",
      "latest_close",
      "market_value",
      "unrealized_pnl",
    ],
  ];
  for (const p of report.positions) {
    rows.push([
      "position",
      p.code,
      p.name,
      String(p.quantity),
      String(p.avg_cost),
      String(p.total_cost),
      p.latest_close === null ? "" : String(p.latest_close),
      p.market_value === null ? "" : String(p.market_value),
      p.unrealized_pnl === null ? "" : String(p.unrealized_pnl),
    ]);
  }
  const esc = (v: string) => (/[",\n]/.test(v) ? `"${v.replace(/"/g, '""')}"` : v);
  return "\ufeff" + rows.map((r) => r.map(esc).join(",")).join("\n");
}

function Row({
  label,
  value,
  testId,
  valueClass,
}: {
  label: string;
  value: string;
  testId?: string;
  valueClass?: string;
}) {
  return (
    <div className="flex items-center justify-between border-b border-slate-100 py-1.5 text-xs last:border-0 dark:border-white/[0.06]">
      <span className="text-slate-600 dark:text-slate-300">{label}</span>
      <span data-testid={testId} className={`font-semibold tabular-nums ${valueClass ?? ""}`}>
        {value}
      </span>
    </div>
  );
}


/** Phase P: ledger reconciliation card with balance badge and JSON/CSV export. */
export default function ReconciliationCard({ report }: { report: ReconciliationReport }) {
  const [expanded, setExpanded] = useState(false);

  function onExportJson() {
    triggerDownload(
      `reconciliation-${report.as_of ?? "latest"}.json`,
      JSON.stringify(report, null, 2),
      "application/json",
    );
  }

  function onExportCsv() {
    triggerDownload(
      `reconciliation-${report.as_of ?? "latest"}.csv`,
      buildReconciliationCsv(report),
      "text/csv;charset=utf-8",
    );
  }

  return (
    <section
      data-testid="reconciliation-card"
      className="mb-6 rounded-xl border border-slate-200 p-4 dark:border-white/10"
    >
      <div className="mb-2 flex flex-wrap items-center gap-2">
        <h2 className="text-base font-medium">账本对账</h2>
        {report.is_balanced ? (
          <span
            data-testid="recon-badge"
            className="rounded bg-emerald-100 px-2 py-0.5 text-xs text-emerald-800 dark:bg-emerald-900 dark:text-emerald-200"
          >
            ✅ 已平账
          </span>
        ) : (
          <span
            data-testid="recon-badge"
            className="rounded bg-amber-100 px-2 py-0.5 text-xs text-amber-800 dark:bg-amber-900 dark:text-amber-200"
          >
            ⚠️ 存在差额
          </span>
        )}
        <span data-testid="recon-difference" className="text-xs text-slate-500">
          差额 {report.difference.toFixed(2)}（容差 {report.tolerance.toFixed(2)}）
        </span>
        <div className="ml-auto flex flex-wrap items-center gap-1">
          <button
            type="button"
            data-testid="recon-export-csv"
            onClick={onExportCsv}
            className="rounded border border-slate-300 px-2 py-1 text-xs hover:bg-slate-100 dark:border-white/10 dark:hover:bg-white/[0.06]"
          >
            导出 CSV
          </button>
          <button
            type="button"
            data-testid="recon-export-json"
            onClick={onExportJson}
            className="rounded border border-slate-300 px-2 py-1 text-xs hover:bg-slate-100 dark:border-white/10 dark:hover:bg-white/[0.06]"
          >
            导出 JSON
          </button>
          <button
            type="button"
            data-testid="recon-toggle"
            onClick={() => setExpanded((v) => !v)}
            className="rounded border border-slate-300 px-2 py-1 text-xs hover:bg-slate-100 dark:border-white/10 dark:hover:bg-white/[0.06]"
          >
            {expanded ? "收起明细" : "展开明细"}
          </button>
        </div>
      </div>

      <div className="mb-2 grid grid-cols-1 gap-x-6 sm:grid-cols-2">
        <div>
          <Row
            label="恒等式左侧（已实现 + 分红 + 未实现）"
            value={formatMoney(report.left_side, true)}
            testId="recon-left"
          />
          <Row
            label="已实现盈亏"
            value={formatMoney(report.realized_pnl, true)}
            valueClass={pnlColorClass(report.realized_pnl)}
            testId="recon-realized"
          />
          <Row
            label="未实现盈亏"
            value={report.unrealized_pnl === null ? "--" : formatMoney(report.unrealized_pnl, true)}
            valueClass={pnlColorClass(report.unrealized_pnl)}
            testId="recon-unrealized"
          />
          <Row label="分红" value={formatMoney(report.dividends, true)} testId="recon-dividends" />
          <Row label="费用（已含于成本法）" value={formatMoney(report.fees)} testId="recon-fees" />
        </div>
        <div>
          <Row
            label="恒等式右侧（现金 + 持仓市值）"
            value={formatMoney(report.right_side, true)}
            testId="recon-right"
          />
          <Row label="现金 (cash_flow)" value={formatMoney(report.cash, true)} testId="recon-cash" />
          <Row label="持仓市值" value={formatMoney(report.total_market_value)} testId="recon-mv" />
          <Row label="持仓成本" value={formatMoney(report.total_cost)} testId="recon-cost" />
          <Row label="交易笔数" value={String(report.transaction_count)} testId="recon-tx-count" />
        </div>
      </div>
      {report.unvalued_positions.length > 0 && (
        <p data-testid="recon-unvalued" className="mb-2 text-xs text-amber-700 dark:text-amber-400">
          未估值持仓（按成本计入）：{report.unvalued_positions.join("、")}
        </p>
      )}

      {expanded && (
        <div
          data-testid="recon-positions"
          className="overflow-x-auto rounded border border-slate-200 dark:border-white/10"
        >
          <table className="w-full text-xs tabular-nums">
            <thead className="bg-slate-50 text-left text-slate-500 dark:bg-white/[0.04]">
              <tr>
                <th className="px-2 py-1">代码</th>
                <th className="px-2 py-1">名称</th>
                <th className="px-2 py-1 text-right">数量</th>
                <th className="px-2 py-1 text-right">成本价</th>
                <th className="px-2 py-1 text-right">总成本</th>
                <th className="px-2 py-1 text-right">最新价</th>
                <th className="px-2 py-1 text-right">市值</th>
                <th className="px-2 py-1 text-right">未实现</th>
              </tr>
            </thead>
            <tbody>
              {report.positions.map((p) => (
                <tr
                  key={p.security_id}
                  data-testid={`recon-pos-${p.security_id}`}
                  className="border-t border-slate-100 dark:border-white/[0.06]"
                >
                  <td className="px-2 py-1">{p.code}</td>
                  <td className="px-2 py-1">{p.name}</td>
                  <td className="px-2 py-1 text-right">{p.quantity}</td>
                  <td className="px-2 py-1 text-right">{p.avg_cost.toFixed(2)}</td>
                  <td className="px-2 py-1 text-right">{formatMoney(p.total_cost)}</td>
                  <td className="px-2 py-1 text-right">
                    {p.latest_close === null ? "--" : p.latest_close.toFixed(2)}
                  </td>
                  <td className="px-2 py-1 text-right">
                    {p.market_value === null ? "--" : formatMoney(p.market_value)}
                  </td>
                  <td className={`px-2 py-1 text-right ${pnlColorClass(p.unrealized_pnl)}`}>
                    {p.unrealized_pnl === null ? "--" : formatMoney(p.unrealized_pnl, true)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <p className="mt-2 text-xs text-slate-500">{report.note}</p>
    </section>
  );
}
