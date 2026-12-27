"use client";

import { useState } from "react";
import { ApiError, putSettingsPreference, type UserPreferences } from "@/lib/api";

export default function SettingsAlertsTab({
  alertRules,
  digestSchedule,
  channels,
  onChanged,
}: {
  alertRules: UserPreferences["alert_rules"];
  digestSchedule: UserPreferences["digest_schedule"];
  channels: string[];
  onChanged: () => void;
}) {
  const [rules, setRules] = useState(alertRules);
  const [schedule, setSchedule] = useState(digestSchedule);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function save() {
    setError(null);
    try {
      await putSettingsPreference("alert_rules", rules);
      await putSettingsPreference("digest_schedule", schedule);
      setNotice("哨兵规则与订阅偏好已保存");
      onChanged();
    } catch (err) {
      setError(err instanceof ApiError ? `${err.code}: ${err.message}` : "保存失败");
    }
  }

  const toggles: { key: keyof UserPreferences["alert_rules"]; label: string }[] = [
    { key: "portfolio_drift_enabled", label: "持仓偏离预警" },
    { key: "regime_shift_enabled", label: "市场状态切换" },
    { key: "confluence_surge_enabled", label: "5 策略共振跃升" },
    { key: "drawdown_breach_enabled", label: "回撤/波动率突破" },
  ];

  return (
    <section data-testid="settings-alerts-tab" className="space-y-3 text-xs">
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
        {toggles.map((t) => (
          <label key={t.key} className="flex items-center gap-2 rounded-lg border border-slate-200 p-2 dark:border-white/10">
            <input type="checkbox" checked={Boolean(rules[t.key])} onChange={(e) => setRules((p) => ({ ...p, [t.key]: e.target.checked }))} />
            {t.label}
          </label>
        ))}
      </div>
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
        {([
          { key: "drift_threshold", label: "偏离阈值", step: "0.01" },
          { key: "confluence_min", label: "共振最小数", step: "1" },
          { key: "drawdown_threshold", label: "回撤阈值", step: "0.01" },
          { key: "cooldown_minutes", label: "冷却分钟", step: "1" },
        ] as const).map((f) => (
          <label key={f.key} className="rounded-lg border border-slate-200 p-2 dark:border-white/10">
            <span className="block text-slate-500">{f.label}</span>
            <input type="number" step={f.step} data-testid={`settings-alert-${f.key}`} value={rules[f.key]} onChange={(e) => setRules((p) => ({ ...p, [f.key]: Number(e.target.value) }))} className="mt-1 w-full rounded border border-slate-300 px-2 py-1 tabular-nums dark:border-white/10 dark:bg-white/[0.04]" />
          </label>
        ))}
      </div>
      <div className="rounded-lg border border-slate-200 p-2 dark:border-white/10">
        <p className="mb-1 text-slate-500">周期订阅与推送渠道</p>
        <div className="flex flex-wrap gap-3">
          {(["digest_enabled", "weekly_enabled", "monthly_enabled"] as const).map((k) => (
            <label key={k} className="flex items-center gap-1">
              <input type="checkbox" checked={schedule[k]} onChange={(e) => setSchedule((p) => ({ ...p, [k]: e.target.checked }))} />
              {k === "digest_enabled" ? "每日巡检" : k === "weekly_enabled" ? "周报" : "月报"}
            </label>
          ))}
        </div>
        <div className="mt-2 flex flex-wrap gap-2">
          {channels.map((c) => (
            <label key={c} className="flex items-center gap-1 text-[11px]">
              <input type="checkbox" checked={schedule.channels.includes(c)} onChange={(e) => setSchedule((p) => ({ ...p, channels: e.target.checked ? [...p.channels, c] : p.channels.filter((x) => x !== c) }))} />
              {c}
            </label>
          ))}
        </div>
      </div>
      <button type="button" data-testid="settings-alerts-save" onClick={() => void save()} className="rounded bg-slate-900 px-3 py-1 text-xs text-white dark:bg-slate-100 dark:text-slate-900">保存规则与订阅</button>
      {notice && <p data-testid="settings-alerts-notice" className="text-emerald-600">{notice}</p>}
      {error && <p className="text-red-600">{error}</p>}
    </section>
  );
}
