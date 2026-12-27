"use client";

import { useCallback, useEffect, useState } from "react";
import {
  ApiError,
  fetchNotificationChannels,
  postNotificationDispatch,
  postNotificationTest,
  type DeliveryResultOut,
  type NotificationChannelStatus,
} from "@/lib/api";

const CHANNEL_LABELS: Record<string, string> = {
  telegram: "Telegram",
  feishu: "飞书 Feishu",
  dingtalk: "钉钉 DingTalk",
  wecom: "企业微信 WeCom",
  discord: "Discord",
  slack: "Slack",
  webhook: "通用 Webhook",
};

function errText(err: unknown): string {
  return err instanceof ApiError ? `${err.code}: ${err.message}` : "unknown error";
}

/** U15: secret-free 7-channel notification center (status, test send and broadcast). */
export default function NotificationChannelsPanel() {
  const [channels, setChannels] = useState<NotificationChannelStatus[]>([]);
  const [selected, setSelected] = useState<string[]>([]);
  const [receipts, setReceipts] = useState<Record<string, DeliveryResultOut>>({});
  const [kind, setKind] = useState<"digest" | "rebalance" | "custom">("digest");
  const [symbols, setSymbols] = useState("");
  const [body, setBody] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const res = await fetchNotificationChannels();
      const list = Array.isArray(res.channels) ? res.channels : [];
      setChannels(list);
      setSelected((prev) =>
        prev.length
          ? prev.filter((c) => list.some((x) => x.channel === c && x.enabled && x.configured))
          : list.filter((c) => c.enabled && c.configured).map((c) => c.channel),
      );
    } catch (err) {
      setError(errText(err));
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  async function onTest(channel: string) {
    setBusy(true);
    setError(null);
    try {
      const res = await postNotificationTest([channel]);
      const first = res.results[0];
      if (first) setReceipts((prev) => ({ ...prev, [channel]: first }));
      setNotice(first?.ok ? `${CHANNEL_LABELS[channel]} 测试发送成功` : `${CHANNEL_LABELS[channel]} 测试未送达`);
    } catch (err) {
      setError(errText(err));
    } finally {
      setBusy(false);
    }
  }

  async function onDispatch() {
    setBusy(true);
    setError(null);
    try {
      const parsed = symbols
        .split(/[,，\s]+/)
        .map((s) => Number(s.trim()))
        .filter((n) => Number.isInteger(n) && n > 0);
      const res = await postNotificationDispatch({
        kind,
        channels: selected,
        symbols: parsed.length >= 2 ? parsed : undefined,
        markdown_body: kind === "custom" ? body : undefined,
      });
      res.results.forEach((r) => setReceipts((prev) => ({ ...prev, [r.channel]: r })));
      setNotice(`已分发「${res.message.title}」至 ${selected.length} 个渠道`);
    } catch (err) {
      setError(errText(err));
    } finally {
      setBusy(false);
    }
  }

  function toggleChannel(channel: string) {
    setSelected((prev) =>
      prev.includes(channel) ? prev.filter((c) => c !== channel) : [...prev, channel],
    );
  }

  return (
    <section
      data-testid="notification-channels-panel"
      className="mb-6 rounded-xl border border-slate-200 p-4 dark:border-white/10"
    >
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <h2 className="text-lg font-medium">多渠道推送中心</h2>
        <span className="text-xs text-slate-500">7 大渠道 · 状态脱敏 · 默认全部关闭</span>
        <button
          type="button"
          data-testid="notification-refresh"
          onClick={() => void load()}
          className="ml-auto rounded border border-slate-300 px-2 py-1 text-xs dark:border-white/10"
        >
          刷新状态
        </button>
      </div>

      <div data-testid="notification-channel-cards" className="mb-3 grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-4">
        {channels.map((ch) => {
          const ready = ch.enabled && ch.configured;
          const receipt = receipts[ch.channel];
          return (
            <div key={ch.channel} data-testid={`notification-card-${ch.channel}`} className="rounded-lg border border-slate-200 p-2 text-xs dark:border-white/10">
              <div className="flex items-center justify-between gap-1">
                <label className="flex items-center gap-1.5 font-medium">
                  <input
                    type="checkbox"
                    data-testid={`notification-select-${ch.channel}`}
                    checked={selected.includes(ch.channel)}
                    disabled={!ready}
                    onChange={() => toggleChannel(ch.channel)}
                  />
                  {CHANNEL_LABELS[ch.channel] ?? ch.channel}
                </label>
                <span
                  className={`rounded-full px-1.5 py-0.5 text-[10px] ${
                    ready
                      ? "bg-emerald-100 text-emerald-700 dark:bg-emerald-500/15 dark:text-emerald-300"
                      : "bg-slate-100 text-slate-500 dark:bg-white/[0.06]"
                  }`}
                >
                  {ready ? "已启用" : ch.configured ? "未启用" : "未配置"}
                </span>
              </div>
              <div className="mt-1 flex items-center gap-2 text-[10px] text-slate-500">
                <span>enabled={String(ch.enabled)}</span>
                <span>configured={String(ch.configured)}</span>
              </div>
              {ready && (
                <button
                  type="button"
                  data-testid={`notification-test-${ch.channel}`}
                  disabled={busy}
                  onClick={() => void onTest(ch.channel)}
                  className="mt-1.5 rounded border border-slate-300 px-2 py-0.5 text-[11px] hover:bg-slate-100 disabled:opacity-40 dark:border-white/10 dark:hover:bg-white/[0.06]"
                >
                  发送测试
                </button>
              )}
              {receipt && (
                <p
                  data-testid={`notification-receipt-${ch.channel}`}
                  className={`mt-1 text-[10px] tabular-nums ${
                    receipt.ok ? "text-emerald-600 dark:text-emerald-400" : "text-amber-600 dark:text-amber-400"
                  }`}
                >
                  {receipt.ok ? "成功" : receipt.error_code ?? "失败"} · {receipt.status_code ?? "—"} · {receipt.duration_ms}ms
                </p>
              )}
            </div>
          );
        })}
      </div>

      <div className="flex flex-wrap items-center gap-2 text-xs">
        <select
          data-testid="notification-dispatch-kind"
          aria-label="推送内容类型"
          value={kind}
          onChange={(e) => setKind(e.target.value as "digest" | "rebalance" | "custom")}
          className="rounded border border-slate-300 px-2 py-1 dark:border-white/10 dark:bg-white/[0.04]"
        >
          <option value="digest">当前巡检摘要</option>
          <option value="rebalance">调仓计划摘要</option>
          <option value="custom">自定义研究摘要</option>
        </select>
        <input
          data-testid="notification-symbols"
          value={symbols}
          onChange={(e) => setSymbols(e.target.value)}
          placeholder="标的 ID（逗号分隔，可选）"
          className="w-44 rounded border border-slate-300 px-2 py-1 dark:border-white/10 dark:bg-white/[0.04]"
        />
        {kind === "custom" && (
          <input
            data-testid="notification-body"
            value={body}
            onChange={(e) => setBody(e.target.value)}
            placeholder="自定义 Markdown 摘要"
            className="w-56 rounded border border-slate-300 px-2 py-1 dark:border-white/10 dark:bg-white/[0.04]"
          />
        )}
        <button
          type="button"
          data-testid="notification-dispatch"
          disabled={busy || selected.length === 0}
          onClick={() => void onDispatch()}
          className="rounded bg-slate-900 px-3 py-1 text-xs text-white disabled:opacity-40 dark:bg-slate-100 dark:text-slate-900"
        >
          一键分发 ({selected.length})
        </button>
      </div>
      {error && <p data-testid="notification-error" className="mt-2 text-xs text-red-600 dark:text-red-400">{error}</p>}
      {notice && <p data-testid="notification-notice" className="mt-2 text-xs text-emerald-600 dark:text-emerald-400">{notice}</p>}
    </section>
  );
}

