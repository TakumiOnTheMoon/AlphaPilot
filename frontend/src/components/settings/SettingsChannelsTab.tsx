"use client";

import { useState } from "react";
import {
  ApiError,
  deleteSettingsChannel,
  putSettingsChannel,
  testSettingsChannel,
  type SettingsChannelOut,
} from "@/lib/api";

function errText(err: unknown): string {
  return err instanceof ApiError ? `${err.code}: ${err.message}` : "请求失败";
}

export default function SettingsChannelsTab({
  channels,
  encryptionReady,
  onChanged,
}: {
  channels: SettingsChannelOut[];
  encryptionReady: boolean;
  onChanged: () => void;
}) {
  const [inputs, setInputs] = useState<Record<string, Record<string, string>>>({});
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const setValue = (channel: string, key: string, value: string) =>
    setInputs((prev) => ({ ...prev, [channel]: { ...(prev[channel] || {}), [key]: value } }));

  async function save(ch: SettingsChannelOut) {
    setError(null);
    setNotice(null);
    const cfg = inputs[ch.channel];
    const hasSecret = cfg && Object.values(cfg).some((v) => v.trim());
    try {
      await putSettingsChannel(ch.channel, {
        enabled: ch.enabled,
        ...(hasSecret ? { config: cfg } : {}),
      });
      setInputs((prev) => ({ ...prev, [ch.channel]: {} }));
      setNotice(`${ch.label} 已保存`);
      onChanged();
    } catch (err) {
      setError(errText(err));
    }
  }

  async function toggle(ch: SettingsChannelOut, enabled: boolean) {
    setError(null);
    try {
      await putSettingsChannel(ch.channel, { enabled });
      setNotice(`${ch.label} ${enabled ? "已启用" : "已停用"}`);
      onChanged();
    } catch (err) {
      setError(errText(err));
    }
  }

  async function test(ch: SettingsChannelOut) {
    setError(null);
    setNotice(null);
    try {
      const res = await testSettingsChannel(ch.channel);
      setNotice(`${ch.label} 测试${res.results[0]?.ok ? "成功" : "失败"}`);
      onChanged();
    } catch (err) {
      setError(errText(err));
    }
  }

  async function remove(ch: SettingsChannelOut) {
    setError(null);
    try {
      await deleteSettingsChannel(ch.channel);
      setNotice(`${ch.label} 凭证已删除`);
      onChanged();
    } catch (err) {
      setError(errText(err));
    }
  }

  return (
    <section data-testid="settings-channels-tab" className="space-y-3 text-xs">
      {!encryptionReady && (
        <p className="rounded-lg bg-amber-500/10 p-2 text-amber-700 dark:text-amber-300">
          未配置 SETTINGS_ENCRYPTION_KEY，当前仅可启停渠道，无法保存或修改加密凭证。
        </p>
      )}
      <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
        {channels.map((ch) => {
          const featured = ch.channel === "telegram" || ch.channel === "feishu";
          const cfg = inputs[ch.channel] || {};
          const fields = ch.channel === "telegram"
            ? [{ key: "bot_token", label: "Bot Token" }, { key: "chat_id", label: "Chat ID" }]
            : [{ key: "webhook_url", label: "Webhook URL" }, { key: "secret", label: "签名 Secret（可选）" }];
          return (
            <div key={ch.channel} data-testid={`settings-channel-${ch.channel}`} className={`rounded-lg border p-3 ${featured ? "border-blue-400/40 dark:border-blue-500/30" : "border-slate-200 dark:border-white/10"}`}>
              <div className="mb-2 flex items-center gap-2">
                <span className="font-medium">{ch.label}</span>
                {featured && <span className="rounded bg-blue-500/10 px-1.5 py-0.5 text-[10px] text-blue-600 dark:text-blue-300">重点</span>}
                <input type="checkbox" data-testid={`settings-channel-enabled-${ch.channel}`} checked={ch.enabled} onChange={(e) => void toggle(ch, e.target.checked)} className="ml-auto" />
                <span className={`rounded-full px-1.5 py-0.5 text-[10px] ${ch.configured ? "bg-emerald-500/10 text-emerald-600" : "bg-slate-500/10 text-slate-500"}`}>
                  {ch.configured ? `已配置 ${ch.masked_hint}` : "未配置"}
                </span>
              </div>
              {fields.map((field) => (
                <label key={field.key} className="mb-1.5 block">
                  <span className="text-[10px] text-slate-500">{field.label}</span>
                  <input
                    type="password"
                    data-testid={`settings-channel-input-${ch.channel}-${field.key}`}
                    value={cfg[field.key] || ""}
                    onChange={(e) => setValue(ch.channel, field.key, e.target.value)}
                    placeholder={ch.configured ? "留空保持不变" : "输入凭证"}
                    className="mt-0.5 w-full rounded border border-slate-300 px-2 py-1 dark:border-white/10 dark:bg-white/[0.04]"
                  />
                </label>
              ))}
              <div className="mt-2 flex flex-wrap items-center gap-1.5">
                <button type="button" data-testid={`settings-channel-save-${ch.channel}`} onClick={() => void save(ch)} className="rounded border border-slate-300 px-2 py-0.5 dark:border-white/10">保存</button>
                <button type="button" data-testid={`settings-channel-test-${ch.channel}`} disabled={!ch.configured} onClick={() => void test(ch)} className="rounded border border-slate-300 px-2 py-0.5 disabled:opacity-40 dark:border-white/10">测试连通性</button>
                <button type="button" data-testid={`settings-channel-delete-${ch.channel}`} disabled={!ch.configured} onClick={() => void remove(ch)} className="rounded border border-slate-300 px-2 py-0.5 text-rose-600 disabled:opacity-40 dark:border-white/10">删除</button>
                {ch.last_tested_at && (
                  <span className="ml-auto text-[10px] tabular-nums text-slate-500">
                    测试 {ch.last_test_ok ? "成功" : "失败"} · {new Date(ch.last_tested_at).toLocaleString()}
                  </span>
                )}
              </div>
            </div>
          );
        })}
      </div>
      {notice && <p data-testid="settings-channels-notice" className="text-emerald-600">{notice}</p>}
      {error && <p data-testid="settings-channels-error" className="text-red-600">{error}</p>}
    </section>
  );
}
