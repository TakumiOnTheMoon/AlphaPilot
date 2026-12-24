"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { EmptyState, ErrorState, LoadingState, QualityBadge } from "@/components/StateViews";
import AuthRequiredNotice from "@/components/AuthRequiredNotice";
import {
  ApiError,
  createAlertRule,
  deleteAlertRule,
  evaluateAlerts,
  fetchAlertEvents,
  fetchAlertRules,
  fetchAuthMe,
  fetchSecurities,
  markAlertEventRead,
  patchAlertRule,
  type AlertEvent,
  type AlertRule,
  type AlertRuleType,
  type AuthMe,
  type EvaluateResponse,
  type SecuritySummary,
} from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import {
  ALERT_RULE_LABELS,
  ALERT_RULE_TYPES,
  ALERT_SECONDARY_LABELS,
  ALERT_THRESHOLD_LABELS,
  buildAlertRulePayload,
  validateAlertRuleForm,
  type AlertFormErrors,
  type AlertRuleFormValues,
} from "@/lib/alert-form";

type LoadState = "loading" | "ok" | "error";

function initialForm(): AlertRuleFormValues {
  return {
    name: "",
    rule_type: "PRICE_ABOVE",
    security_id: "",
    threshold: "",
    secondary: "",
    cooldown_minutes: "60",
  };
}

function errText(err: unknown): string {
  return err instanceof ApiError ? `${err.code}: ${err.message}` : "unknown error";
}

export default function AlertsPage() {
  const [state, setState] = useState<LoadState>("loading");
  const [error, setError] = useState<string | null>(null);
  const [rules, setRules] = useState<AlertRule[]>([]);
  const [events, setEvents] = useState<AlertEvent[]>([]);
  const [unreadTotal, setUnreadTotal] = useState(0);
  const [securities, setSecurities] = useState<SecuritySummary[]>([]);
  const [form, setForm] = useState<AlertRuleFormValues>(initialForm);
  const [formErrors, setFormErrors] = useState<AlertFormErrors>({});
  const [notice, setNotice] = useState<string | null>(null);
  const [evalResult, setEvalResult] = useState<EvaluateResponse | null>(null);
  const [onlyUnread, setOnlyUnread] = useState(false);
  const [busy, setBusy] = useState(false);
  const [auth, setAuth] = useState<AuthMe | null>(null);

  const load = useCallback(async () => {
    setState("loading");
    setError(null);
    try {
      const [r, e, u, s, me] = await Promise.all([
        fetchAlertRules(),
        fetchAlertEvents({ is_read: onlyUnread ? false : undefined, limit: 100 }),
        fetchAlertEvents({ is_read: false, limit: 1 }),
        fetchSecurities({ limit: 200 }).catch(() => ({ items: [] as SecuritySummary[] })),
        fetchAuthMe().catch(() => null),
      ]);
      setRules(r);
      setEvents(e.items);
      setUnreadTotal(u.total);
      setSecurities(s.items);
      setAuth(me);
      setState("ok");
    } catch (err) {
      setError(errText(err));
      setState("error");
    }
  }, [onlyUnread]);

  useEffect(() => {
    void load();
  }, [load]);

  // Phase P: prefill security_id from `?symbol=` (screener / detail "新建告警" link).
  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const symbol = params.get("symbol");
    if (symbol && /^\d+$/.test(symbol)) {
      setForm((prev) => ({ ...prev, security_id: symbol }));
    }
  }, []);

  const locked = Boolean(auth?.auth_required && !auth.authenticated);

  function setField<K extends keyof AlertRuleFormValues>(key: K, value: AlertRuleFormValues[K]) {
    setForm((prev) => ({ ...prev, [key]: value }));
    setFormErrors((prev) => ({ ...prev, [key]: undefined }));
  }

  async function onCreateRule() {
    const errors = validateAlertRuleForm(form);
    if (Object.keys(errors).length > 0) {
      setFormErrors(errors);
      setNotice(null);
      return;
    }
    setBusy(true);
    setFormErrors({});
    setNotice(null);
    try {
      await createAlertRule(buildAlertRulePayload(form));
      setForm(initialForm());
      await load();
      setNotice("规则已创建（仅观察提醒，不触发交易或账本修改）。");
    } catch (err) {
      setNotice(errText(err));
    } finally {
      setBusy(false);
    }
  }

  async function onToggleRule(rule: AlertRule) {
    setBusy(true);
    try {
      await patchAlertRule(rule.id, { enabled: !rule.enabled });
      await load();
    } catch (err) {
      setError(errText(err));
    } finally {
      setBusy(false);
    }
  }

  async function onDeleteRule(rule: AlertRule) {
    if (!window.confirm(`确认删除规则「${rule.name}」？历史提醒事件会保留。`)) return;
    setBusy(true);
    try {
      await deleteAlertRule(rule.id);
      await load();
    } catch (err) {
      setError(errText(err));
    } finally {
      setBusy(false);
    }
  }

  async function onEvaluate() {
    setBusy(true);
    setNotice(null);
    try {
      setEvalResult(await evaluateAlerts());
      await load();
    } catch (err) {
      setNotice(errText(err));
    } finally {
      setBusy(false);
    }
  }

  async function onMarkRead(event: AlertEvent) {
    setBusy(true);
    try {
      await markAlertEventRead(event.id);
      await load();
    } catch (err) {
      setError(errText(err));
    } finally {
      setBusy(false);
    }
  }


  return (
    <main className="mx-auto max-w-[1400px] p-4 sm:p-6 lg:p-7">
      <div className="mb-4 flex flex-wrap items-center gap-3">
        <h1 className="text-xl font-semibold">提醒中心</h1>
        <span className="rounded bg-amber-100 px-2 py-0.5 text-xs font-medium text-amber-800 dark:bg-amber-900 dark:text-amber-200">
          Mock Data · 仅提醒不交易
        </span>
        <span className="text-xs text-slate-500">未读 {unreadTotal}</span>
      </div>
      <p className="mb-4 text-xs text-slate-500">
        规则仅基于已披露 Mock 行情做只读观察（按 disclosed_at 防未来函数），站内通知 + 日志适配，不含 SMTP/Telegram/Webhook 外部推送。
      </p>
      {locked && <AuthRequiredNotice what="提醒规则、扫描与站内已读操作" />}

      {state === "loading" && <LoadingState />}
      {state === "error" && <ErrorState message={error ?? "unknown"} onRetry={() => void load()} />}

      {state === "ok" && (
        <>
          <section className="mb-6">
            <div className="mb-2 flex flex-wrap items-center gap-2">
              <h2 className="text-lg font-medium">观察规则</h2>
              {!locked && (
                <button
                  type="button"
                  onClick={() => void onEvaluate()}
                  disabled={busy}
                  className="ml-auto rounded bg-slate-900 px-3 py-1.5 text-xs text-white disabled:opacity-40 dark:bg-slate-100 dark:text-slate-900"
                >
                  一键执行扫描
                </button>
              )}
            </div>
            {evalResult && (
              <div data-testid="evaluate-result" className="mb-3 rounded border border-slate-200 p-2 text-xs dark:border-white/10">
                job={evalResult.job_status} · 扫描规则 {evalResult.rules_scanned} · 新触发 {evalResult.triggered} ·
                冷却跳过 {evalResult.skipped_cooldown} · 重复跳过 {evalResult.skipped_duplicate}（Mock Data）
              </div>
            )}
            {notice && <p className="mb-2 text-xs text-amber-600 dark:text-amber-400">{notice}</p>}

            {!locked && (
            <form
              data-testid="alert-rule-form"
              onSubmit={(e) => {
                e.preventDefault();
                void onCreateRule();
              }}
              className="mb-4 rounded-xl border border-slate-200 p-4 dark:border-white/10"
            >
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-4 lg:grid-cols-7">
                <AlertField label="规则名称" error={formErrors.name}>
                  <input
                    value={form.name}
                    onChange={(e) => setField("name", e.target.value)}
                    placeholder="例如 浦发上破10"
                    className="w-full rounded border border-slate-300 px-2 py-1.5 text-sm dark:border-white/10 dark:bg-white/[0.04]"
                  />
                </AlertField>
                <AlertField label="规则类型">
                  <select
                    value={form.rule_type}
                    onChange={(e) => setField("rule_type", e.target.value as AlertRuleType)}
                    className="w-full rounded border border-slate-300 px-2 py-1.5 text-sm dark:border-white/10 dark:bg-white/[0.04]"
                  >
                    {ALERT_RULE_TYPES.map((t) => (
                      <option key={t} value={t}>
                        {ALERT_RULE_LABELS[t]}
                      </option>
                    ))}
                  </select>
                </AlertField>
                <AlertField label="标的" error={formErrors.security_id}>
                  <select
                    value={form.security_id}
                    onChange={(e) => setField("security_id", e.target.value)}
                    disabled={form.rule_type === "QUALITY_ALERT"}
                    className="w-full rounded border border-slate-300 px-2 py-1.5 text-sm disabled:opacity-40 dark:border-white/10 dark:bg-white/[0.04]"
                  >
                    <option value="">{form.rule_type === "QUALITY_ALERT" ? "全局范围" : "选择标的…"}</option>
                    {securities.map((s) => (
                      <option key={s.security_id} value={s.security_id}>
                        {s.code} {s.name}
                      </option>
                    ))}
                  </select>
                </AlertField>
                <AlertField
                  label={ALERT_THRESHOLD_LABELS[form.rule_type]}
                  error={formErrors.threshold}
                >
                  <input
                    inputMode="decimal"
                    value={form.threshold}
                    onChange={(e) => setField("threshold", e.target.value)}
                    disabled={form.rule_type === "QUALITY_ALERT"}
                    placeholder={
                      form.rule_type === "QUALITY_ALERT"
                        ? "不适用"
                        : form.rule_type === "MA_CROSS"
                          ? "例如 20"
                          : form.rule_type === "VOLUME_SPIKE"
                            ? "例如 2.0"
                            : "例如 10"
                    }
                    className="w-full rounded border border-slate-300 px-2 py-1.5 text-sm disabled:opacity-40 dark:border-white/10 dark:bg-white/[0.04]"
                  />
                </AlertField>
                <AlertField
                  label={
                    ALERT_SECONDARY_LABELS[form.rule_type] ?? "扩展参数（MA_CROSS / VOLUME_SPIKE 使用）"
                  }
                  error={formErrors.secondary}
                >
                  <input
                    inputMode="numeric"
                    data-testid="alert-secondary"
                    value={form.secondary}
                    onChange={(e) => setField("secondary", e.target.value)}
                    disabled={!ALERT_SECONDARY_LABELS[form.rule_type]}
                    placeholder={
                      form.rule_type === "MA_CROSS"
                        ? "例如 5"
                        : form.rule_type === "VOLUME_SPIKE"
                          ? "例如 5"
                          : "不适用"
                    }
                    className="w-full rounded border border-slate-300 px-2 py-1.5 text-sm disabled:opacity-40 dark:border-white/10 dark:bg-white/[0.04]"
                  />
                </AlertField>
                <AlertField label="冷却期(分钟)" error={formErrors.cooldown_minutes}>
                  <input
                    inputMode="numeric"
                    value={form.cooldown_minutes}
                    onChange={(e) => setField("cooldown_minutes", e.target.value)}
                    className="w-full rounded border border-slate-300 px-2 py-1.5 text-sm dark:border-white/10 dark:bg-white/[0.04]"
                  />
                </AlertField>
              </div>
              <button
                type="submit"
                disabled={busy}
                className="mt-3 rounded bg-slate-900 px-4 py-1.5 text-sm text-white disabled:opacity-40 dark:bg-slate-100 dark:text-slate-900"
              >
                新增规则
              </button>
            </form>
            )}


            {rules.length === 0 ? (
              <EmptyState message="暂无观察规则" hint="使用上方表单新增规则，再点击「一键执行扫描」。" />
            ) : (
              <div className="overflow-x-auto rounded-xl border border-slate-200 dark:border-white/10">
                <table className="w-full text-sm">
                  <thead className="bg-slate-50 text-left text-slate-500 dark:bg-white/[0.04]">
                    <tr>
                      <th className="px-3 py-2">名称</th>
                      <th className="px-3 py-2">类型</th>
                      <th className="px-3 py-2">标的</th>
                      <th className="px-3 py-2">参数</th>
                      <th className="px-3 py-2">冷却</th>
                      <th className="px-3 py-2">状态</th>
                      <th className="px-3 py-2 text-right">操作</th>
                    </tr>
                  </thead>
                  <tbody>
                    {rules.map((r) => (
                      <tr key={r.id} className="border-t border-slate-100 dark:border-white/[0.06]">
                        <td className="px-3 py-2">{r.name}</td>
                        <td className="px-3 py-2">{ALERT_RULE_LABELS[r.rule_type]}</td>
                        <td className="px-3 py-2">
                          {r.security_id ? (
                            <Link href={`/securities/${r.security_id}`} className="hover:underline">
                              #{r.security_id}
                            </Link>
                          ) : (
                            "全局"
                          )}
                        </td>
                        <td className="px-3 py-2 font-mono text-xs">{JSON.stringify(r.params)}</td>
                        <td className="px-3 py-2">{r.cooldown_minutes}m</td>
                        <td className="px-3 py-2">
                          <span className={r.enabled ? "text-green-600" : "text-slate-400"}>
                            {r.enabled ? "启用" : "停用"}
                          </span>
                        </td>
                        <td className="px-3 py-2 text-right">
                          {!locked && (
                            <>
                              <button
                                type="button"
                                onClick={() => void onToggleRule(r)}
                                disabled={busy}
                                className="mr-2 rounded border border-slate-300 px-2 py-0.5 text-xs hover:bg-slate-100 disabled:opacity-40 dark:border-white/10 dark:hover:bg-white/[0.06]"
                              >
                                {r.enabled ? "停用" : "启用"}
                              </button>
                              <button
                                type="button"
                                onClick={() => void onDeleteRule(r)}
                                disabled={busy}
                                className="rounded border border-slate-300 px-2 py-0.5 text-xs hover:bg-slate-100 disabled:opacity-40 dark:border-white/10 dark:hover:bg-white/[0.06]"
                              >
                                删除规则
                              </button>
                            </>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>



          <section>
            <div className="mb-2 flex flex-wrap items-center gap-2">
              <h2 className="text-lg font-medium">站内通知（{events.length}）</h2>
              <label className="text-xs text-slate-500">
                <input
                  type="checkbox"
                  checked={onlyUnread}
                  onChange={(e) => setOnlyUnread(e.target.checked)}
                  className="mr-1"
                />
                仅未读
              </label>
            </div>
            {events.length === 0 ? (
              <EmptyState message="暂无站内通知" hint="新增规则后点击「一键执行扫描」生成提醒。" />
            ) : (
              <div className="space-y-2">
                {events.map((ev) => (
                  <article
                    key={ev.id}
                    data-testid="alert-event"
                    className={`rounded-lg border p-3 text-sm ${
                      ev.is_read
                        ? "border-slate-200 opacity-75 dark:border-white/[0.06]"
                        : "border-amber-300 dark:border-amber-800"
                    }`}
                  >
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-semibold">{ev.rule_name}</span>
                      {!ev.is_read && (
                        <span className="rounded bg-red-100 px-1.5 py-0.5 text-[10px] text-red-700 dark:bg-red-900 dark:text-red-200">
                          未读
                        </span>
                      )}
                      <span className="text-xs text-slate-500">{formatDateTime(ev.triggered_at)}</span>
                      {ev.security_id && (
                        <Link href={`/securities/${ev.security_id}`} className="text-xs hover:underline">
                          标的 #{ev.security_id}
                        </Link>
                      )}
                      {!ev.is_read && !locked && (
                        <button
                          type="button"
                          onClick={() => void onMarkRead(ev)}
                          disabled={busy}
                          className="ml-auto rounded border border-slate-300 px-2 py-0.5 text-xs hover:bg-slate-100 disabled:opacity-40 dark:border-white/10 dark:hover:bg-white/[0.06]"
                        >
                          标为已读
                        </button>
                      )}
                    </div>
                    <p className="mt-1">{ev.message}</p>
                    <div className="mt-2 overflow-x-auto">
                      <table className="w-full text-left font-mono text-[11px] text-slate-500">
                        <thead>
                          <tr>
                            <th className="pr-2">source</th>
                            <th className="pr-2">revision</th>
                            <th className="pr-2">business_time</th>
                            <th className="pr-2">disclosed_at</th>
                            <th>quality</th>
                          </tr>
                        </thead>
                        <tbody>
                          {ev.evidence_refs.map((ref, idx) => (
                            <tr key={`${ref.table}-${ref.record_id}-${idx}`} className="border-t border-slate-100 dark:border-white/[0.06]">
                              <td className="pr-2">{ref.source}</td>
                              <td className="pr-2">{ref.revision ?? "--"}</td>
                              <td className="pr-2">{ref.business_time ?? "--"}</td>
                              <td className="pr-2">{formatDateTime(ref.disclosed_at)}</td>
                              <td><QualityBadge status={ref.quality_status} /></td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </article>
                ))}
              </div>
            )}
          </section>
        </>
      )}
    </main>
  );
}

function AlertField({ label, error, children }: { label: string; error?: string; children: React.ReactNode }) {
  return (
    <label className="block text-xs text-slate-600 dark:text-slate-300">
      <span className="mb-1 block">{label}</span>
      {children}
      {error && <span className="mt-1 block text-red-600 dark:text-red-400">{error}</span>}
    </label>
  );
}

