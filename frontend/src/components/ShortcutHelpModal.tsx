"use client";

import { useEffect } from "react";

const SHORTCUTS = [
  { keys: "⌘K / Ctrl+K", desc: "全局搜索与页面快速跳转" },
  { keys: "↑ / ↓", desc: "在命令面板结果中上下选择" },
  { keys: "Enter", desc: "打开当前选中项" },
  { keys: "Esc", desc: "关闭命令面板或帮助" },
  { keys: "?", desc: "打开此快捷键速查" },
];

function isEditable(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) return false;
  const tag = target.tagName.toLowerCase();
  return tag === "input" || tag === "textarea" || tag === "select" || target.isContentEditable;
}

/** U04: global shortcut help modal triggered by `?` (ignored while typing). */
export default function ShortcutHelpModal({
  open,
  onClose,
}: {
  open: boolean;
  onClose: () => void;
}) {
  useEffect(() => {
    function onKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape" && open) {
        event.preventDefault();
        onClose();
      }
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [open, onClose]);

  if (!open) return null;

  return (
    <div data-testid="shortcut-help-modal" className="fixed inset-0 z-[70] flex items-start justify-center px-3 pt-[14vh]">
      <button
        type="button"
        aria-label="关闭快捷键帮助"
        onClick={onClose}
        className="absolute inset-0 bg-slate-950/50 backdrop-blur-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500"
      />
      <div className="relative w-full max-w-md rounded-2xl border border-slate-200 bg-white p-4 shadow-2xl dark:border-white/10 dark:bg-[#131722]">
        <div className="mb-3 flex items-center justify-between">
          <h2 className="text-sm font-medium">快捷键速查</h2>
          <button
            type="button"
            data-testid="shortcut-help-close"
            aria-label="关闭快捷键帮助"
            onClick={onClose}
            className="rounded border border-slate-300 px-2 py-0.5 text-xs hover:bg-slate-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500 dark:border-white/10 dark:hover:bg-white/[0.06]"
          >
            Esc
          </button>
        </div>
        <ul className="space-y-2 text-xs">
          {SHORTCUTS.map((s) => (
            <li key={s.keys} className="flex items-center justify-between gap-3">
              <span className="text-slate-600 dark:text-slate-300">{s.desc}</span>
              <kbd className="shrink-0 rounded border border-slate-200 px-2 py-0.5 font-mono text-[11px] text-slate-500 dark:border-white/10 dark:text-slate-400">
                {s.keys}
              </kbd>
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}

export { isEditable };
