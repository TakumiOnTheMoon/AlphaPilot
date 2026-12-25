"use client";

import { useEffect, useState } from "react";
import type { BacktestStrategy } from "@/lib/api";

export interface BacktestBookmark {
  id: string;
  name: string;
  strategy: BacktestStrategy;
  params: Record<string, number>;
  execution_model: "stateless_target_weight" | "stateful_event";
  created_at: string;
}

const STORAGE_KEY = "alphapilot:backtest-bookmarks";

function loadBookmarks(): BacktestBookmark[] {
  if (typeof window === "undefined") return [];
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY);
    const parsed = raw ? JSON.parse(raw) : [];
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}

/** F04: local backtest configuration bookmarks (no DB migration / server writes). */
export default function BacktestBookmarks({
  current,
  onApply,
}: {
  current: {
    strategy: BacktestStrategy;
    params: Record<string, number>;
    execution_model: "stateless_target_weight" | "stateful_event";
  };
  onApply: (bookmark: BacktestBookmark) => void;
}) {
  const [bookmarks, setBookmarks] = useState<BacktestBookmark[]>([]);
  const [open, setOpen] = useState(false);
  const [name, setName] = useState("");
  const [compareIds, setCompareIds] = useState<string[]>([]);

  useEffect(() => {
    setBookmarks(loadBookmarks());
  }, []);

  function persist(next: BacktestBookmark[]) {
    setBookmarks(next);
    try {
      window.localStorage.setItem(STORAGE_KEY, JSON.stringify(next));
    } catch {
      /* ignore storage quota */
    }
  }

  function onSave() {
    const bm: BacktestBookmark = {
      id: `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
      name: name.trim() || `${current.strategy} ${current.execution_model === "stateful_event" ? "状态机" : "无状态"}`,
      strategy: current.strategy,
      params: current.params,
      execution_model: current.execution_model,
      created_at: new Date().toISOString(),
    };
    persist([bm, ...bookmarks].slice(0, 20));
    setName("");
  }

  function onDelete(id: string) {
    persist(bookmarks.filter((b) => b.id !== id));
    setCompareIds((prev) => prev.filter((x) => x !== id));
  }

  function toggleCompare(id: string) {
    setCompareIds((prev) =>
      prev.includes(id)
        ? prev.filter((x) => x !== id)
        : prev.length < 2
          ? [...prev, id]
          : [prev[1], id],
    );
  }

  const compared = compareIds
    .map((id) => bookmarks.find((b) => b.id === id))
    .filter((b): b is BacktestBookmark => Boolean(b));

  return (
    <section
      data-testid="backtest-bookmarks"
      className="mb-4 rounded-xl border border-slate-200 p-3 dark:border-white/10"
    >
      <div className="flex flex-wrap items-center gap-2">
        <button
          type="button"
          data-testid="bookmarks-toggle"
          aria-label="展开或折叠回测书签"
          onClick={() => setOpen((v) => !v)}
          className="text-sm font-medium focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500"
        >
          回测书签 {open ? "▾" : "▸"}
        </button>
        <span className="text-[11px] text-slate-500">本地保存 · {bookmarks.length} 条</span>
      </div>

      {open && (
        <div className="mt-2">
          <div className="mb-2 flex flex-wrap items-center gap-2">
            <input
              data-testid="bookmark-name"
              aria-label="书签名称"
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="书签名称（可选）"
              className="w-44 rounded border border-slate-300 px-2 py-1 text-xs focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500 dark:border-white/10 dark:bg-white/[0.04]"
            />
            <button
              type="button"
              data-testid="bookmark-save"
              aria-label="保存当前回测书签"
              onClick={onSave}
              className="rounded border border-slate-300 px-2 py-1 text-xs hover:bg-slate-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500 dark:border-white/10 dark:hover:bg-white/[0.06]"
            >
              保存当前配置
            </button>
          </div>

          {bookmarks.length === 0 ? (
            <p data-testid="bookmarks-empty" className="text-xs text-slate-500">
              暂无书签；保存当前策略与执行模式后可一键回填或两两对比。
            </p>
          ) : (
            <div className="overflow-x-auto rounded-lg border border-slate-200 dark:border-white/10">
              <table className="w-full text-xs">
                <thead className="text-slate-500">
                  <tr>
                    <th className="px-2 py-1 text-left whitespace-nowrap">名称</th>
                    <th className="px-2 py-1 text-left whitespace-nowrap">策略 / 模式</th>
                    <th className="px-2 py-1 text-left whitespace-nowrap">参数</th>
                    <th className="px-2 py-1 text-left whitespace-nowrap">操作</th>
                  </tr>
                </thead>
                <tbody>
                  {bookmarks.map((bm) => (
                    <tr key={bm.id} className="border-t border-slate-100 dark:border-white/5">
                      <td className="px-2 py-1 whitespace-nowrap">{bm.name}</td>
                      <td className="px-2 py-1 whitespace-nowrap">
                        {bm.strategy} · {bm.execution_model === "stateful_event" ? "状态机" : "无状态"}
                      </td>
                      <td className="px-2 py-1 font-mono text-[11px]">
                        {Object.entries(bm.params)
                          .map(([k, v]) => `${k}=${v}`)
                          .join(", ")}
                      </td>
                      <td className="px-2 py-1 whitespace-nowrap">
                        <button
                          type="button"
                          data-testid={`bookmark-apply-${bm.id}`}
                          onClick={() => onApply(bm)}
                          className="mr-2 rounded border border-slate-300 px-2 py-0.5 hover:bg-slate-100 dark:border-white/10 dark:hover:bg-white/[0.06]"
                        >
                          回填
                        </button>
                        <button
                          type="button"
                          data-testid={`bookmark-compare-${bm.id}`}
                          onClick={() => toggleCompare(bm.id)}
                          className="mr-2 rounded border border-slate-300 px-2 py-0.5 hover:bg-slate-100 dark:border-white/10 dark:hover:bg-white/[0.06]"
                        >
                          {compareIds.includes(bm.id) ? "取消对比" : "对比"}
                        </button>
                        <button
                          type="button"
                          data-testid={`bookmark-delete-${bm.id}`}
                          onClick={() => onDelete(bm.id)}
                          className="rounded border border-red-300 px-2 py-0.5 text-red-600 dark:border-red-900 dark:text-red-400"
                        >
                          删除
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {compared.length === 2 && (
            <div data-testid="bookmark-compare-panel" className="mt-2 rounded-lg border border-slate-200 p-2 dark:border-white/10">
              <div className="mb-1 text-xs font-medium">配置并排对比（选中 {compared.length} 条）</div>
              <div className="overflow-x-auto rounded border border-slate-100 dark:border-white/5">
                <table className="w-full text-xs tabular-nums">
                  <thead className="text-slate-500">
                    <tr>
                      <th className="px-2 py-1 text-left whitespace-nowrap">维度</th>
                      {compared.map((bm) => (
                        <th key={bm.id} className="px-2 py-1 text-left whitespace-nowrap">
                          {bm.name}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    <tr className="border-t border-slate-100 dark:border-white/5">
                      <td className="px-2 py-1 whitespace-nowrap text-slate-500">策略</td>
                      {compared.map((bm) => (
                        <td key={bm.id} className="px-2 py-1 whitespace-nowrap">{bm.strategy}</td>
                      ))}
                    </tr>
                    <tr className="border-t border-slate-100 dark:border-white/5">
                      <td className="px-2 py-1 whitespace-nowrap text-slate-500">执行模式</td>
                      {compared.map((bm) => (
                        <td key={bm.id} className="px-2 py-1 whitespace-nowrap">
                          <span className={bm.execution_model === "stateful_event" ? "text-emerald-600 dark:text-emerald-400" : ""}>
                            {bm.execution_model === "stateful_event" ? "严格状态机" : "无状态目标仓位"}
                          </span>
                        </td>
                      ))}
                    </tr>
                    <tr className="border-t border-slate-100 dark:border-white/5">
                      <td className="px-2 py-1 whitespace-nowrap text-slate-500">参数个数</td>
                      {compared.map((bm) => (
                        <td key={bm.id} className="px-2 py-1 text-right">
                          {Object.keys(bm.params).length}
                        </td>
                      ))}
                    </tr>
                    <tr className="border-t border-slate-100 dark:border-white/5">
                      <td className="px-2 py-1 whitespace-nowrap text-slate-500">参数明细</td>
                      {compared.map((bm) => (
                        <td key={bm.id} className="px-2 py-1 font-mono text-[11px]">
                          {Object.entries(bm.params).map(([k, v]) => `${k}=${v}`).join(", ")}
                        </td>
                      ))}
                    </tr>
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </div>
      )}
    </section>
  );
}

