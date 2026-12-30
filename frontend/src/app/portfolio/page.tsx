"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import PeriodicReportCard from "@/components/PeriodicReportCard";
import PortfolioStudioPanel from "@/components/PortfolioStudioPanel";
import AccountSwitcher, { type AccountScope } from "@/components/AccountSwitcher";
import { EmptyState, ErrorState, LoadingState, QualityBadge } from "@/components/StateViews";
import AttributionCard from "@/components/AttributionCard";
import AuthRequiredNotice from "@/components/AuthRequiredNotice";
import BenchmarkCompareCard from "@/components/BenchmarkCompareCard";
import BoardWeightChart from "@/components/BoardWeightChart";
import CorrelationCard from "@/components/CorrelationCard";
import CsvImportPanel from "@/components/CsvImportPanel";
import DonutSpotlight from "@/components/DonutSpotlight";
import IndustryWeightChart from "@/components/IndustryWeightChart";
import JournalStatsCard from "@/components/JournalStatsCard";
import PortfolioRiskCard from "@/components/PortfolioRiskCard";
import ReconciliationCard from "@/components/ReconciliationCard";
import TradeReviewPanel from "@/components/TradeReviewPanel";
import {
  ApiError,
  createLedgerTransaction,
  createPortfolioAccount,
  exportLedgerCsv,
  fetchAuthMe,
  fetchJournalStats,
  fetchLedgerTransactions,
  fetchPortfolioAccounts,
  fetchPortfolioAttribution,
  fetchPortfolioCorrelation,
  fetchPortfolioPositions,
  fetchPortfolioRiskReport,
  fetchPortfolioSummary,
  fetchReconciliationReport,
  fetchSecurities,
  reverseLedgerTransaction,
  type Account,
  type AuthMe,
  type JournalRange,
  type JournalStatsResponse,
  type LedgerTransaction,
  type PortfolioAccountSummary,
  type PortfolioAttributionResponse,
  type PortfolioPositionsResponse,
  type PortfolioRiskReport,
  type PortfolioSummaryResponse,
  type ReconciliationReport,
  type SecuritySummary,
  type TransactionType,
} from "@/lib/api";
import {
  formatDateTime,
  formatMoney,
  formatPercent,
  formatPrice,
  formatQuantity,
  pnlColorClass,
} from "@/lib/format";
import {
  ENTRY_TYPES,
  TX_TYPE_LABELS,
  buildTransactionPayload,
  validateTransactionForm,
  type FormErrors,
  type TransactionFormValues,
} from "@/lib/ledger-form";

type LoadState = "loading" | "ok" | "error";

function emptyForm(accountId: number): TransactionFormValues {
  return {
    account_id: accountId,
    tx_type: "BUY",
    security_id: "",
    quantity: "",
    price: "",
    fee: "",
    tax: "",
    other_fee: "",
    business_time: new Date().toISOString().slice(0, 16),
    note: "",
    reason: "",
  };
}

function errText(err: unknown): string {
  return err instanceof ApiError ? `${err.code}: ${err.message}` : "unknown error";
}

export default function PortfolioPage() {
  const [state, setState] = useState<LoadState>("loading");
  const [error, setError] = useState<string | null>(null);
  const [accounts, setAccounts] = useState<PortfolioAccountSummary[]>([]);
  const [accountScope, setAccountScope] = useState<AccountScope>("ALL");
  const [summary, setSummary] = useState<PortfolioSummaryResponse | null>(null);
  const [securities, setSecurities] = useState<SecuritySummary[]>([]);
  const [portfolio, setPortfolio] = useState<PortfolioPositionsResponse | null>(null);
  const [attribution, setAttribution] = useState<PortfolioAttributionResponse | null>(null);
  const [transactions, setTransactions] = useState<LedgerTransaction[]>([]);
  const [txTotal, setTxTotal] = useState(0);
  const [txTypeFilter, setTxTypeFilter] = useState<TransactionType | "">("");
  const [journalRange, setJournalRange] = useState<JournalRange>("ALL");
  const [journalStats, setJournalStats] = useState<JournalStatsResponse | null>(null);
  const [riskReport, setRiskReport] = useState<PortfolioRiskReport | null>(null);
  const [reconciliation, setReconciliation] = useState<ReconciliationReport | null>(null);
  const [form, setForm] = useState<TransactionFormValues>(() => emptyForm(0));
  const [formErrors, setFormErrors] = useState<FormErrors>({});
  const [formNotice, setFormNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [auth, setAuth] = useState<AuthMe | null>(null);
  const [exportNotice, setExportNotice] = useState<string | null>(null);
  const [studioMode, setStudioMode] = useState<"ledger" | "studio">("ledger");
  const [portfolioTab, setPortfolioTab] = useState<"overview" | "review">("overview");

  const isAll = accountScope === "ALL";
  // Ledger-backed panels only make sense for one concrete account (or its default).
  const ledgerAccountId =
    accountScope === "ALL"
      ? undefined
      : accounts.find((a) => a.id === accountScope)?.ledger_account_id ?? accountScope;

  const load = useCallback(
    async (currentType: TransactionType | "", scope: AccountScope) => {
      setState("loading");
      setError(null);
      try {
        const me = await fetchAuthMe().catch(() => null);
        setAuth(me);
        if (me?.auth_required && !me.authenticated) {
          setPortfolio(null);
          setState("ok");
          return;
        }
        const [accRes, secs] = await Promise.all([
          fetchPortfolioAccounts(),
          fetchSecurities({ limit: 200 }).catch(() => ({ items: [] as SecuritySummary[] })),
        ]);
        const accList = accRes.accounts;
        setAccounts(accList);
        setSecurities(secs.items);

        let nextScope: AccountScope = scope;
        if (scope !== "ALL" && !accList.some((a) => a.id === scope)) {
          nextScope = accList[0]?.id ?? "ALL";
        }
        setAccountScope(nextScope);

        const singleAccountId = nextScope === "ALL" ? undefined : nextScope;
        const [sum, pos, txs] = await Promise.all([
          fetchPortfolioSummary(nextScope).catch(() => null),
          fetchPortfolioPositions(singleAccountId),
          fetchLedgerTransactions({
            account_id: singleAccountId,
            tx_type: currentType || undefined,
            limit: 100,
          }),
        ]);
        setSummary(sum);
        setPortfolio(pos);
        setTransactions(txs.items);
        setTxTotal(txs.total);
        const formAccountId = singleAccountId ?? accList[0]?.id ?? 0;
        setForm((prev) => ({ ...prev, account_id: formAccountId }));
        setAttribution(
          await fetchPortfolioAttribution(singleAccountId).catch(() => null),
        );
        setJournalStats(
          await fetchJournalStats({ account_id: singleAccountId, range: journalRange }).catch(
            () => null,
          ),
        );
        setRiskReport(await fetchPortfolioRiskReport(singleAccountId).catch(() => null));
        setReconciliation(
          await fetchReconciliationReport({ account_id: singleAccountId }).catch(() => null),
        );
        setState("ok");
      } catch (err) {
        setError(errText(err));
        setState("error");
      }
    },
    [journalRange],
  );

  useEffect(() => {
    if (typeof window !== "undefined" && new URLSearchParams(window.location.search).get("view") === "studio") {
      setStudioMode("studio");
    }
  }, []);

  useEffect(() => {
    void load(txTypeFilter, accountScope);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const locked = Boolean(auth?.auth_required && !auth.authenticated);

  function setField<K extends keyof TransactionFormValues>(key: K, value: TransactionFormValues[K]) {
    setForm((prev) => ({ ...prev, [key]: value }));
    setFormErrors((prev) => ({ ...prev, [key]: undefined }));
  }

  async function onSubmit() {
    const errors = validateTransactionForm(form);
    if (Object.keys(errors).length > 0) {
      setFormErrors(errors);
      setFormNotice(null);
      return;
    }
    setBusy(true);
    setFormErrors({});
    setFormNotice(null);
    try {
      const payload = buildTransactionPayload(form);
      payload.idempotency_key =
        typeof crypto !== "undefined" && "randomUUID" in crypto
          ? crypto.randomUUID()
          : `ledger-${Date.now()}-${Math.random().toString(36).slice(2)}`;
      await createLedgerTransaction(payload);
      setForm((prev) => ({ ...prev, quantity: "", price: "", note: "", reason: "" }));
      await load(txTypeFilter, accountScope);
      setFormNotice("流水已记录，持仓已由流水重新派生。");
    } catch (err) {
      setFormNotice(errText(err));
    } finally {
      setBusy(false);
    }
  }

  async function onReverse(tx: LedgerTransaction) {
    if (!window.confirm(`确认冲正流水 #${tx.id}（${TX_TYPE_LABELS[tx.tx_type]}）？原记录将保留用于审计。`)) {
      return;
    }
    setBusy(true);
    try {
      await reverseLedgerTransaction(tx.id);
      await load(txTypeFilter, accountScope);
    } catch (err) {
      setError(errText(err));
    } finally {
      setBusy(false);
    }
  }

  async function onCreateAccount(payload: {
    name: string;
    broker_label?: string | null;
    note?: string | null;
  }) {
    setBusy(true);
    try {
      const created = await createPortfolioAccount(payload);
      setAccountScope(created.id);
      await load(txTypeFilter, created.id);
    } catch (err) {
      setError(errText(err));
      throw err;
    } finally {
      setBusy(false);
    }
  }

  async function onJournalRangeChange(next: JournalRange) {
    setJournalRange(next);
    try {
      setJournalStats(
        await fetchJournalStats({
          account_id: ledgerAccountId,
          range: next,
        }),
      );
    } catch (err) {
      setError(errText(err));
    }
  }

  function onExportLedgerCsv() {
    // Client-side CSV export of the loaded ledger rows (no server call, no new data).
    const header = [
      "id",
      "tx_type",
      "security_id",
      "quantity",
      "price",
      "fee",
      "tax",
      "other_fee",
      "business_time",
      "note",
      "is_reversed",
    ];
    const escape = (v: unknown) => {
      const s = v === null || v === undefined ? "" : String(v);
      return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
    };
    const lines = [header.join(",")];
    for (const tx of transactions) {
      lines.push(
        [
          tx.id,
          tx.tx_type,
          tx.security_id,
          tx.quantity,
          tx.price,
          tx.fee,
          tx.tax,
          tx.other_fee,
          tx.business_time,
          tx.note ?? tx.reason ?? "",
          tx.is_reversed,
        ]
          .map(escape)
          .join(","),
      );
    }
    const blob = new Blob(["\ufeff" + lines.join("\n")], { type: "text/csv;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `ledger-transactions-${new Date().toISOString().slice(0, 10)}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  }


  return (
    <main className="mx-auto max-w-[1400px] p-4 sm:p-6 lg:p-7">
      <div className="mb-4 flex gap-2" role="tablist" aria-label="组合页面视图">
        <button
          type="button"
          role="tab"
          aria-selected={studioMode === "ledger"}
          data-testid="portfolio-mode-ledger"
          onClick={() => setStudioMode("ledger")}
          className={`rounded px-3 py-1.5 text-sm ${
            studioMode === "ledger"
              ? "bg-slate-900 text-white dark:bg-slate-100 dark:text-slate-900"
              : "border border-slate-300 dark:border-white/10"
          }`}
        >
          持仓与账本
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={studioMode === "studio"}
          data-testid="portfolio-mode-studio"
          onClick={() => setStudioMode("studio")}
          className={`rounded px-3 py-1.5 text-sm ${
            studioMode === "studio"
              ? "bg-slate-900 text-white dark:bg-slate-100 dark:text-slate-900"
              : "border border-slate-300 dark:border-white/10"
          }`}
        >
          组合工作室
        </button>
      </div>
      {studioMode === "studio" ? (
        <>
          <PeriodicReportCard />
          <PortfolioStudioPanel />
        </>
      ) : (
        <>
      <div className="mb-4 flex flex-wrap items-center gap-3">
        <h1 className="text-xl font-semibold">持仓与账本</h1>
        <span className="rounded bg-amber-100 px-2 py-0.5 text-xs font-medium text-amber-800 dark:bg-amber-900 dark:text-amber-200">
          Mock Data 估值
        </span>
        {!locked && (
          <button
            type="button"
            data-testid="export-ledger-csv"
            onClick={() =>
              void exportLedgerCsv(ledgerAccountId)
                .then(() => setExportNotice("账本流水 CSV 已导出（服务端公式注入转义）。"))
                .catch((err) => setExportNotice(errText(err)))
            }
            className="ml-auto rounded border border-slate-300 px-3 py-1 text-xs hover:bg-slate-100 dark:border-white/10 dark:hover:bg-white/[0.06]"
          >
            导出账本 CSV
          </button>
        )}
      </div>
      {exportNotice && (
        <p data-testid="export-ledger-notice" className="mb-2 text-xs text-slate-500">
          {exportNotice}
        </p>
      )}
      <p className="mb-4 text-xs text-slate-500">
        交易流水为唯一事实来源，持仓由流水按加权平均成本法实时派生；无券商接口，不提供自动交易或删除流水。
      </p>

      {locked && <AuthRequiredNotice what="个人账本、CSV 导入与收益归因" />}

      {!locked && (
        <AccountSwitcher
          accounts={accounts}
          value={accountScope}
          busy={busy}
          onChange={(next) => {
            setAccountScope(next);
            void load(txTypeFilter, next);
          }}
          onCreate={onCreateAccount}
        />
      )}

      {!locked && (
        <CsvImportPanel
          accountId={ledgerAccountId}
          onImported={() => void load(txTypeFilter, accountScope)}
        />
      )}

      {!locked && (
        <div role="tablist" aria-label="组合视图" className="mb-4 flex gap-2">
          <button
            type="button"
            role="tab"
            aria-selected={portfolioTab === "overview"}
            data-testid="portfolio-tab-overview"
            onClick={() => setPortfolioTab("overview")}
            className={`rounded px-3 py-1.5 text-sm ${
              portfolioTab === "overview"
                ? "bg-slate-900 text-white dark:bg-slate-100 dark:text-slate-900"
                : "border border-slate-300 dark:border-white/10"
            }`}
          >
            总览与账本
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={portfolioTab === "review"}
            data-testid="portfolio-tab-review"
            onClick={() => setPortfolioTab("review")}
            className={`rounded px-3 py-1.5 text-sm ${
              portfolioTab === "review"
                ? "bg-slate-900 text-white dark:bg-slate-100 dark:text-slate-900"
                : "border border-slate-300 dark:border-white/10"
            }`}
          >
            交易复盘
          </button>
        </div>
      )}

      {portfolioTab === "review" ? (
        !locked && <TradeReviewPanel accountId={ledgerAccountId} />
      ) : (
        <>
      {state === "loading" && <LoadingState />}
      {state === "error" && (
        <ErrorState
          message={error ?? "unknown"}
          onRetry={() => void load(txTypeFilter, accountScope)}
        />
      )}

      {state === "ok" && !locked && portfolio && (
        <>
          {summary && (
            <section
              data-testid="portfolio-summary"
              className="mb-6 grid grid-cols-2 gap-3 sm:grid-cols-6"
            >
              <SummaryCard
                label={isAll ? `总资产 (全部账户·${summary.account_count})` : "总资产"}
                value={formatMoney(summary.net_value)}
              />
              <SummaryCard label="持仓市值 (Mock)" value={formatMoney(summary.total_market_value)} />
              <SummaryCard label="现金" value={formatMoney(summary.cash, true)} />
              <SummaryCard
                label="总收益"
                value={`${formatMoney(summary.total_return, true)} (${formatPercent(summary.total_return_pct)})`}
                valueClass={pnlColorClass(summary.total_return)}
              />
              <SummaryCard
                label="已实现 / 未实现"
                value={`${formatMoney(summary.realized_pnl, true)} / ${formatMoney(summary.unrealized_pnl, true)}`}
              />
              <SummaryCard
                label="仓位比例"
                value={summary.position_ratio_pct === null ? "--" : `${summary.position_ratio_pct.toFixed(2)}%`}
              />
            </section>
          )}
          {isAll && summary && (
            <section
              data-testid="portfolio-accounts-overview"
              className="mb-6 overflow-x-auto rounded-xl border border-slate-200 dark:border-white/10"
            >
              <table className="w-full text-sm tabular-nums">
                <thead className="bg-slate-50 text-left text-slate-500 dark:bg-white/[0.04]">
                  <tr>
                    <th className="px-3 py-2">账户</th>
                    <th className="px-3 py-2">券商标签</th>
                    <th className="px-3 py-2 text-right">持仓数</th>
                    <th className="px-3 py-2 text-right">市值</th>
                    <th className="px-3 py-2 text-right">现金</th>
                    <th className="px-3 py-2 text-right">净资产</th>
                    <th className="px-3 py-2 text-right">总收益</th>
                    <th className="px-3 py-2 text-right">仓位</th>
                  </tr>
                </thead>
                <tbody>
                  {summary.accounts.map((a) => (
                    <tr
                      key={a.id}
                      data-testid={`account-row-${a.id}`}
                      className="border-t border-slate-100 dark:border-white/[0.06]"
                    >
                      <td className="px-3 py-2">
                        <button
                          type="button"
                          onClick={() => {
                            setAccountScope(a.id);
                            void load(txTypeFilter, a.id);
                          }}
                          className="hover:underline"
                        >
                          {a.name}
                        </button>
                        {a.is_default && (
                          <span className="ml-1 rounded bg-slate-100 px-1 text-[10px] dark:bg-white/[0.04]">
                            默认
                          </span>
                        )}
                      </td>
                      <td className="px-3 py-2">{a.broker_label ?? "--"}</td>
                      <td className="px-3 py-2 text-right">{a.position_count}</td>
                      <td className="px-3 py-2 text-right">{formatMoney(a.total_market_value)}</td>
                      <td className="px-3 py-2 text-right">{formatMoney(a.cash, true)}</td>
                      <td className="px-3 py-2 text-right">{formatMoney(a.net_value)}</td>
                      <td className={`px-3 py-2 text-right ${pnlColorClass(a.total_return)}`}>
                        {formatMoney(a.total_return, true)}
                      </td>
                      <td className="px-3 py-2 text-right">
                        {a.position_ratio_pct === null ? "--" : `${a.position_ratio_pct.toFixed(2)}%`}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </section>
          )}
          <p className="mb-4 text-xs text-slate-500">
            {summary?.note ?? portfolio.cost_basis_note} {portfolio.valuation_note}
          </p>

          <h2 className="mb-2 text-lg font-medium">当前持仓</h2>
          {portfolio.positions.length === 0 ? (
            <div className="mb-6">
              <EmptyState message="暂无持仓" hint="在下方录入买入流水后，持仓将自动由流水派生。" />
            </div>
          ) : (
            <div className="mb-6 overflow-x-auto rounded-xl border border-slate-200 dark:border-white/10">
              <table className="w-full text-sm tabular-nums">
                <thead className="bg-slate-50 text-left text-slate-500 dark:bg-white/[0.04]">
                  <tr>
                    <th className="px-3 py-2">代码</th>
                    <th className="px-3 py-2">名称</th>
                    <th className="px-3 py-2 text-right">持仓股数</th>
                    <th className="px-3 py-2 text-right">平均成本</th>
                    <th className="px-3 py-2 text-right">最新价</th>
                    <th className="px-3 py-2 text-right">市值</th>
                    <th className="px-3 py-2 text-right">浮动盈亏</th>
                    <th className="px-3 py-2">质量</th>
                  </tr>
                </thead>
                <tbody>
                  {portfolio.positions.map((p) => (
                    <tr key={p.security_id} className="border-t border-slate-100 dark:border-white/[0.06]">
                      <td className="px-3 py-2">{p.code}</td>
                      <td className="px-3 py-2">
                        <Link href={`/securities/${p.security_id}`} className="hover:underline">
                          {p.name}
                        </Link>
                      </td>
                      <td className="px-3 py-2 text-right">{formatQuantity(p.quantity)}</td>
                      <td className="px-3 py-2 text-right">{formatMoney(p.avg_cost)}</td>
                      <td className="px-3 py-2 text-right">{formatPrice(p.latest_close)}</td>
                      <td className="px-3 py-2 text-right">{formatMoney(p.market_value)}</td>
                      <td className={`px-3 py-2 text-right ${pnlColorClass(p.unrealized_pnl)}`}>
                        {formatMoney(p.unrealized_pnl, true)}
                        <span className="ml-1 text-xs">{formatPercent(p.unrealized_pnl_pct)}</span>
                      </td>
                      <td className="px-3 py-2"><QualityBadge status={p.quality_status} /></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {portfolio.positions.length > 0 && (
            <section className="mb-4 rounded-xl border border-slate-200 p-4 dark:border-white/10">
              <h2 className="mb-2 text-base font-medium">持仓分布聚光</h2>
              <DonutSpotlight
                data-testid="portfolio-donut-spotlight"
                segments={portfolio.positions.map((p) => ({
                  key: String(p.security_id),
                  label: `${p.code} ${p.name}`,
                  value: p.market_value ?? 0,
                  amount: p.market_value ?? 0,
                }))}
                totalLabel="持仓市值"
                formatAmount={(v) => formatMoney(v)}
              />
            </section>
          )}

          {attribution && (
            <>
              <section className="mb-4 grid grid-cols-1 gap-4 lg:grid-cols-2">
                <div className="rounded-xl border border-slate-200 p-4 dark:border-white/10">
                  <h2 className="mb-2 text-base font-medium">持仓板块权重分布</h2>
                  <BoardWeightChart weights={attribution.board_weights} />
                </div>
                <div className="rounded-xl border border-slate-200 p-4 dark:border-white/10">
                  <h2 className="mb-2 text-base font-medium">持仓行业权重分布</h2>
                  <IndustryWeightChart weights={attribution.industry_weights ?? []} />
                </div>
              </section>
              <section className="mb-6 grid grid-cols-1 gap-4 lg:grid-cols-2">
                <AttributionCard attribution={attribution} />
                {attribution.benchmark_comparison && (
                  <BenchmarkCompareCard comparison={attribution.benchmark_comparison} />
                )}
              </section>
            </>
          )}

          {journalStats && (
            <JournalStatsCard
              stats={journalStats}
              range={journalRange}
              onRangeChange={(next) => void onJournalRangeChange(next)}
              onExportCsv={onExportLedgerCsv}
            />
          )}

          {riskReport && <PortfolioRiskCard report={riskReport} />}

          <CorrelationCard
            title="持仓相关性矩阵"
            symbolCount={portfolio.positions.length}
            depsKey={`${ledgerAccountId ?? "ALL"}-${portfolio.positions
              .map((p) => p.security_id)
              .join(",")}`}
            emptyHint="当前账户至少需要 2 只持仓标的才能计算相关性矩阵。"
            fetcher={(window) =>
              fetchPortfolioCorrelation({ account_id: ledgerAccountId, window })
            }
          />

          {reconciliation && <ReconciliationCard report={reconciliation} />}

          <h2 className="mb-2 text-lg font-medium">录入交易流水</h2>
          <form
            data-testid="ledger-form"
            onSubmit={(e) => {
              e.preventDefault();
              void onSubmit();
            }}
            className="mb-6 rounded-xl border border-slate-200 p-4 dark:border-white/10"
          >
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
              <Field label="交易类型">
                <select
                  value={form.tx_type}
                  onChange={(e) => setField("tx_type", e.target.value as TransactionFormValues["tx_type"])}
                  className="w-full rounded border border-slate-300 px-2 py-1.5 text-sm dark:border-white/10 dark:bg-white/[0.04]"
                >
                  {ENTRY_TYPES.map((t) => (
                    <option key={t} value={t}>
                      {TX_TYPE_LABELS[t]} ({t})
                    </option>
                  ))}
                </select>
              </Field>
              <Field label="标的" error={formErrors.security_id}>
                <select
                  value={form.security_id}
                  onChange={(e) => setField("security_id", e.target.value)}
                  disabled={form.tx_type === "FEE"}
                  className="w-full rounded border border-slate-300 px-2 py-1.5 text-sm disabled:opacity-40 dark:border-white/10 dark:bg-white/[0.04]"
                >
                  <option value="">选择标的…</option>
                  {securities.map((s) => (
                    <option key={s.security_id} value={s.security_id}>
                      {s.code} {s.name}
                    </option>
                  ))}
                </select>
              </Field>
              <Field label="发生时间" error={formErrors.business_time}>
                <input
                  type="datetime-local"
                  value={form.business_time}
                  onChange={(e) => setField("business_time", e.target.value)}
                  className="w-full rounded border border-slate-300 px-2 py-1.5 text-sm dark:border-white/10 dark:bg-white/[0.04]"
                />
              </Field>
              <Field
                label={form.tx_type === "SPLIT" ? "送转比例 (0.3=10送3)" : "数量 / 股数"}
                error={formErrors.quantity}
              >
                <input
                  inputMode="decimal"
                  value={form.quantity}
                  onChange={(e) => setField("quantity", e.target.value)}
                  placeholder="例如 100 或 0.3"
                  className="w-full rounded border border-slate-300 px-2 py-1.5 text-sm dark:border-white/10 dark:bg-white/[0.04]"
                />
              </Field>
              <Field
                label={form.tx_type === "DIVIDEND" ? "每股分红" : "价格"}
                error={formErrors.price}
              >
                <input
                  inputMode="decimal"
                  value={form.price}
                  onChange={(e) => setField("price", e.target.value)}
                  placeholder="例如 10.50"
                  className="w-full rounded border border-slate-300 px-2 py-1.5 text-sm dark:border-white/10 dark:bg-white/[0.04]"
                />
              </Field>
              <Field label="手续费" error={formErrors.fee}>
                <input
                  inputMode="decimal"
                  value={form.fee}
                  onChange={(e) => setField("fee", e.target.value)}
                  placeholder="0"
                  className="w-full rounded border border-slate-300 px-2 py-1.5 text-sm dark:border-white/10 dark:bg-white/[0.04]"
                />
              </Field>
              <Field label="税费" error={formErrors.tax}>
                <input
                  inputMode="decimal"
                  value={form.tax}
                  onChange={(e) => setField("tax", e.target.value)}
                  placeholder="0"
                  className="w-full rounded border border-slate-300 px-2 py-1.5 text-sm dark:border-white/10 dark:bg-white/[0.04]"
                />
              </Field>
              <Field label="其他费用" error={formErrors.other_fee}>
                <input
                  inputMode="decimal"
                  value={form.other_fee}
                  onChange={(e) => setField("other_fee", e.target.value)}
                  placeholder="0"
                  className="w-full rounded border border-slate-300 px-2 py-1.5 text-sm dark:border-white/10 dark:bg-white/[0.04]"
                />
              </Field>
              <Field label="备注">
                <input
                  value={form.note}
                  onChange={(e) => setField("note", e.target.value)}
                  className="w-full rounded border border-slate-300 px-2 py-1.5 text-sm dark:border-white/10 dark:bg-white/[0.04]"
                />
              </Field>
              <Field label="调整原因 (手工调整时填写)">
                <input
                  value={form.reason}
                  onChange={(e) => setField("reason", e.target.value)}
                  className="w-full rounded border border-slate-300 px-2 py-1.5 text-sm dark:border-white/10 dark:bg-white/[0.04]"
                />
              </Field>
            </div>
            <div className="mt-3 flex flex-wrap items-center gap-3">
              <button
                type="submit"
                disabled={busy}
                className="rounded bg-slate-900 px-4 py-1.5 text-sm text-white disabled:opacity-40 dark:bg-slate-100 dark:text-slate-900"
              >
                记录流水
              </button>
              {formNotice && <span data-testid="form-notice" className="text-sm text-amber-600 dark:text-amber-400">{formNotice}</span>}
            </div>
          </form>



          <div className="mb-2 flex flex-wrap items-center gap-2">
            <h2 className="text-lg font-medium">交易流水（共 {txTotal} 条）</h2>
            <select
              aria-label="按类型筛选流水"
              value={txTypeFilter}
              onChange={(e) => {
                const next = e.target.value as TransactionType | "";
                setTxTypeFilter(next);
                void load(next, accountScope);
              }}
              className="rounded border border-slate-300 px-2 py-1 text-xs dark:border-white/10 dark:bg-white/[0.04]"
            >
              <option value="">全部类型</option>
              {ENTRY_TYPES.map((t) => (
                <option key={t} value={t}>
                  {TX_TYPE_LABELS[t]}
                </option>
              ))}
              <option value="REVERSAL">冲正</option>
            </select>
          </div>
          {transactions.length === 0 ? (
            <EmptyState message="暂无流水" hint="录入第一笔流水后，持仓与盈亏将自动派生。" />
          ) : (
            <div className="overflow-x-auto rounded-xl border border-slate-200 dark:border-white/10">
              <table className="w-full text-sm tabular-nums">
                <thead className="bg-slate-50 text-left text-slate-500 dark:bg-white/[0.04]">
                  <tr>
                    <th className="px-3 py-2">ID</th>
                    <th className="px-3 py-2">类型</th>
                    <th className="px-3 py-2">标的</th>
                    <th className="px-3 py-2 text-right">数量</th>
                    <th className="px-3 py-2 text-right">价格</th>
                    <th className="px-3 py-2 text-right">费用/税费</th>
                    <th className="px-3 py-2">发生时间</th>
                    <th className="px-3 py-2">备注 / 审计</th>
                  </tr>
                </thead>
                <tbody>
                  {transactions.map((tx) => {
                    const effective = !tx.is_reversed && tx.tx_type !== "REVERSAL";
                    return (
                      <tr key={tx.id} className="border-t border-slate-100 dark:border-white/[0.06]">
                        <td className="px-3 py-2">#{tx.id}</td>
                        <td className="px-3 py-2">
                          <span className="rounded bg-slate-100 px-1.5 py-0.5 text-xs dark:bg-white/[0.04]">
                            {TX_TYPE_LABELS[tx.tx_type]}
                          </span>
                          {tx.tx_type === "REVERSAL" && (
                            <span className="ml-1 text-xs text-purple-600 dark:text-purple-400">
                              → #{tx.reverses_tx_id}
                            </span>
                          )}
                        </td>
                        <td className="px-3 py-2">
                          {tx.security_id ? (
                            <Link href={`/securities/${tx.security_id}`} className="hover:underline">
                              #{tx.security_id}
                            </Link>
                          ) : (
                            "--"
                          )}
                        </td>
                        <td className="px-3 py-2 text-right">{formatQuantity(tx.quantity)}</td>
                        <td className="px-3 py-2 text-right">{formatPrice(tx.price)}</td>
                        <td className="px-3 py-2 text-right">
                          {formatMoney(tx.fee + tx.tax + tx.other_fee)}
                        </td>
                        <td className="px-3 py-2">{formatDateTime(tx.business_time)}</td>
                        <td className="px-3 py-2">
                          <span>{tx.note ?? tx.reason ?? "--"}</span>
                          {tx.is_reversed && (
                            <span className="ml-2 rounded bg-purple-100 px-1.5 py-0.5 text-xs text-purple-800 dark:bg-purple-900 dark:text-purple-200">
                              已冲正
                            </span>
                          )}
                          {effective && (
                            <button
                              type="button"
                              onClick={() => void onReverse(tx)}
                              disabled={busy}
                              className="ml-2 rounded border border-slate-300 px-2 py-0.5 text-xs hover:bg-slate-100 disabled:opacity-40 dark:border-white/10 dark:hover:bg-white/[0.06]"
                            >
                              冲正
                            </button>
                          )}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </>
        )}
        </>
      )}
        </>
      )}
    </main>
  );
}

function SummaryCard({ label, value, valueClass }: { label: string; value: string; valueClass?: string }) {
  return (
    <div className="rounded-xl border border-slate-200 p-3 dark:border-white/10">
      <div className="text-xs text-slate-500">{label}</div>
      <div className={`mt-1 font-semibold tabular-nums ${valueClass ?? ""}`}>{value}</div>
    </div>
  );
}

function Field({
  label,
  error,
  children,
}: {
  label: string;
  error?: string;
  children: React.ReactNode;
}) {
  return (
    <label className="block text-xs text-slate-600 dark:text-slate-300">
      <span className="mb-1 block">{label}</span>
      {children}
      {error && <span className="mt-1 block text-red-600 dark:text-red-400">{error}</span>}
    </label>
  );
}

