"use client";

import { useCallback, useEffect, useState } from "react";
import {
  ApiError,
  fetchDataSource,
  fetchSecurities,
  fetchSyncRuns,
  triggerBackfill,
  type DataSourceResponse,
  type SecuritySummary,
  type SyncRunListResponse,
} from "@/lib/api";
import {
  buildBackfillPayload,
  formatDurationMs,
  initialBackfillForm,
  validateBackfillForm,
  type BackfillFormErrors,
  type BackfillFormValues,
} from "@/lib/backfill-form";
import { syncStatusLabel } from "@/lib/data-source";
import { formatDateTime } from "@/lib/format";

const PAGE_SIZE = 10;

const TRIGGER_LABELS: Record<string, string> = {
  manual: "手动",
  scheduled: "定时",
  backfill: "历史回填",
};

function errText(err: unknown): string {
  return err instanceof ApiError ? `${err.code}: ${err.message}` : "unknown error";
}

function statusBadgeClass(status: string): string {
  if (status === "success") {
    return "bg-green-100 text-green-800 dark:bg-green-900 dark:text-green-200";
  }
  if (status === "partial") {
    return "bg-amber-100 text-amber-800 dark:bg-amber-900 dark:text-amber-200";
  }
  if (status === "failed") {
    return "bg-red-100 text-red-800 dark:bg-red-900 dark:text-red-200";
  }
  return "bg-slate-100 text-slate-700 dark:bg-white/[0.04] dark:text-slate-300";
}

interface Props {
  onChanged?: () => void;
}

export function SystemSyncPanel({ onChanged }: Props) {
  const [source, setSource] = useState<DataSourceResponse | null>(null);
  const [securities, setSecurities] = useState<SecuritySummary[]>([]);
  const [runs, setRuns] = useState<SyncRunListResponse | null>(null);
  const [offset, setOffset] = useState(0);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [form, setForm] = useState<BackfillFormValues>(() => initialBackfillForm());
  const [errors, setErrors] = useState<BackfillFormErrors>({});
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async (nextOffset: number) => {
    try {
      const [ds, secs, runList] = await Promise.all([
        fetchDataSource().catch(() => null),
        fetchSecurities({ limit: 200 }).catch(() => ({
          items: [] as SecuritySummary[],
          total: 0,
          limit: 200,
          offset: 0,
        })),
        fetchSyncRuns({ limit: PAGE_SIZE, offset: nextOffset }).catch(() => null),
      ]);
      setSource(ds);
      setSecurities(Array.isArray(secs?.items) ? secs.items : []);
      setRuns(runList && Array.isArray(runList.items) ? runList : null);
      setLoadError(null);
    } catch (err) {
      setLoadError(errText(err));
    }
  }, []);

  useEffect(() => {
    void load(offset);
  }, [load, offset]);

  const isAkshare = source !== null && source.is_mock === false;

  function setField<K extends keyof BackfillFormValues>(key: K, value: BackfillFormValues[K]) {
    setForm((prev) => ({ ...prev, [key]: value }));
    setErrors((prev) => ({ ...prev, [key]: undefined }));
  }

  async function onSubmit() {
    if (!isAkshare) return;
    const validation = validateBackfillForm(form);
    if (Object.keys(validation).length > 0) {
      setErrors(validation);
      setNotice(null);
      return;
    }
    setBusy(true);
    setErrors({});
    setNotice(null);
    try {
      const res = await triggerBackfill(buildBackfillPayload(form));
      setNotice(res.message);
      setOffset(0);
      await load(0);
      onChanged?.();
    } catch (err) {
      setNotice(errText(err));
    } finally {
      setBusy(false);
    }
  }

  const total = runs?.total ?? 0;
  const page = Math.floor(offset / PAGE_SIZE) + 1;
  const pageCount = Math.max(1, Math.ceil(total / PAGE_SIZE));

  return (
    <section data-testid="sync-tools" className="mb-6 space-y-6">
      <div className="rounded-xl border border-slate-200 p-4 dark:border-white/10">
        <h2 className="mb-1 text-lg font-medium">历史数据回填（受控）</h2>
        <p className="mb-3 text-xs text-slate-500">
          单次跨度上限 365 天；复用 AKShare 请求节流、重试与单实例锁；写入 source=akshare
          且不覆盖 Mock 种子数据，冲突仅标记 is_conflict。仅个人研究/非商用。
        </p>
        <form
          data-testid="backfill-form"
          onSubmit={(e) => {
            e.preventDefault();
            void onSubmit();
          }}
          className="grid grid-cols-1 gap-3 sm:grid-cols-4"
        >
          <Field label="回填开始日期" error={errors.start_date}>
            <input
              type="date"
              aria-label="回填开始日期"
              value={form.start_date}
              disabled={!isAkshare || busy}
              onChange={(e) => setField("start_date", e.target.value)}
              className="w-full rounded border border-slate-300 px-2 py-1.5 text-sm disabled:opacity-40 dark:border-white/10 dark:bg-white/[0.04]"
            />
          </Field>
          <Field label="回填结束日期" error={errors.end_date}>
            <input
              type="date"
              aria-label="回填结束日期"
              value={form.end_date}
              disabled={!isAkshare || busy}
              onChange={(e) => setField("end_date", e.target.value)}
              className="w-full rounded border border-slate-300 px-2 py-1.5 text-sm disabled:opacity-40 dark:border-white/10 dark:bg-white/[0.04]"
            />
          </Field>
          <Field label="回填标的（可选，多选；不选默认自选股 + 核心指数）" error={errors.security_codes}>
            <select
              multiple
              aria-label="回填标的"
              size={4}
              value={form.security_codes}
              disabled={!isAkshare || busy}
              onChange={(e) =>
                setField(
                  "security_codes",
                  Array.from(e.target.selectedOptions).map((o) => o.value),
                )
              }
              className="w-full rounded border border-slate-300 px-2 py-1 text-xs disabled:opacity-40 dark:border-white/10 dark:bg-white/[0.04]"
            >
              {securities.map((s) => (
                <option key={s.security_id} value={`${s.code}.${s.exchange}`}>
                  {s.code} {s.name}（{s.security_type}）
                </option>
              ))}
            </select>
          </Field>
          <div className="flex flex-col justify-end gap-1">
            <button
              type="submit"
              data-testid="backfill-submit"
              disabled={!isAkshare || busy}
              className="rounded bg-slate-900 px-3 py-1.5 text-sm text-white disabled:cursor-not-allowed disabled:opacity-40 dark:bg-slate-100 dark:text-slate-900"
            >
              {busy ? "回填中…" : "执行历史回填"}
            </button>
            {!isAkshare && (
              <span data-testid="backfill-disabled-hint" className="text-[11px] text-amber-600 dark:text-amber-400">
                仅 AKShare 模式下可提交（当前 Mock 离线数据）。
              </span>
            )}
          </div>
        </form>
        {notice && (
          <p data-testid="backfill-notice" className="mt-2 text-xs text-amber-600 dark:text-amber-400">
            {notice}
          </p>
        )}
        {loadError && <p className="mt-2 text-xs text-red-600 dark:text-red-400">{loadError}</p>}
      </div>

      <div>
        <h2 className="mb-2 text-lg font-medium">同步审计日志</h2>
        {!runs || runs.items.length === 0 ? (
          <p className="text-sm text-slate-500">暂无同步记录</p>
        ) : (
          <>
            <div className="overflow-x-auto rounded-xl border border-slate-200 dark:border-white/10">
              <table data-testid="sync-runs-table" className="w-full text-sm tabular-nums">
                <thead className="bg-slate-50 text-left text-slate-500 dark:bg-white/[0.04]">
                  <tr>
                    <th className="px-3 py-2">ID</th>
                    <th className="px-3 py-2">触发</th>
                    <th className="px-3 py-2">状态</th>
                    <th className="px-3 py-2">开始时间</th>
                    <th className="px-3 py-2 text-right">耗时</th>
                    <th className="px-3 py-2 text-right">目标</th>
                    <th className="px-3 py-2 text-right">写入日线</th>
                    <th className="px-3 py-2">错误详情</th>
                  </tr>
                </thead>
                <tbody>
                  {runs.items.map((r) => (
                    <tr key={r.id} className="border-t border-slate-100 dark:border-white/[0.06]">
                      <td className="px-3 py-2">#{r.id}</td>
                      <td className="px-3 py-2">{TRIGGER_LABELS[r.trigger] ?? r.trigger}</td>
                      <td className="px-3 py-2">
                        <span className={`rounded px-1.5 py-0.5 text-xs font-medium ${statusBadgeClass(r.status)}`}>
                          {syncStatusLabel(r.status)}
                        </span>
                      </td>
                      <td className="px-3 py-2">{formatDateTime(r.started_at)}</td>
                      <td className="px-3 py-2 text-right">{formatDurationMs(r.duration_ms)}</td>
                      <td className="px-3 py-2 text-right">{r.targets_count}</td>
                      <td className="px-3 py-2 text-right">{r.bars_written}</td>
                      <td className="px-3 py-2">
                        {r.errors.length === 0 ? (
                          <span className="text-slate-400">—</span>
                        ) : (
                          <details data-testid={`sync-run-errors-${r.id}`}>
                            <summary className="cursor-pointer text-xs text-amber-700 dark:text-amber-300">
                              {r.errors.length} 个错误
                            </summary>
                            <ul className="mt-1 list-disc pl-4 text-xs text-slate-600 dark:text-slate-300">
                              {r.errors.map((e, idx) => (
                                <li key={`${r.id}-${idx}`}>
                                  {e.target}: {e.error}
                                </li>
                              ))}
                            </ul>
                          </details>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="mt-2 flex flex-wrap items-center gap-2 text-xs text-slate-500">
              <button
                type="button"
                data-testid="sync-runs-prev"
                disabled={offset <= 0}
                onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}
                className="rounded border border-slate-300 px-2 py-0.5 disabled:opacity-40 dark:border-white/10"
              >
                上一页
              </button>
              <span>
                第 {page} / {pageCount} 页 · 共 {total} 条
              </span>
              <button
                type="button"
                data-testid="sync-runs-next"
                disabled={offset + PAGE_SIZE >= total}
                onClick={() => setOffset(offset + PAGE_SIZE)}
                className="rounded border border-slate-300 px-2 py-0.5 disabled:opacity-40 dark:border-white/10"
              >
                下一页
              </button>
            </div>
          </>
        )}
      </div>
    </section>
  );
}

function Field({ label, error, children }: { label: string; error?: string; children: React.ReactNode }) {
  return (
    <label className="block text-xs text-slate-600 dark:text-slate-300">
      <span className="mb-1 block">{label}</span>
      {children}
      {error && <span className="mt-1 block text-red-600 dark:text-red-400">{error}</span>}
    </label>
  );
}

