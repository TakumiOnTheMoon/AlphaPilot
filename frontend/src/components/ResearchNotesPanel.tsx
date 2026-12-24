"use client";

import { useCallback, useEffect, useState } from "react";
import { ApiError, fetchResearchNotes, type ResearchNote } from "@/lib/api";
import { formatDateTime } from "@/lib/format";

/** Phase P: list research notes bound to one security (evidence chain preserved). */
export default function ResearchNotesPanel({ securityId }: { securityId: number }) {
  const [notes, setNotes] = useState<ResearchNote[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setNotes(await fetchResearchNotes({ security_id: securityId, limit: 20 }));
    } catch (err) {
      setError(err instanceof ApiError ? `${err.code}: ${err.message}` : "加载失败");
    } finally {
      setLoading(false);
    }
  }, [securityId]);

  useEffect(() => {
    void load();
  }, [load]);

  return (
    <section
      id="research-notes"
      data-testid="research-notes-panel"
      className="mb-6 rounded-xl border border-slate-200 p-4 dark:border-white/10"
    >
      <div className="mb-2 flex flex-wrap items-center gap-2">
        <h2 className="text-base font-medium">相关研究笔记</h2>
        <span data-testid="research-notes-count" className="text-xs text-slate-500">
          共 {notes.length} 条
        </span>
      </div>
      {loading && <p className="text-xs text-slate-500">加载中…</p>}
      {error && <p className="text-xs text-red-600 dark:text-red-400">{error}</p>}
      {!loading && !error && notes.length === 0 && (
        <p data-testid="research-notes-empty" className="text-xs text-slate-500">
          暂无研究笔记（可在个股详情生成 AI 证据简报，或在回测结果页「沉淀为研究笔记」）。
        </p>
      )}
      {notes.length > 0 && (
        <ul data-testid="research-notes-list" className="space-y-2 text-xs">
          {notes.map((n) => (
            <li
              key={n.id}
              data-testid={`research-note-${n.id}`}
              className="rounded border border-slate-200 p-2 dark:border-white/10"
            >
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-medium">#{n.id}</span>
                <span className="text-slate-500">{formatDateTime(n.captured_at)}</span>
                <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[10px] dark:bg-white/[0.04]">
                  {n.provider} · {n.model}
                </span>
                {n.query_params && typeof n.query_params.source === "string" && (
                  <span className="rounded bg-amber-100 px-1.5 py-0.5 text-[10px] text-amber-800 dark:bg-amber-900 dark:text-amber-200">
                    {String(n.query_params.source)}
                  </span>
                )}
              </div>
              <p className="mt-1 whitespace-pre-wrap">{n.summary}</p>
              <p className="mt-1 text-slate-500">
                证据 {n.evidence_refs.length} 条 · 结论 {n.statements.length} 条
              </p>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
