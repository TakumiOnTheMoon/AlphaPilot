"use client";

import type { SettingsOverviewOut } from "@/lib/api";

export default function SettingsOverviewHeader({
  overview,
  username,
  onRefresh,
  error,
}: {
  overview: SettingsOverviewOut | null;
  username?: string;
  onRefresh: () => void;
  error?: string | null;
}) {
  return (
    <section data-testid="settings-overview-header" className="mb-5 rounded-xl border border-slate-200 p-4 dark:border-white/10">
      <div className="flex flex-wrap items-center gap-3">
        <h1 className="text-xl font-semibold">设置中心</h1>
        <span className="text-xs text-slate-500">当前用户：{username || "登录后管理个人配置"}</span>
        <span
          data-testid="settings-encryption-badge"
          className={`rounded-full px-2.5 py-0.5 text-[11px] ${
            overview?.encryption_ready
              ? "bg-emerald-500/15 text-emerald-700 dark:text-emerald-300"
              : "bg-amber-500/15 text-amber-700 dark:text-amber-300"
          }`}
        >
          {overview?.encryption_ready ? "加密存储已就绪" : "SETTINGS_ENCRYPTION_KEY 未配置"}
        </span>
        <button
          type="button"
          data-testid="settings-refresh"
          onClick={onRefresh}
          className="ml-auto rounded border border-slate-300 px-2.5 py-1 text-xs dark:border-white/10"
        >
          刷新状态
        </button>
      </div>
      <div className="mt-2 flex flex-wrap gap-4 text-xs tabular-nums text-slate-500">
        <span>已启用渠道 {overview?.enabled_channels ?? 0}</span>
        <span>已配置渠道 {overview?.configured_channels ?? 0}</span>
        <span>外部 API 凭证 {overview?.enabled_api_credentials ?? 0}</span>
        <span>偏好完成 {overview?.preferences_completed ?? 0}/{overview?.preferences_total ?? 5}</span>
      </div>
      {error && <p data-testid="settings-overview-error" className="mt-2 text-xs text-amber-600">{error}</p>}
    </section>
  );
}
