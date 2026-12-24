"use client";

import { useCallback, useEffect, useState } from "react";
import { Badge, SectionCard, primaryButtonClass } from "@/components/Ui";
import {
  ApiError,
  fetchNotificationStatus,
  sendNotificationTest,
  type NotificationStatusResponse,
} from "@/lib/api";

function errText(err: unknown): string {
  return err instanceof ApiError ? `${err.code}: ${err.message}` : "unknown error";
}

const STATE_LABEL: Record<string, string> = {
  disabled: "未启用",
  ready: "已就绪",
  incomplete: "配置不完整",
};

/** Phase U Stage 2: Telegram notification channel status + test send button on /system. */
export default function NotificationStatusCard() {
  const [status, setStatus] = useState<NotificationStatusResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      setStatus(await fetchNotificationStatus());
      setError(null);
    } catch (err) {
      setError(errText(err));
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  async function onTest() {
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const res = await sendNotificationTest();
      setNotice(res.message || "测试通知已发送");
    } catch (err) {
      setError(errText(err));
    } finally {
      setBusy(false);
    }
  }

  const ready = status?.state === "ready";
  return (
    <SectionCard
      data-testid="notification-status-card"
      title="通知通道（Telegram）"
      subtitle="可选实时告警与盘后同步摘要推送；默认关闭，不含密钥回显。"
      actions={
        <button
          type="button"
          data-testid="notification-test-button"
          onClick={() => void onTest()}
          disabled={busy || !ready}
          className={primaryButtonClass}
        >
          {busy ? "发送中…" : "发送测试通知"}
        </button>
      }
    >
      {error && (
        <p data-testid="notification-error" className="mb-2 text-xs text-amber-600 dark:text-amber-400">
          {error}
        </p>
      )}
      {notice && (
        <p data-testid="notification-notice" className="mb-2 text-xs text-blue-600 dark:text-blue-400">
          {notice}
        </p>
      )}
      {status ? (
        <div className="grid grid-cols-2 gap-2 text-xs sm:grid-cols-4">
          <div className="rounded-lg border border-slate-200 p-2 dark:border-white/10">
            <div className="text-slate-500">Telegram 通知</div>
            <div data-testid="notification-state-badge" className="mt-1 font-semibold">
              <Badge tone={ready ? "down" : status.enabled ? "warn" : "muted"}>
                {STATE_LABEL[status.state] ?? status.state}
              </Badge>
            </div>
          </div>
          <div className="rounded-lg border border-slate-200 p-2 dark:border-white/10">
            <div className="text-slate-500">Bot Token</div>
            <div data-testid="notification-token-state" className="mt-1 font-semibold">
              {status.token_configured ? "已配置" : "未配置"}
            </div>
          </div>
          <div className="rounded-lg border border-slate-200 p-2 dark:border-white/10">
            <div className="text-slate-500">Chat ID</div>
            <div data-testid="notification-chat-state" className="mt-1 font-semibold">
              {status.chat_id_configured ? "已配置" : "未配置"}
            </div>
          </div>
          <div className="rounded-lg border border-slate-200 p-2 dark:border-white/10">
            <div className="text-slate-500">告警通知冷却</div>
            <div className="mt-1 font-semibold tabular-nums">
              {status.alert_cooldown_minutes} 分钟
            </div>
          </div>
        </div>
      ) : (
        !error && <p className="text-xs text-slate-500">通知通道状态加载中…</p>
      )}
    </SectionCard>
  );
}
