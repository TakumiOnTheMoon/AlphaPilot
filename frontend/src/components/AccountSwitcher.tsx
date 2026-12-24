"use client";

import { useState } from "react";
import type { PortfolioAccountSummary } from "@/lib/api";
import { formatMoney, formatPercent, pnlColorClass } from "@/lib/format";

export type AccountScope = number | "ALL";

interface AccountSwitcherProps {
  accounts: PortfolioAccountSummary[];
  value: AccountScope;
  onChange: (next: AccountScope) => void;
  onCreate: (payload: {
    name: string;
    broker_label?: string | null;
    note?: string | null;
  }) => Promise<void>;
  busy?: boolean;
}

/** Top account switcher bar: ALL aggregate + each account + "+ 新建账户" modal. */
export default function AccountSwitcher({
  accounts,
  value,
  onChange,
  onCreate,
  busy,
}: AccountSwitcherProps) {
  const [modalOpen, setModalOpen] = useState(false);
  const [name, setName] = useState("");
  const [broker, setBroker] = useState("");
  const [note, setNote] = useState("");
  const [error, setError] = useState<string | null>(null);

  const totalNet = accounts.reduce((sum, a) => sum + a.net_value, 0);

  async function submit() {
    if (!name.trim()) {
      setError("请填写账户名称");
      return;
    }
    setError(null);
    try {
      await onCreate({
        name: name.trim(),
        broker_label: broker.trim() ? broker.trim() : null,
        note: note.trim() ? note.trim() : null,
      });
      setName("");
      setBroker("");
      setNote("");
      setModalOpen(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : "创建失败");
    }
  }

  const active = value === "ALL" ? null : accounts.find((x) => x.id === value) ?? null;

  return (
    <div
      data-testid="account-switcher"
      className="mb-4 rounded-xl border border-slate-200 p-3 dark:border-white/10"
    >
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-xs text-slate-500">账户</span>
        <button
          type="button"
          data-testid="account-tab-ALL"
          aria-pressed={value === "ALL"}
          onClick={() => onChange("ALL")}
          className={`rounded px-3 py-1 text-sm ${
            value === "ALL"
              ? "bg-slate-900 text-white dark:bg-slate-100 dark:text-slate-900"
              : "border border-slate-300 hover:bg-slate-100 dark:border-white/10 dark:hover:bg-white/[0.06]"
          }`}
        >
          全部汇总
          <span className="ml-1 text-xs opacity-80">{formatMoney(totalNet)}</span>
        </button>
        {accounts.map((a) => (
          <button
            key={a.id}
            type="button"
            data-testid={`account-tab-${a.id}`}
            aria-pressed={value === a.id}
            onClick={() => onChange(a.id)}
            title={a.broker_label ?? undefined}
            className={`rounded px-3 py-1 text-sm ${
              value === a.id
                ? "bg-slate-900 text-white dark:bg-slate-100 dark:text-slate-900"
                : "border border-slate-300 hover:bg-slate-100 dark:border-white/10 dark:hover:bg-white/[0.06]"
            }`}
          >
            {a.name}
            {a.is_default && <span className="ml-1 text-[10px] opacity-70">默认</span>}
          </button>
        ))}
        <button
          type="button"
          data-testid="account-new"
          onClick={() => setModalOpen(true)}
          className="rounded border border-dashed border-slate-400 px-3 py-1 text-sm text-slate-600 hover:bg-slate-100 dark:border-slate-500 dark:text-slate-300 dark:hover:bg-white/[0.06]"
        >
          + 新建账户
        </button>
      </div>

      {active && (
        <div data-testid="account-active-meta" className="mt-2 text-xs text-slate-500">
          净值 {formatMoney(active.net_value)} · 现金 {formatMoney(active.cash)} · 持仓{" "}
          {active.position_count} 只 · 总收益{" "}
          <span className={pnlColorClass(active.total_return)}>
            {formatMoney(active.total_return, true)}
          </span>{" "}
          ({formatPercent(active.total_return_pct)})
        </div>
      )}

      {modalOpen && (
        <AccountModal
          name={name}
          broker={broker}
          note={note}
          error={error}
          busy={busy}
          onName={setName}
          onBroker={setBroker}
          onNote={setNote}
          onCancel={() => setModalOpen(false)}
          onSubmit={() => void submit()}
        />
      )}
    </div>
  );
}

function AccountModal({
  name,
  broker,
  note,
  error,
  busy,
  onName,
  onBroker,
  onNote,
  onCancel,
  onSubmit,
}: {
  name: string;
  broker: string;
  note: string;
  error: string | null;
  busy?: boolean;
  onName: (v: string) => void;
  onBroker: (v: string) => void;
  onNote: (v: string) => void;
  onCancel: () => void;
  onSubmit: () => void;
}) {
  return (
    <div
      data-testid="account-modal"
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4"
      role="dialog"
      aria-modal="true"
      aria-label="新建账户"
    >
      <div className="w-full max-w-sm rounded-lg bg-white p-4 shadow-lg dark:bg-[#131722]">
        <h3 className="mb-3 text-base font-medium">新建账户</h3>
        <label className="mb-2 block text-xs text-slate-600 dark:text-slate-300">
          <span className="mb-1 block">账户名称</span>
          <input
            aria-label="账户名称"
            value={name}
            onChange={(e) => onName(e.target.value)}
            placeholder="例如 华泰主账户"
            className="w-full rounded border border-slate-300 px-2 py-1.5 text-sm dark:border-white/10 dark:bg-white/[0.04]"
          />
        </label>
        <label className="mb-2 block text-xs text-slate-600 dark:text-slate-300">
          <span className="mb-1 block">券商标签（可选，仅备注，不接券商接口）</span>
          <input
            aria-label="券商标签"
            value={broker}
            onChange={(e) => onBroker(e.target.value)}
            placeholder="例如 华泰证券"
            className="w-full rounded border border-slate-300 px-2 py-1.5 text-sm dark:border-white/10 dark:bg-white/[0.04]"
          />
        </label>
        <label className="mb-3 block text-xs text-slate-600 dark:text-slate-300">
          <span className="mb-1 block">备注（可选）</span>
          <input
            aria-label="备注"
            value={note}
            onChange={(e) => onNote(e.target.value)}
            className="w-full rounded border border-slate-300 px-2 py-1.5 text-sm dark:border-white/10 dark:bg-white/[0.04]"
          />
        </label>
        {error && (
          <p data-testid="account-modal-error" className="mb-2 text-xs text-red-600 dark:text-red-400">
            {error}
          </p>
        )}
        <div className="flex justify-end gap-2">
          <button
            type="button"
            onClick={onCancel}
            className="rounded border border-slate-300 px-3 py-1 text-sm dark:border-white/10"
          >
            取消
          </button>
          <button
            type="button"
            data-testid="account-modal-submit"
            disabled={busy}
            onClick={onSubmit}
            className="rounded bg-slate-900 px-3 py-1 text-sm text-white disabled:opacity-40 dark:bg-slate-100 dark:text-slate-900"
          >
            创建
          </button>
        </div>
      </div>
    </div>
  );
}
