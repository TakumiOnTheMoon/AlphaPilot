"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { EmptyState, ErrorState, LoadingState, QualityBadge } from "@/components/StateViews";
import AttributionCard from "@/components/AttributionCard";
import AuthRequiredNotice from "@/components/AuthRequiredNotice";
import BenchmarkCompareCard from "@/components/BenchmarkCompareCard";
import BoardWeightChart from "@/components/BoardWeightChart";
import CsvImportPanel from "@/components/CsvImportPanel";
import IndustryWeightChart from "@/components/IndustryWeightChart";
import JournalStatsCard from "@/components/JournalStatsCard";
import PortfolioRiskCard from "@/components/PortfolioRiskCard";
import ReconciliationCard from "@/components/ReconciliationCard";
import {
  ApiError,
  createAccount,
  createLedgerTransaction,
  fetchAccounts,
  fetchAuthMe,
  fetchJournalStats,
  fetchLedgerTransactions,
  fetchPortfolioAttribution,
  fetchPortfolioPositions,
  fetchPortfolioRiskReport,
  fetchReconciliationReport,
  fetchSecurities,
  reverseLedgerTransaction,
  type Account,
  type AuthMe,
  type JournalRange,
  type JournalStatsResponse,
  type LedgerTransaction,
  type PortfolioAttributionResponse,
  type PortfolioPositionsResponse,
  type PortfolioRiskReport,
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
  const [accounts, setAccounts] = useState<Account[]>([]);
  const [accountId, setAccountId] = useState<number | 0>(0);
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
  const [newAccountName, setNewAccountName] = useState("");
  const [auth, setAuth] = useState<AuthMe | null>(null);

  const load = useCallback(async (currentType: TransactionType | "") => {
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
      const [accs, secs] = await Promise.all([
        fetchAccounts(),
        fetchSecurities({ limit: 200 }).catch(() => ({ items: [] as SecuritySummary[] })),
      ]);
      setAccounts(accs);
      setSecurities(secs.items);
      const activeId = accountId && accs.some((a) => a.id === accountId) ? accountId : (accs[0]?.id ?? 0);
      setAccountId(activeId);
      setForm((prev) => ({ ...prev, account_id: activeId }));
      const [pos, txs] = await Promise.all([
        fetchPortfolioPositions(activeId || undefined),
        fetchLedgerTransactions({
          account_id: activeId || undefined,
          tx_type: currentType || undefined,
          limit: 100,
        }),
      ]);
      setPortfolio(pos);
      setTransactions(txs.items);
      setTxTotal(txs.total);
      setAttribution(
        await fetchPortfolioAttribution(activeId || undefined).catch(() => null),
      );
      setJournalStats(
        await fetchJournalStats({ account_id: activeId || undefined, range: journalRange }).catch(
          () => null,
        ),
      );
      setRiskReport(
        await fetchPortfolioRiskReport(activeId || undefined).catch(() => null),
      );
      setReconciliation(
        await fetchReconciliationReport({ account_id: activeId || undefined }).catch(() => null),
      );
      setState("ok");
    } catch (err) {
      setError(errText(err));
      setState("error");
    }
  }, [accountId, journalRange]);

  useEffect(() => {
    void load(txTypeFilter);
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
      await load(txTypeFilter);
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
      await load(txTypeFilter);
    } catch (err) {
      setError(errText(err));
    } finally {
      setBusy(false);
    }
  }

  async function onCreateAccount() {
    if (!newAccountName.trim()) return;
    setBusy(true);
    try {
      await createAccount({ name: newAccountName.trim() });
      setNewAccountName("");
      await load(txTypeFilter);
    } catch (err) {
      setError(errText(err));
    } finally {
      setBusy(false);
    }
  }

  async function onJournalRangeChange(next: JournalRange) {
    setJournalRange(next);
    try {
      setJournalStats(
        await fetchJournalStats({
          account_id: accountId || undefined,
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
    <main className="mx-auto max-w-6xl p-4 sm:p-6">
      <div className="mb-4 flex flex-wrap items-center gap-3">
        <h1 className="text-xl font-semibold">持仓与账本</h1>
        <span className="rounded bg-amber-100 px-2 py-0.5 text-xs font-medium text-amber-800 dark:bg-amber-900 dark:text-amber-200">
          Mock Data 估值
        </span>
      </div>
      <p className="mb-4 text-xs text-slate-500">
        交易流水为唯一事实来源，持仓由流水按加权平均成本法实时派生；无券商接口，不提供自动交易或删除流水。
      </p>

      {locked && <AuthRequiredNotice what="个人账本、CSV 导入与收益归因" />}

      {!locked && (
        <div className="mb-4 flex flex-wrap items-center gap-2">
          <label className="text-sm text-slate-600 dark:text-slate-300" htmlFor="account-select">
            账户
          </label>
          <select
            id="account-select"
            value={accountId}
            onChange={(e) => {
              const next = Number(e.target.value);
              setAccountId(next);
              setForm((prev) => ({ ...prev, account_id: next }));
              void load(txTypeFilter);
            }}
            className="rounded border border-slate-300 px-3 py-1.5 text-sm dark:border-slate-600 dark:bg-slate-800"
          >
            {accounts.length === 0 && <option value={0}>暂无账户</option>}
            {accounts.map((a) => (
              <option key={a.id} value={a.id}>
                {a.name} ({a.currency})
              </option>
            ))}
          </select>
          <input
            aria-label="新账户名称"
            value={newAccountName}
            onChange={(e) => setNewAccountName(e.target.value)}
            placeholder="新建账户名称"
            className="rounded border border-slate-300 px-3 py-1.5 text-sm dark:border-slate-600 dark:bg-slate-800"
          />
          <button
            type="button"
            onClick={() => void onCreateAccount()}
            disabled={busy || !newAccountName.trim()}
            className="rounded border border-slate-300 px-3 py-1.5 text-sm hover:bg-slate-100 disabled:opacity-40 dark:border-slate-600 dark:hover:bg-slate-800"
          >
            新建账户
          </button>
        </div>
      )}

      {!locked && (
        <CsvImportPanel accountId={accountId || undefined} onImported={() => void load(txTypeFilter)} />
      )}

      {state === "loading" && <LoadingState />}
      {state === "error" && <ErrorState message={error ?? "unknown"} onRetry={() => void load(txTypeFilter)} />}

      {state === "ok" && !locked && portfolio && (
        <>
          <section data-testid="portfolio-summary" className="mb-6 grid grid-cols-2 gap-3 sm:grid-cols-5">
            <SummaryCard label="总市值 (Mock)" value={formatMoney(portfolio.summary.total_market_value)} />
            <SummaryCard label="总成本 (含费用)" value={formatMoney(portfolio.summary.total_cost)} />
            <SummaryCard
              label="已实现盈亏"
              value={formatMoney(portfolio.summary.realized_pnl, true)}
              valueClass={pnlColorClass(portfolio.summary.realized_pnl)}
            />
            <SummaryCard
              label="未实现盈亏"
              value={formatMoney(portfolio.summary.unrealized_pnl, true)}
              valueClass={pnlColorClass(portfolio.summary.unrealized_pnl)}
            />
            <SummaryCard label="现金流汇总" value={formatMoney(portfolio.summary.cash_flow, true)} />
          </section>
          <p className="mb-4 text-xs text-slate-500">
            {portfolio.cost_basis_note} {portfolio.valuation_note}
          </p>

          <h2 className="mb-2 text-lg font-medium">当前持仓</h2>
          {portfolio.positions.length === 0 ? (
            <div className="mb-6">
              <EmptyState message="暂无持仓" hint="在下方录入买入流水后，持仓将自动由流水派生。" />
            </div>
          ) : (
            <div className="mb-6 overflow-x-auto rounded-lg border border-slate-200 dark:border-slate-700">
              <table className="w-full text-sm tabular-nums">
                <thead className="bg-slate-50 text-left text-slate-500 dark:bg-slate-800">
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
                    <tr key={p.security_id} className="border-t border-slate-100 dark:border-slate-800">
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

          {attribution && (
            <>
              <section className="mb-4 grid grid-cols-1 gap-4 lg:grid-cols-2">
                <div className="rounded-lg border border-slate-200 p-4 dark:border-slate-700">
                  <h2 className="mb-2 text-base font-medium">持仓板块权重分布</h2>
                  <BoardWeightChart weights={attribution.board_weights} />
                </div>
                <div className="rounded-lg border border-slate-200 p-4 dark:border-slate-700">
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

          {reconciliation && <ReconciliationCard report={reconciliation} />}

          <h2 className="mb-2 text-lg font-medium">录入交易流水</h2>
          <form
            data-testid="ledger-form"
            onSubmit={(e) => {
              e.preventDefault();
              void onSubmit();
            }}
            className="mb-6 rounded-lg border border-slate-200 p-4 dark:border-slate-700"
          >
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
              <Field label="交易类型">
                <select
                  value={form.tx_type}
                  onChange={(e) => setField("tx_type", e.target.value as TransactionFormValues["tx_type"])}
                  className="w-full rounded border border-slate-300 px-2 py-1.5 text-sm dark:border-slate-600 dark:bg-slate-800"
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
                  className="w-full rounded border border-slate-300 px-2 py-1.5 text-sm disabled:opacity-40 dark:border-slate-600 dark:bg-slate-800"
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
                  className="w-full rounded border border-slate-300 px-2 py-1.5 text-sm dark:border-slate-600 dark:bg-slate-800"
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
                  className="w-full rounded border border-slate-300 px-2 py-1.5 text-sm dark:border-slate-600 dark:bg-slate-800"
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
                  className="w-full rounded border border-slate-300 px-2 py-1.5 text-sm dark:border-slate-600 dark:bg-slate-800"
                />
              </Field>
              <Field label="手续费" error={formErrors.fee}>
                <input
                  inputMode="decimal"
                  value={form.fee}
                  onChange={(e) => setField("fee", e.target.value)}
                  placeholder="0"
                  className="w-full rounded border border-slate-300 px-2 py-1.5 text-sm dark:border-slate-600 dark:bg-slate-800"
                />
              </Field>
              <Field label="税费" error={formErrors.tax}>
                <input
                  inputMode="decimal"
                  value={form.tax}
                  onChange={(e) => setField("tax", e.target.value)}
                  placeholder="0"
                  className="w-full rounded border border-slate-300 px-2 py-1.5 text-sm dark:border-slate-600 dark:bg-slate-800"
                />
              </Field>
              <Field label="其他费用" error={formErrors.other_fee}>
                <input
                  inputMode="decimal"
                  value={form.other_fee}
                  onChange={(e) => setField("other_fee", e.target.value)}
                  placeholder="0"
                  className="w-full rounded border border-slate-300 px-2 py-1.5 text-sm dark:border-slate-600 dark:bg-slate-800"
                />
              </Field>
              <Field label="备注">
                <input
                  value={form.note}
                  onChange={(e) => setField("note", e.target.value)}
                  className="w-full rounded border border-slate-300 px-2 py-1.5 text-sm dark:border-slate-600 dark:bg-slate-800"
                />
              </Field>
              <Field label="调整原因 (手工调整时填写)">
                <input
                  value={form.reason}
                  onChange={(e) => setField("reason", e.target.value)}
                  className="w-full rounded border border-slate-300 px-2 py-1.5 text-sm dark:border-slate-600 dark:bg-slate-800"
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
                void load(next);
              }}
              className="rounded border border-slate-300 px-2 py-1 text-xs dark:border-slate-600 dark:bg-slate-800"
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
            <div className="overflow-x-auto rounded-lg border border-slate-200 dark:border-slate-700">
              <table className="w-full text-sm tabular-nums">
                <thead className="bg-slate-50 text-left text-slate-500 dark:bg-slate-800">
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
                      <tr key={tx.id} className="border-t border-slate-100 dark:border-slate-800">
                        <td className="px-3 py-2">#{tx.id}</td>
                        <td className="px-3 py-2">
                          <span className="rounded bg-slate-100 px-1.5 py-0.5 text-xs dark:bg-slate-800">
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
                              className="ml-2 rounded border border-slate-300 px-2 py-0.5 text-xs hover:bg-slate-100 disabled:opacity-40 dark:border-slate-600 dark:hover:bg-slate-800"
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
    </main>
  );
}

function SummaryCard({ label, value, valueClass }: { label: string; value: string; valueClass?: string }) {
  return (
    <div className="rounded-lg border border-slate-200 p-3 dark:border-slate-700">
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

