"use client";

import { useEffect, useState } from "react";
import { ApiError, fetchRuntimeConfig, type RuntimeConfig } from "@/lib/api";

/** U04: read-only runtime switches self-check card (whitelisted config only). */
export default function RuntimeConfigCard() {
  const [config, setConfig] = useState<RuntimeConfig | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    fetchRuntimeConfig()
      .then(setConfig)
      .catch((err) => setError(err instanceof ApiError ? `${err.code}: ${err.message}` : "unknown error"));
  }, []);

  return (
    <section
      data-testid="runtime-config-card"
      className="mb-4 rounded-xl border border-slate-200 p-3 dark:border-white/10"
    >
      <div className="mb-2 flex flex-wrap items-center gap-2">
        <h2 className="text-sm font-medium">运行时开关基线</h2>
        <span className="text-[11px] text-slate-500">只读 · 白名单脱敏</span>
      </div>
      {error && (
        <p data-testid="runtime-config-error" className="text-xs text-red-600 dark:text-red-400">
          {error}
        </p>
      )}
      {config && (
        <div className="flex flex-wrap gap-2 text-xs">
          <Badge label="版本" value={`v${config.app_version}`} />
          <Badge label="认证" value={config.auth_required ? "on" : "off"} />
          <Badge label="自动同步" value={config.auto_sync_enabled ? "on" : "off"} />
          <Badge label="同步巡检" value={config.auto_sync_quality_audit_enabled ? "on" : "off"} />
          <Badge label="摘要推送" value={config.watchlist_digest_telegram_enabled ? "on" : "off"} />
          <Badge label="实时报价" value={config.realtime_quotes_mode} />
          <Badge label="冷却后端" value={config.alert_cooldown_backend} />
          <Badge label="慢请求阈值" value={`${config.request_log_slow_ms}ms`} />
          <Badge label="限流" value={config.rate_limit_enabled ? "on" : "off"} />
        </div>
      )}
    </section>
  );
}

function Badge({ label, value }: { label: string; value: string }) {
  return (
    <span className="inline-flex items-center gap-1.5 rounded-full border border-slate-200 px-2.5 py-0.5 dark:border-white/10">
      <span className="text-slate-500">{label}</span>
      <span className="font-mono text-[11px] text-slate-700 dark:text-slate-200">{value}</span>
    </span>
  );
}
