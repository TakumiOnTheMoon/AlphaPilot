"use client";

import { useRef, useState } from "react";
import InlineActionBar from "@/components/InlineActionBar";
import LiquidStepper, { type LiquidStep } from "@/components/LiquidStepper";
import { ErrorState, QualityBadge } from "@/components/StateViews";
import { ApiError, createAiBrief, type ResearchBrief } from "@/lib/api";
import { formatDateTime } from "@/lib/format";

export function EvidenceBriefCard({ securityId, asOf }: { securityId: number; asOf?: string }) {
  const [brief, setBrief] = useState<ResearchBrief | null>(null);
  const [asOfInput, setAsOfInput] = useState(asOf ?? "");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [elapsedMs, setElapsedMs] = useState<number | null>(null);
  const startedAtRef = useRef<number>(0);

  async function generate() {
    startedAtRef.current = Date.now();
    setElapsedMs(null);
    setLoading(true);
    setError(null);
    try {
      const res = await createAiBrief({
        security_id: securityId,
        as_of: asOfInput ? new Date(asOfInput).toISOString() : undefined,
      });
      setBrief(res.brief);
    } catch (err) {
      setError(err instanceof ApiError ? `${err.code}: ${err.message}` : "unknown error");
    } finally {
      setElapsedMs(Date.now() - startedAtRef.current);
      setLoading(false);
    }
  }

  const briefSteps: LiquidStep[] = [
    { key: "as-of", label: "校验 as_of 时间点", state: "done" },
    { key: "evidence", label: "汇总本地证据链", state: loading ? "active" : "done" },
    { key: "brief", label: "整理结论与证据引用", state: loading ? "pending" : "done" },
  ];

  return (
    <section data-testid="evidence-brief-card" className="mb-6">
      <div className="mb-2 flex flex-wrap items-center gap-2">
        <h2 className="text-lg font-medium">AI 研究简报与证据链</h2>
        <span className="rounded bg-amber-100 px-2 py-0.5 text-xs font-medium text-amber-800 dark:bg-amber-900 dark:text-amber-200">
          Deterministic / Mock Data
        </span>
      </div>
      <div className="mb-3 rounded-xl border border-slate-200 p-3 dark:border-white/10">
        <div className="flex flex-wrap items-center gap-2">
          <label className="text-xs text-slate-500" htmlFor="brief-as-of">
            as_of 时间点（留空表示最新已披露）
          </label>
          <input
            id="brief-as-of"
            type="datetime-local"
            value={asOfInput}
            onChange={(e) => setAsOfInput(e.target.value)}
            className="rounded border border-slate-300 px-2 py-1 text-xs dark:border-white/10 dark:bg-white/[0.04]"
          />
          <button
            type="button"
            onClick={() => void generate()}
            disabled={loading}
            className="rounded bg-slate-900 px-3 py-1 text-xs text-white disabled:opacity-40 dark:bg-slate-100 dark:text-slate-900"
          >
            {loading ? "生成中…" : "生成研究简报"}
          </button>
        </div>
        <p className="mt-2 text-xs text-slate-500">
          本地确定性规则生成，无外部付费 LLM；每项结论均绑定可追溯证据，不提供买卖指令。
        </p>
      </div>

      {(loading || brief) && (
        <div className="mb-3">
          <LiquidStepper
            status={loading ? "running" : "done"}
            label="正在汇总证据链…"
            steps={briefSteps}
            elapsedMs={elapsedMs ?? undefined}
            data-testid="brief-thinking-pill"
          />
        </div>
      )}
      {error && <ErrorState message={error} onRetry={() => void generate()} />}

      {brief && !loading && (
        <div className="rounded-xl border border-slate-200 p-4 dark:border-white/10">
          <p data-testid="brief-summary" className="text-sm font-medium">
            {brief.summary}
          </p>
          <p className="mt-1 font-mono text-xs text-slate-500">
            {brief.provider} · {brief.model} · {brief.prompt_version} · {brief.data_snapshot}
          </p>
          <div className="mt-3">
            <InlineActionBar
              ariaLabel="研究简报快捷操作"
              data-testid="brief-action-bar"
              actions={[
                {
                  key: "copy",
                  label: "复制摘要",
                  doneLabel: "已复制",
                  onRun: async () => {
                    await navigator.clipboard?.writeText(brief.summary);
                  },
                },
                {
                  key: "regenerate",
                  label: "重新生成",
                  doneLabel: "已更新",
                  onRun: () => generate(),
                },
              ]}
            />
          </div>

          <h3 className="mt-4 text-sm font-semibold">结论与证据引用</h3>
          {brief.statements.length === 0 ? (
            <p className="mt-2 text-sm text-slate-500">暂无可用数据（as_of 之前无已披露行情）。</p>
          ) : (
            <div className="mt-2 space-y-3">
              {brief.statements.map((st, idx) => (
                <div key={`${st.label}-${idx}`} className="rounded border border-slate-100 p-3 dark:border-white/[0.06]">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="text-xs font-semibold">{st.label}</span>
                    <span className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[10px] text-slate-500 dark:bg-white/[0.04]">
                      {st.kind}
                    </span>
                  </div>
                  <p className="mt-1 text-sm">{st.text}</p>
                  <div className="mt-2 overflow-x-auto">
                    <table className="w-full text-left font-mono text-[11px] text-slate-500">
                      <thead>
                        <tr>
                          <th className="pr-2">table#id</th>
                          <th className="pr-2">source</th>
                          <th className="pr-2">revision</th>
                          <th className="pr-2">business_time</th>
                          <th className="pr-2">disclosed_at</th>
                          <th>quality</th>
                        </tr>
                      </thead>
                      <tbody>
                        {st.evidence_refs.map((ref, rIdx) => (
                          <tr key={`${ref.table}-${ref.record_id}-${rIdx}`} className="border-t border-slate-100 dark:border-white/[0.06]">
                            <td className="pr-2">{ref.table}#{ref.record_id}</td>
                            <td className="pr-2">
                              {ref.source}
                              {ref.source_version ? `/${ref.source_version}` : ""}
                            </td>
                            <td className="pr-2">{ref.revision ?? "--"}</td>
                            <td className="pr-2">{ref.business_time ?? "--"}</td>
                            <td className="pr-2">{formatDateTime(ref.disclosed_at)}</td>
                            <td><QualityBadge status={ref.quality_status} /></td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              ))}
            </div>
          )}

          <h3 className="mt-4 text-sm font-semibold">不确定性与边界</h3>
          <ul className="mt-1 list-disc pl-5 text-xs text-slate-500">
            {brief.uncertainties.map((u) => (
              <li key={u}>{u}</li>
            ))}
          </ul>
          <p className="mt-2 text-xs text-amber-600 dark:text-amber-400">{brief.notice}</p>
        </div>
      )}
    </section>
  );
}
