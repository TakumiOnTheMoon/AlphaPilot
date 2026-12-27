"use client";

import { useState } from "react";
import {
  ApiError,
  exportSettingsPreferences,
  putSettingsPreference,
  type UserPreferences,
} from "@/lib/api";

export default function SettingsUiTab({
  value,
  onChanged,
}: {
  value: UserPreferences["ui_preferences"];
  onChanged: () => void;
}) {
  const [draft, setDraft] = useState(value);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function save() {
    setError(null);
    try {
      await putSettingsPreference("ui_preferences", draft);
      setNotice("界面与数据偏好已保存");
      onChanged();
    } catch (err) {
      setError(err instanceof ApiError ? `${err.code}: ${err.message}` : "保存失败");
    }
  }

  async function onExport() {
    setError(null);
    try {
      const res = await exportSettingsPreferences();
      const blob = new Blob([JSON.stringify(res, null, 2)], { type: "application/json" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "alphapilot_preferences.json";
      a.click();
      URL.revokeObjectURL(url);
      setNotice("非敏感偏好 JSON 已导出");
    } catch {
      setError("导出失败");
    }
  }

  return (
    <section data-testid="settings-ui-tab" className="space-y-3 text-xs">
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
        <label><span className="block text-slate-500">默认首页</span>
          <select data-testid="settings-ui-home" value={draft.default_home} onChange={(e) => setDraft((p) => ({ ...p, default_home: e.target.value }))} className="mt-1 w-full rounded border border-slate-300 px-2 py-1 dark:border-white/10 dark:bg-white/[0.04]">
            <option value="/today">今日驾驶舱 (/today)</option><option value="/">市场总览</option><option value="/portfolio">组合与账本</option><option value="/screener">多因子选股</option><option value="/watchlist">自选关注</option>
          </select>
        </label>
        <label><span className="block text-slate-500">主题模式</span>
          <select data-testid="settings-ui-theme" value={draft.theme} onChange={(e) => setDraft((p) => ({ ...p, theme: e.target.value as UserPreferences["ui_preferences"]["theme"] }))} className="mt-1 w-full rounded border border-slate-300 px-2 py-1 dark:border-white/10 dark:bg-white/[0.04]">
            <option value="system">跟随系统</option><option value="light">浅色</option><option value="dark">深色</option>
          </select>
        </label>
        <label><span className="block text-slate-500">数字小数位 (0~4)</span>
          <input type="number" min={0} max={4} data-testid="settings-ui-decimals" value={draft.decimal_places} onChange={(e) => setDraft((p) => ({ ...p, decimal_places: Number(e.target.value) }))} className="mt-1 w-full rounded border border-slate-300 px-2 py-1 tabular-nums dark:border-white/10 dark:bg-white/[0.04]" />
        </label>
        <label><span className="block text-slate-500">表格密度</span>
          <select data-testid="settings-ui-density" value={draft.table_density} onChange={(e) => setDraft((p) => ({ ...p, table_density: e.target.value as UserPreferences["ui_preferences"]["table_density"] }))} className="mt-1 w-full rounded border border-slate-300 px-2 py-1 dark:border-white/10 dark:bg-white/[0.04]">
            <option value="comfortable">舒适</option><option value="compact">紧凑</option>
          </select>
        </label>
      </div>
      <div className="flex flex-wrap gap-2">
        <button type="button" data-testid="settings-ui-save" onClick={() => void save()} className="rounded bg-slate-900 px-3 py-1 text-xs text-white dark:bg-slate-100 dark:text-slate-900">保存偏好</button>
        <button type="button" data-testid="settings-ui-export" onClick={() => void onExport()} className="rounded border border-slate-300 px-2.5 py-1 text-xs dark:border-white/10">导出非敏感偏好 JSON</button>
      </div>
      {notice && <p data-testid="settings-ui-notice" className="text-emerald-600">{notice}</p>}
      {error && <p className="text-red-600">{error}</p>}
    </section>
  );
}
