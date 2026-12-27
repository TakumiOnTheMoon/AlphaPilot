"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import {
  ApiError,
  postNotificationDispatch,
  postSentinelEvaluate,
  type SentinelEvalResponse,
  type SentinelThresholds,
} from "@/lib/api";
import useUserPreferences from "@/hooks/useUserPreferences";
import useGuestLock from "@/hooks/useGuestLock";

const STORAGE_KEY = "alphapilot.sentinel.thresholds.v1";

const DEFAULT_THRESHOLDS: SentinelThresholds = {
  drift_threshold: 0.05,
  confluence_min: 4,
  drawdown_threshold: 0.15,
  volatility_threshold: 0.25,
};

const SEVERITY_STYLE: Record<string, string> = {
  critical: "bg-rose-500/10 text-rose-700 dark:text-rose-300",
  warning: "bg-amber-500/10 text-amber-700 dark:text-amber-300",
  info: "bg-slate-500/10 text-slate-600 dark:text-slate-300",
};

function errText(err: unknown): string {
  return err instanceof ApiError ? `${err.code}: ${err.message}` : "unknown error";
}

/** U16: 4-rule sentinel monitor with dry-run, severity badges and dispatch. */
export default function AlertRulesPanel() {
  const [thresholds, setThresholds] = useState<SentinelThresholds>(DEFAULT_THRESHOLDS);
  const [result, setResult] = useState<SentinelEvalResponse | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const prefs = useUserPreferences();
  const { locked } = useGuestLock();

  useEffect(() => {
    if (!prefs) return;
    const r = prefs.alert_rules;
    setThresholds((p) => ({
      ...p,
      drift_threshold: r.drift_threshold,
      confluence_min: r.confluence_min,
      drawdown_threshold: r.drawdown_threshold,
    }));
  }, [prefs]);

  useEffect(() => {
    try {
      const raw = window.localStorage.getItem(STORAGE_KEY);
      if (raw) setThresholds({ ...DEFAULT_THRESHOLDS, ...(JSON.parse(raw) as Partial<SentinelThresholds>) });
    } catch {
      // Ignore unavailable or malformed localStorage.
    }
  }, []);

  function update(key: keyof SentinelThresholds, value: number) {
    const next = { ...thresholds, [key]: value };
    setThresholds(next);
    try {
      window.localStorage.setItem(STORAGE_KEY, JSON.stringify(next));
    } catch {
      // Ignore storage quota errors.
    }
  }

  async function onDryRun() {
    if (locked === true) return;
    setBusy(true);
    setError(null);
    try {
      setResult(
        await postSentinelEvaluate({
          drift_threshold: thresholds.drift_threshold,
          confluence_min: thresholds.confluence_min,
          drawdown_threshold: thresholds.drawdown_threshold,
          volatility_threshold: thresholds.volatility_threshold,
        }),
      );
    } catch (err) {
      setError(errText(err));
    } finally {
      setBusy(false);
    }
  }

  async function onPush() {
    if (!result || locked === true) return;
    setBusy(true);
    setError(null);
    try {
      await postNotificationDispatch({
        kind: "custom",
        channels: [],
        title: "AlphaPilot 哨兵预警摘要",
        markdown_body: result.markdown_summary,
      });
      setNotice("哨兵命中摘要已推送至已启用渠道");
    } catch (err) {
      setError(errText(err));
    } finally {
      setBusy(false);
    }
  }

  const cards: { key: keyof SentinelThresholds; label: string; rule: string; step: number; max: number }[] = [
    { key: "drift_threshold", label: "持仓偏离阈值", rule: "portfolio_drift", step: 0.01, max: 1 },
    { key: "confluence_min", label: "多头共振最小数", rule: "confluence_surge", step: 1, max: 5 },
    { key: "drawdown_threshold", label: "组合回撤阈值", rule: "drawdown_breach", step: 0.01, max: 1 },
    { key: "volatility_threshold", label: "年化波动率阈值", rule: "drawdown_breach", step: 0.01, max: 1 },
  ];
  return (
    <section
      data-testid="alert-rules-panel"
      className="mb-6 rounded-xl border border-slate-200 p-4 dark:border-white/10"
    >
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <h2 className="text-lg font-medium">哨兵预警规则</h2>
        <span className="text-xs text-slate-500">4 类规则 · Dry-Run 零副作用 · 阈值本地保存</span>
        {locked === true && (
          <Link href="/login?next=/diagnostics" className="ml-auto text-xs text-amber-600 underline">登录以解锁试运行与推送</Link>
        )}
        <button
          type="button"
          data-testid="sentinel-dry-run"
          disabled={busy || locked === true}
          onClick={() => void onDryRun()}
          className="ml-auto rounded bg-slate-900 px-3 py-1 text-xs text-white disabled:opacity-40 dark:bg-slate-100 dark:text-slate-900"
        >
          试运行评估（Dry Run）
        </button>
      </div>
      <div className="mb-3 grid grid-cols-2 gap-2 sm:grid-cols-4">
        {cards.map((card) => (
          <label key={card.key} className="rounded-lg border border-slate-200 p-2 text-xs dark:border-white/10">
            <span className="block text-slate-500">{card.label}</span>
            <span className="block text-[10px] text-slate-400">{card.rule}</span>
            <input
              type="number"
              data-testid={`sentinel-threshold-${card.key}`}
              min={0}
              max={card.max}
              step={card.step}
              value={thresholds[card.key]}
              onChange={(e) => update(card.key, Number(e.target.value))}
              className="mt-1 w-full rounded border border-slate-300 px-1.5 py-0.5 tabular-nums dark:border-white/10 dark:bg-white/[0.04]"
            />
          </label>
        ))}
      </div>
      {result && (
        <div data-testid="sentinel-trigger-list">
          <div className="mb-2 flex items-center gap-2 text-xs">
            <span className="tabular-nums text-slate-500">
              评估 {result.evaluated_count} 只 · 命中 {result.triggers.length} 条
            </span>
            <button
              type="button"
              data-testid="sentinel-push-digest"
              disabled={busy || result.triggers.length === 0}
              onClick={() => void onPush()}
              className="rounded border border-slate-300 px-2 py-0.5 text-xs disabled:opacity-40 dark:border-white/10"
            >
              推送当前命中摘要
            </button>
          </div>
          {result.triggers.length === 0 ? (
            <p className="text-xs text-slate-500">当前无规则命中。</p>
          ) : (
            <ul className="space-y-1 text-xs">
              {result.triggers.map((t) => (
                <li key={t.cooldown_key} className="flex flex-wrap items-center gap-2 rounded border border-slate-100 px-2 py-1 dark:border-white/5">
                  <span className={`rounded-full px-1.5 py-0.5 text-[10px] ${SEVERITY_STYLE[t.severity] ?? SEVERITY_STYLE.info}`}>
                    {t.severity}
                  </span>
                  <span className="font-medium">{t.title}</span>
                  <span className="text-slate-500 tabular-nums">{t.summary}</span>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
      {error && <p data-testid="sentinel-error" className="mt-2 text-xs text-red-600">{error}</p>}
      {notice && <p data-testid="sentinel-notice" className="mt-2 text-xs text-emerald-600">{notice}</p>}
    </section>
  );
}

