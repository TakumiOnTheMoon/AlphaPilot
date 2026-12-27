"use client";

import { useState } from "react";
import { ApiError, putSettingsPreference, type UserPreferences } from "@/lib/api";

const DEFAULTS: UserPreferences["trading_defaults"] = {
  initial_capital: 100000, fee_bps: 10, slippage_bps: 5, lot_size: 100,
  drift_threshold: 0.05, max_weight: 1.0, allocation_method: "equal_weight",
  benchmark_symbol: "000300.SH", lookback_days: 60,
};

const FIELDS: { key: keyof UserPreferences["trading_defaults"]; label: string; hint: string; step?: string }[] = [
  { key: "initial_capital", label: "初始本金", hint: "1000 ~ 1000000000" },
  { key: "fee_bps", label: "手续费 (bps)", hint: "0 ~ 500" },
  { key: "slippage_bps", label: "滑点 (bps)", hint: "0 ~ 500" },
  { key: "lot_size", label: "整手限制", hint: "1 ~ 100000" },
  { key: "drift_threshold", label: "偏离阈值", hint: "0 ~ 1", step: "0.01" },
  { key: "max_weight", label: "单资产上限", hint: "0.05 ~ 1", step: "0.05" },
  { key: "benchmark_symbol", label: "默认基准", hint: "指数代码" },
  { key: "lookback_days", label: "回看窗口", hint: "2 ~ 500" },
];

export default function SettingsTradingTab({
  value,
  onChanged,
}: {
  value: UserPreferences["trading_defaults"];
  onChanged: () => void;
}) {
  const [draft, setDraft] = useState<UserPreferences["trading_defaults"]>(value);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function save() {
    setError(null);
    try {
      await putSettingsPreference("trading_defaults", draft);
      setNotice("交易与组合默认参数已保存");
      onChanged();
    } catch (err) {
      setError(err instanceof ApiError ? `${err.code}: ${err.message}` : "保存失败");
    }
  }

  return (
    <section data-testid="settings-trading-tab" className="space-y-3 text-xs">
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
        {FIELDS.map((f) => (
          <label key={f.key} className="rounded-lg border border-slate-200 p-2 dark:border-white/10">
            <span className="block text-slate-500">{f.label}</span>
            <span className="block text-[10px] text-slate-400">{f.hint}</span>
            <input
              type={f.key === "benchmark_symbol" ? "text" : "number"}
              step={f.step ?? "1"}
              data-testid={`settings-trading-${f.key}`}
              value={draft[f.key] as string | number}
              onChange={(e) => setDraft((p) => ({ ...p, [f.key]: f.key === "benchmark_symbol" ? e.target.value : Number(e.target.value) }))}
              className="mt-1 w-full rounded border border-slate-300 px-2 py-1 tabular-nums dark:border-white/10 dark:bg-white/[0.04]"
            />
          </label>
        ))}
        <label className="rounded-lg border border-slate-200 p-2 dark:border-white/10">
          <span className="block text-slate-500">默认优化器</span>
          <select data-testid="settings-trading-allocation_method" value={draft.allocation_method} onChange={(e) => setDraft((p) => ({ ...p, allocation_method: e.target.value }))} className="mt-1 w-full rounded border border-slate-300 px-2 py-1 dark:border-white/10 dark:bg-white/[0.04]">
            <option value="equal_weight">等权</option><option value="inverse_vol">逆波动率</option><option value="min_variance">最小方差</option><option value="erc">风险平价 (ERC)</option>
          </select>
        </label>
      </div>
      <div className="flex items-center gap-2">
        <button type="button" data-testid="settings-trading-save" onClick={() => void save()} className="rounded bg-slate-900 px-3 py-1 text-xs text-white dark:bg-slate-100 dark:text-slate-900">保存参数</button>
        <button type="button" data-testid="settings-trading-reset" onClick={() => setDraft(DEFAULTS)} className="rounded border border-slate-300 px-2 py-1 text-xs dark:border-white/10">重置默认</button>
      </div>
      {notice && <p data-testid="settings-trading-notice" className="text-emerald-600">{notice}</p>}
      {error && <p className="text-red-600">{error}</p>}
    </section>
  );
}
