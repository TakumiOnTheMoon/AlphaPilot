"use client";

import { useState } from "react";
import {
  ApiError,
  deleteSettingsApiKey,
  putSettingsApiKey,
  testSettingsApiKey,
  type SettingsApiKeyOut,
} from "@/lib/api";

function errText(err: unknown): string {
  return err instanceof ApiError ? `${err.code}: ${err.message}` : "请求失败";
}

export default function SettingsApiKeysTab({
  credentials,
  encryptionReady,
  onChanged,
}: {
  credentials: SettingsApiKeyOut[];
  encryptionReady: boolean;
  onChanged: () => void;
}) {
  const [drafts, setDrafts] = useState<Record<string, { provider?: string; base_url?: string; model_name?: string; secret?: string; enabled?: boolean }>>({});
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const get = (key: string) => drafts[key] || {};

  async function save(cred: SettingsApiKeyOut) {
    setError(null);
    try {
      await putSettingsApiKey(cred.service_key, get(cred.service_key));
      setDrafts((prev) => ({ ...prev, [cred.service_key]: {} }));
      setNotice(`${cred.service_key} 已保存`);
      onChanged();
    } catch (err) {
      setError(errText(err));
    }
  }

  async function test(cred: SettingsApiKeyOut) {
    setError(null);
    try {
      const res = await testSettingsApiKey(cred.service_key);
      setNotice(`${cred.service_key}：${res.detail}${res.status_code ? ` (${res.status_code})` : ""}`);
      onChanged();
    } catch (err) {
      setError(errText(err));
    }
  }

  async function remove(cred: SettingsApiKeyOut) {
    setError(null);
    try {
      await deleteSettingsApiKey(cred.service_key);
      setNotice(`${cred.service_key} 已删除`);
      onChanged();
    } catch (err) {
      setError(errText(err));
    }
  }

  return (
    <section data-testid="settings-api-keys-tab" className="space-y-3 text-xs">
      {!encryptionReady && (
        <p className="rounded-lg bg-amber-500/10 p-2 text-amber-700 dark:text-amber-300">
          未配置 SETTINGS_ENCRYPTION_KEY，无法保存 API 密钥。
        </p>
      )}
      {credentials.map((cred) => {
        const draft = get(cred.service_key);
        return (
          <div key={cred.service_key} data-testid={`settings-api-${cred.service_key}`} className="rounded-lg border border-slate-200 p-3 dark:border-white/10">
            <div className="mb-2 flex items-center gap-2">
              <span className="font-medium">{cred.service_key}</span>
              <span className={`rounded-full px-1.5 py-0.5 text-[10px] ${cred.configured ? "bg-emerald-500/10 text-emerald-600" : "bg-slate-500/10 text-slate-500"}`}>
                {cred.configured ? `已配置 ${cred.masked_hint}` : "未配置"}
              </span>
              <input type="checkbox" data-testid={`settings-api-enabled-${cred.service_key}`} checked={cred.enabled} onChange={(e) => setDrafts((p) => ({ ...p, [cred.service_key]: { ...get(cred.service_key), enabled: e.target.checked } }))} className="ml-auto" />
            </div>
            <div className="grid grid-cols-1 gap-2 sm:grid-cols-4">
              <label><span className="text-[10px] text-slate-500">Provider</span>
                <select data-testid={`settings-api-provider-${cred.service_key}`} value={draft.provider ?? cred.provider ?? "openai"} onChange={(e) => setDrafts((p) => ({ ...p, [cred.service_key]: { ...get(cred.service_key), provider: e.target.value } }))} className="mt-0.5 w-full rounded border border-slate-300 px-2 py-1 dark:border-white/10 dark:bg-white/[0.04]">
                  <option value="openai">openai</option><option value="anthropic">anthropic</option><option value="akshare">akshare</option><option value="custom">custom</option>
                </select>
              </label>
              <label><span className="text-[10px] text-slate-500">Base URL</span>
                <input data-testid={`settings-api-base-url-${cred.service_key}`} value={draft.base_url ?? cred.base_url} onChange={(e) => setDrafts((p) => ({ ...p, [cred.service_key]: { ...get(cred.service_key), base_url: e.target.value } }))} placeholder="https://..." className="mt-0.5 w-full rounded border border-slate-300 px-2 py-1 dark:border-white/10 dark:bg-white/[0.04]" />
              </label>
              <label><span className="text-[10px] text-slate-500">Model</span>
                <input data-testid={`settings-api-model-${cred.service_key}`} value={draft.model_name ?? cred.model_name} onChange={(e) => setDrafts((p) => ({ ...p, [cred.service_key]: { ...get(cred.service_key), model_name: e.target.value } }))} placeholder="模型名" className="mt-0.5 w-full rounded border border-slate-300 px-2 py-1 dark:border-white/10 dark:bg-white/[0.04]" />
              </label>
              <label><span className="text-[10px] text-slate-500">API Key</span>
                <input type="password" data-testid={`settings-api-secret-${cred.service_key}`} value={draft.secret ?? ""} onChange={(e) => setDrafts((p) => ({ ...p, [cred.service_key]: { ...get(cred.service_key), secret: e.target.value } }))} placeholder={cred.configured ? "留空保持不变" : "输入密钥"} className="mt-0.5 w-full rounded border border-slate-300 px-2 py-1 dark:border-white/10 dark:bg-white/[0.04]" />
              </label>
            </div>
            <div className="mt-2 flex flex-wrap items-center gap-1.5">
              <button type="button" data-testid={`settings-api-save-${cred.service_key}`} onClick={() => void save(cred)} className="rounded border border-slate-300 px-2 py-0.5 dark:border-white/10">保存</button>
              <button type="button" data-testid={`settings-api-test-${cred.service_key}`} disabled={!cred.configured} onClick={() => void test(cred)} className="rounded border border-slate-300 px-2 py-0.5 disabled:opacity-40 dark:border-white/10">测试</button>
              <button type="button" data-testid={`settings-api-delete-${cred.service_key}`} disabled={!cred.configured} onClick={() => void remove(cred)} className="rounded border border-slate-300 px-2 py-0.5 text-rose-600 disabled:opacity-40 dark:border-white/10">删除</button>
              {cred.last_tested_at && <span className="ml-auto text-[10px] tabular-nums text-slate-500">测试 {cred.last_test_ok ? "成功" : "失败"}</span>}
            </div>
          </div>
        );
      })}
      {notice && <p data-testid="settings-api-notice" className="text-emerald-600">{notice}</p>}
      {error && <p data-testid="settings-api-error" className="text-red-600">{error}</p>}
    </section>
  );
}
