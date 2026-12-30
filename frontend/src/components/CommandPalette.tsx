"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import ShortcutHelpModal, { isEditable } from "@/components/ShortcutHelpModal";
import {
  fetchAuthMe,
  fetchDailyDigests,
  fetchStrategyPresets,
  searchMarketSecurities,
  type AuthMe,
  type DailyDigest,
  type MarketSearchItem,
  type StrategyPreset,
} from "@/lib/api";

export interface PaletteItem {
  id: string;
  label: string;
  hint: string;
  href: string;
}

const QUICK_PAGES: PaletteItem[] = [
  { id: "page-today", label: "今日驾驶舱", hint: "快速跳转", href: "/today" },
  { id: "page-home", label: "市场总览", hint: "快速跳转", href: "/" },
  { id: "page-screener", label: "多因子选股", hint: "快速跳转", href: "/screener" },
  { id: "page-watchlist", label: "自选关注", hint: "快速跳转", href: "/watchlist" },
  { id: "page-digest", label: "每日简报", hint: "快速跳转", href: "/digest" },
  { id: "page-securities", label: "标的搜索", hint: "快速跳转", href: "/securities" },
  { id: "page-backtest", label: "回测实验室", hint: "快速跳转", href: "/backtest" },
  { id: "page-alerts", label: "告警中心", hint: "快速跳转", href: "/alerts" },
  { id: "page-portfolio", label: "组合与多账户", hint: "快速跳转", href: "/portfolio" },
  { id: "page-portfolio-studio", label: "组合工作室", hint: "快速跳转", href: "/portfolio?view=studio" },
  { id: "page-system", label: "系统状态", hint: "快速跳转", href: "/system" },
  { id: "page-diagnostics", label: "运维诊断与数据质量巡检", hint: "快速跳转", href: "/diagnostics" },
  { id: "page-settings", label: "设置中心", hint: "快速跳转", href: "/settings" },
  { id: "page-security", label: "安全设置", hint: "快速跳转", href: "/settings/security" },
  { id: "page-login", label: "登录", hint: "快速跳转", href: "/login" },
];

/** Global command palette: Cmd/Ctrl+K, local security search, quick page jumps. */
export default function CommandPalette() {
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const [helpOpen, setHelpOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [activeIndex, setActiveIndex] = useState(0);
  const [inputFocused, setInputFocused] = useState(false);
  const [stocks, setStocks] = useState<MarketSearchItem[]>([]);
  const [presets, setPresets] = useState<StrategyPreset[]>([]);
  const [digest, setDigest] = useState<DailyDigest | null>(null);
  const [auth, setAuth] = useState<AuthMe | null>(null);
  const inputRef = useRef<HTMLInputElement | null>(null);
  const locked = Boolean(auth?.auth_required && !auth.authenticated);

  const close = useCallback(() => {
    setOpen(false);
    setQuery("");
    setActiveIndex(0);
  }, []);

  useEffect(() => {
    let active = true;
    fetchAuthMe()
      .then((me) => {
        if (!active) return;
        setAuth(me);
        if (me.auth_required && !me.authenticated) close();
      })
      .catch(() => undefined);
    return () => {
      active = false;
    };
  }, [close]);

  useEffect(() => {
    function onKeyDown(event: KeyboardEvent) {
      if (locked) return;
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        setOpen((prev) => !prev);
      } else if (event.key === "?" && !isEditable(event.target)) {
        event.preventDefault();
        setHelpOpen(true);
      } else if (event.key === "Escape") {
        setOpen(false);
        setHelpOpen(false);
      }
    }
    function onOpenEvent() {
      if (locked) return;
      setOpen(true);
    }
    window.addEventListener("keydown", onKeyDown);
    window.addEventListener("alphapilot:command", onOpenEvent);
    return () => {
      window.removeEventListener("keydown", onKeyDown);
      window.removeEventListener("alphapilot:command", onOpenEvent);
    };
  }, [locked]);

  useEffect(() => {
    if (!open || locked) return;
    const timer = window.setTimeout(() => inputRef.current?.focus(), 0);
    fetchStrategyPresets()
      .then((list) => setPresets(Array.isArray(list) ? list : []))
      .catch(() => setPresets([]));
    fetchDailyDigests({ limit: 1 })
      .then((res) => setDigest(res.items[0] ?? null))
      .catch(() => setDigest(null));
    return () => window.clearTimeout(timer);
  }, [open, locked]);

  useEffect(() => {
    if (!open || locked) return;
    const keyword = query.trim();
    if (!keyword) {
      setStocks([]);
      return;
    }
    let cancelled = false;
    const timer = window.setTimeout(() => {
      searchMarketSecurities(keyword)
        .then((res) => {
          if (!cancelled) setStocks(res.items.slice(0, 10));
        })
        .catch(() => {
          if (!cancelled) setStocks([]);
        });
    }, 120);
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [open, query, locked]);

  const items = useMemo<PaletteItem[]>(() => {
    if (locked) return [];
    const keyword = query.trim().toLowerCase();
    const stockItems: PaletteItem[] = stocks.map((s) => ({
      id: `stock-${s.security_id}`,
      label: `${s.code} ${s.name}`,
      hint: s.security_type === "index" ? "指数" : s.industry || "标的",
      href: `/securities/${s.security_id}`,
    }));
    const presetItems: PaletteItem[] = presets.map((p) => ({
      id: `preset-${p.id}`,
      label: `策略预设 #${p.id} ${p.name}`,
      hint: `${p.mode === "portfolio" ? "组合" : "单标的"} · ${p.strategy_type}`,
      href: "/backtest",
    }));
    const digestItems: PaletteItem[] = digest
      ? [
          {
            id: `digest-${digest.trade_date}`,
            label: `每日简报 ${digest.trade_date}`,
            hint: "复盘简报",
            href: "/digest",
          },
        ]
      : [];
    const all = [...QUICK_PAGES, ...stockItems, ...presetItems, ...digestItems];
    if (!keyword) return all;
    return all.filter(
      (item) =>
        item.label.toLowerCase().includes(keyword) ||
        item.hint.toLowerCase().includes(keyword) ||
        item.href.toLowerCase().includes(keyword),
    );
  }, [query, stocks, presets, digest, locked]);

  useEffect(() => {
    setActiveIndex(0);
  }, [query, open]);

  function navigate(item: PaletteItem) {
    close();
    router.push(item.href);
  }

  function onInputKeyDown(event: React.KeyboardEvent<HTMLInputElement>) {
    if (event.key === "ArrowDown") {
      event.preventDefault();
      setActiveIndex((idx) => (items.length === 0 ? 0 : (idx + 1) % items.length));
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      setActiveIndex((idx) => (items.length === 0 ? 0 : (idx - 1 + items.length) % items.length));
    } else if (event.key === "Enter") {
      event.preventDefault();
      const target = items[activeIndex] ?? items[0];
      if (target) navigate(target);
    }
  }

  if (!open) {
    return (
      <ShortcutHelpModal open={helpOpen} onClose={() => setHelpOpen(false)} />
    );
  }

  return (
    <>
      <ShortcutHelpModal open={helpOpen} onClose={() => setHelpOpen(false)} />
      {open && (
    <div data-testid="command-palette" className="fixed inset-0 z-[60] flex items-start justify-center px-3 pt-[12vh]">
      <button
        type="button"
        aria-label="关闭命令面板"
        className="absolute inset-0 bg-slate-950/55 backdrop-blur-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500"
        onClick={close}
      />
      <div
        className="relative w-full max-w-xl overflow-hidden rounded-2xl border border-slate-200 bg-white/90 shadow-2xl ap-glass ap-palette-enter dark:border-white/10 dark:bg-[#131722]/90"
        onMouseMove={(event) => {
          const rect = event.currentTarget.getBoundingClientRect();
          event.currentTarget.style.setProperty("--ap-glass-x", `${event.clientX - rect.left}px`);
          event.currentTarget.style.setProperty("--ap-glass-y", `${event.clientY - rect.top}px`);
        }}
      >
        <div data-active={inputFocused ? "true" : undefined} className="ap-glow-ring rounded-t-2xl border-0">
          <div className="flex items-center gap-2 rounded-t-[15px] px-3.5 py-3">
            <svg aria-hidden="true" viewBox="0 0 24 24" className="h-4 w-4 text-slate-400" fill="none" stroke="currentColor" strokeWidth="1.8">
              <circle cx="11" cy="11" r="7" />
              <path d="m16 16 4.5 4.5" />
            </svg>
            <input
              ref={inputRef}
              data-testid="command-input"
              aria-label="命令搜索与快速跳转"
              value={query}
              onFocus={() => setInputFocused(true)}
              onBlur={() => setInputFocused(false)}
              onChange={(event) => setQuery(event.target.value)}
              onKeyDown={onInputKeyDown}
              placeholder="搜索股票代码/名称，或跳转页面…"
              className="w-full bg-transparent text-sm outline-none placeholder:text-slate-400 focus-visible:ring-2 focus-visible:ring-blue-500"
            />
            <kbd className="rounded border border-slate-200 px-1.5 py-0.5 text-[10px] text-slate-400 dark:border-white/10">ESC</kbd>
          </div>
        </div>
        <div className="max-h-[52vh] overflow-y-auto p-1.5">
          {items.length > 0 && (
            <div data-testid="command-quick-group" className="px-3 py-1 text-[11px] font-medium text-slate-400">
              快速跳转
            </div>
          )}
          {items.length === 0 ? (
            <div data-testid="command-empty" className="py-8 text-center text-xs text-slate-500">
              无匹配结果
            </div>
          ) : (
            items.map((item, idx) => (
              <button
                key={item.id}
                type="button"
                data-testid={`command-item-${item.id}`}
                onMouseEnter={() => setActiveIndex(idx)}
                onClick={() => navigate(item)}
                className={`flex w-full items-center justify-between gap-3 rounded-lg px-3 py-2 text-left text-sm transition-colors ${
                  idx === activeIndex
                    ? "bg-blue-50 text-blue-900 dark:bg-blue-500/15 dark:text-blue-200"
                    : "text-slate-700 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-white/[0.05]"
                }`}
              >
                <span className="truncate">{item.label}</span>
                <span className="shrink-0 text-[11px] text-slate-400">{item.hint}</span>
              </button>
            ))
          )}
        </div>
        <div className="flex items-center justify-between border-t border-slate-200 px-3.5 py-2 text-[11px] text-slate-400 dark:border-white/10">
          <span>↑↓ 选择 · Enter 打开 · ESC 关闭 · ? 快捷键</span>
          <span>AlphaPilot Command</span>
        </div>
      </div>
    </div>
      )}
    </>
  );
}
