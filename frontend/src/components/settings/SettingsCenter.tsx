"use client";

import { useCallback, useEffect, useState } from "react";
import {
  fetchAuthMe,
  getSettingsApiKeys,
  getSettingsChannels,
  getSettingsOverview,
  getSettingsPreferences,
  type SettingsApiKeyOut,
  type SettingsChannelOut,
  type SettingsOverviewOut,
  type UserPreferences,
} from "@/lib/api";
import SettingsOverviewHeader from "@/components/settings/SettingsOverviewHeader";
import SettingsChannelsTab from "@/components/settings/SettingsChannelsTab";
import SettingsApiKeysTab from "@/components/settings/SettingsApiKeysTab";
import SettingsTradingTab from "@/components/settings/SettingsTradingTab";
import SettingsAlertsTab from "@/components/settings/SettingsAlertsTab";
import SettingsUiTab from "@/components/settings/SettingsUiTab";
import useGuestLock from "@/hooks/useGuestLock";

const DEFAULT_PREFERENCES: UserPreferences = {
  trading_defaults: {
    initial_capital: 100000, fee_bps: 10, slippage_bps: 5, lot_size: 100,
    drift_threshold: 0.05, max_weight: 1.0, allocation_method: "equal_weight",
    benchmark_symbol: "000300.SH", lookback_days: 60,
  },
  alert_rules: {
    portfolio_drift_enabled: true, drift_threshold: 0.05, regime_shift_enabled: true,
    confluence_surge_enabled: true, confluence_min: 4, drawdown_breach_enabled: true,
    drawdown_threshold: 0.15, cooldown_minutes: 30,
  },
  digest_schedule: { digest_enabled: false, weekly_enabled: false, monthly_enabled: false, channels: [] },
  ui_preferences: { default_home: "/today", theme: "system", decimal_places: 2, table_density: "comfortable" },
  factor_presets: { weights: {}, normalization: "zscore" },
};

const TABS = [
  ["channels", "推送渠道"],
  ["api_keys", "外部 API 与模型"],
  ["trading", "交易与组合默认"],
  ["alerts", "哨兵规则与订阅"],
  ["ui", "界面与数据偏好"],
] as const;

export default function SettingsCenter() {
  const [tab, setTab] = useState<(typeof TABS)[number][0]>("channels");
  const [overview, setOverview] = useState<SettingsOverviewOut | null>(null);
  const [channels, setChannels] = useState<SettingsChannelOut[]>([]);
  const [credentials, setCredentials] = useState<SettingsApiKeyOut[]>([]);
  const [prefs, setPrefs] = useState<UserPreferences>(DEFAULT_PREFERENCES);
  const [username, setUsername] = useState<string | undefined>(undefined);
  const [error, setError] = useState<string | null>(null);
  const { locked } = useGuestLock();

  const load = useCallback(async () => {
    if (locked === true || locked === null) return;
    setError(null);
    void fetchAuthMe().then((me) => setUsername(me.username ?? undefined)).catch(() => undefined);
    const [ov, ch, keys, pr] = await Promise.allSettled([
      getSettingsOverview(), getSettingsChannels(), getSettingsApiKeys(), getSettingsPreferences(),
    ]);
    if (ov.status === "fulfilled") setOverview(ov.value);
    else setError("个人配置需要登录后访问（或未启用加密主密钥）");
    if (ch.status === "fulfilled") setChannels(ch.value.channels);
    if (keys.status === "fulfilled") setCredentials(keys.value.credentials);
    if (pr.status === "fulfilled") setPrefs(pr.value.preferences);
  }, [locked]);

  useEffect(() => {
    void load();
  }, [load]);

  return (
    <main data-testid="settings-center" className="mx-auto max-w-[1400px] p-4 sm:p-6 lg:p-7">
      {locked === true && (
        <p data-testid="settings-guest-notice" className="mb-4 rounded-lg bg-amber-500/10 p-3 text-xs text-amber-700 dark:text-amber-300">
          个人配置中心受登录保护，请 <a href="/login?next=/settings" className="underline">登录以解锁</a> 推送渠道、API 凭证与偏好设置。
        </p>
      )}
      <SettingsOverviewHeader overview={overview} username={username} onRefresh={() => void load()} error={error} />
      <div className="mb-4 flex flex-wrap gap-1 border-b border-slate-200 dark:border-white/10">
        {TABS.map(([key, label]) => (
          <button
            key={key}
            type="button"
            data-testid={`settings-tab-${key}`}
            onClick={() => setTab(key)}
            className={`px-3 py-2 text-xs ${tab === key ? "border-b-2 border-blue-600 font-medium text-blue-600 dark:text-blue-400" : "text-slate-500"}`}
          >
            {label}
          </button>
        ))}
      </div>
      {tab === "channels" && <SettingsChannelsTab channels={channels} encryptionReady={Boolean(overview?.encryption_ready)} onChanged={() => void load()} />}
      {tab === "api_keys" && <SettingsApiKeysTab credentials={credentials} encryptionReady={Boolean(overview?.encryption_ready)} onChanged={() => void load()} />}
      {tab === "trading" && <SettingsTradingTab key={JSON.stringify(prefs.trading_defaults)} value={prefs.trading_defaults} onChanged={() => void load()} />}
      {tab === "alerts" && <SettingsAlertsTab key={JSON.stringify([prefs.alert_rules, prefs.digest_schedule])} alertRules={prefs.alert_rules} digestSchedule={prefs.digest_schedule} channels={channels.map((c) => c.channel)} onChanged={() => void load()} />}
      {tab === "ui" && <SettingsUiTab key={JSON.stringify(prefs.ui_preferences)} value={prefs.ui_preferences} onChanged={() => void load()} />}
    </main>
  );
}
