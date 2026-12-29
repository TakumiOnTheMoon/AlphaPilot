"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import {
  fetchAlertEvents,
  fetchAuthMe,
  fetchDataSource,
  fetchHealthLive,
  fetchLatestQuotes,
  logoutAuth,
  type AuthMe,
} from "@/lib/api";
import { dataSourceBadgeMeta } from "@/lib/data-source";
import { formatDateTime } from "@/lib/format";
import { THEME_MODE_LABELS, useTheme } from "@/components/ThemeProvider";
import { isTradingSessionClient, type RealtimeMode } from "@/hooks/useRealtimeQuotes";

interface NavItem {
  href: string;
  label: string;
  icon: string;
}

interface NavGroup {
  title: string;
  emoji: string;
  items: NavItem[];
}

export const NAV_GROUPS: NavGroup[] = [
  {
    title: "行情投研",
    emoji: "📊",
    items: [
      { href: "/today", label: "今日", icon: "today" },
      { href: "/", label: "市场总览", icon: "overview" },
      { href: "/screener", label: "多因子选股", icon: "screener" },
      { href: "/watchlist", label: "自选关注", icon: "watchlist" },
      { href: "/digest", label: "每日简报", icon: "digest" },
      { href: "/securities", label: "标的搜索", icon: "search" },
    ],
  },
  {
    title: "策略验证",
    emoji: "🧪",
    items: [
      { href: "/backtest", label: "回测实验室", icon: "backtest" },
      { href: "/alerts", label: "告警中心", icon: "alerts" },
    ],
  },
  {
    title: "资产账本",
    emoji: "💼",
    items: [
      { href: "/portfolio", label: "组合与多账户", icon: "portfolio" },
      { href: "/portfolio?view=studio", label: "组合工作室", icon: "portfolio" },
    ],
  },
  {
    title: "系统与安全",
    emoji: "⚙️",
    items: [
      { href: "/settings", label: "设置中心", icon: "settings" },
      { href: "/system", label: "系统状态", icon: "system" },
      { href: "/diagnostics", label: "运维诊断", icon: "system" },
      { href: "/settings/security", label: "安全设置", icon: "security" },
    ],
  },
];

const ICON_PATHS: Record<string, string> = {
  settings: "M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8Zm8 4a8 8 0 0 0-.1-1.2l2-1.5-2-3.5-2.4 1a8 8 0 0 0-2-1.2L15.2 2H8.8l-.3 2.6a8 8 0 0 0-2 1.2l-2.4-1-2 3.5 2 1.5A8 8 0 0 0 4 12c0 .4 0 .8.1 1.2l-2 1.5 2 3.5 2.4-1a8 8 0 0 0 2 1.2l.3 2.6h6.4l.3-2.6a8 8 0 0 0 2-1.2l2.4 1 2-3.5-2-1.5c.1-.4.1-.8.1-1.2Z",
  today: "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18Zm0 4v5l3.5 2",
  overview: "M3 13h8V3H3v10Zm10 8h8V11h-8v10ZM3 21h8v-6H3v6ZM13 9h8V3h-8v6Z",
  screener: "M4 5h16M7 12h10M10 19h4",
  watchlist: "m12 3 2.8 5.7 6.2.9-4.5 4.4 1 6.2L12 17.3 6.5 20.2l1-6.2L3 9.6l6.2-.9L12 3Z",
  digest: "M6 3h9l3 3v15H6V3Zm9 0v4h4M9 12h6M9 16h6",
  search: "M11 4a7 7 0 1 0 0 14 7 7 0 0 0 0-14Zm5 12 4.5 4.5",
  backtest: "M4 19V5m0 14h16M7 15l4-4 3 2 5-6",
  alerts: "M6 17h12l-1.5-2.5V10a4.5 4.5 0 0 0-9 0v4.5L6 17Zm4 3h4",
  portfolio: "M4 8h16v12H4V8Zm4-3h8l1 3H7l1-3Zm4 7v6",
  system: "M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8Zm0-5v2m0 14v2M3 12h2m14 0h2M5.6 5.6l1.4 1.4m10 10 1.4 1.4m0-12.8-1.4 1.4m-10 10-1.4 1.4",
  security: "M12 3 5 6v6c0 4.5 3 7.5 7 9 4-1.5 7-4.5 7-9V6l-7-3Zm0 6v5m0 3h.01",
};

function NavIcon({ name }: { name: string }) {
  const d = ICON_PATHS[name] ?? ICON_PATHS.overview;
  return (
    <svg
      aria-hidden="true"
      viewBox="0 0 24 24"
      className="h-4 w-4 shrink-0"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <path d={d} />
    </svg>
  );
}

function isActive(pathname: string | null, href: string): boolean {
  if (href === "/") return pathname === "/";
  return Boolean(pathname?.startsWith(href));
}

const PUBLIC_NAV_HREFS = new Set(["/today", "/"]);

function NavLinks({
  pathname,
  unread,
  onNavigate,
  locked = false,
}: {
  pathname: string | null;
  unread: number;
  onNavigate?: () => void;
  locked?: boolean;
}) {
  const groups = locked
    ? NAV_GROUPS.map((g) => ({ ...g, items: g.items.filter((i) => PUBLIC_NAV_HREFS.has(i.href)) })).filter(
        (g) => g.items.length > 0,
      )
    : NAV_GROUPS;
  return (
    <nav aria-label="主导航" className="flex-1 space-y-4 overflow-y-auto px-3 py-4">
      {locked && (
        <p data-testid="nav-guest-notice" className="rounded-lg bg-amber-500/10 px-2.5 py-2 text-[11px] text-amber-700 dark:text-amber-300">
          登录以解锁全部功能、同步与配置
        </p>
      )}
      {groups.map((group) => (
        <div key={group.title}>
          <div className="mb-1.5 flex items-center gap-1.5 px-2 text-[10px] font-semibold uppercase tracking-wider text-slate-400 dark:text-slate-500">
            <span aria-hidden="true">{group.emoji}</span>
            {group.title}
          </div>
          <div className="space-y-0.5">
            {group.items.map((item) => {
              const active = isActive(pathname, item.href);
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  onClick={onNavigate}
                  aria-current={active ? "page" : undefined}
                  className={`group relative flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-[13px] transition-colors ${
                    active
                      ? "bg-slate-100 font-medium text-slate-900 dark:bg-white/[0.07] dark:text-white"
                      : "text-slate-600 hover:bg-slate-100/70 hover:text-slate-900 dark:text-slate-400 dark:hover:bg-white/[0.04] dark:hover:text-slate-100"
                  }`}
                >
                  {active && (
                    <span className="absolute left-0 top-1/2 h-4 w-0.5 -translate-y-1/2 rounded-full bg-blue-600 dark:bg-blue-400" />
                  )}
                  <NavIcon name={item.icon} />
                  <span className="truncate">{item.label}</span>
                  {item.href === "/alerts" && unread > 0 && (
                    <span
                      data-testid={onNavigate ? undefined : "unread-badge"}
                      className="ml-auto rounded-full bg-red-500 px-1.5 py-0.5 text-[10px] font-semibold leading-none text-white tabular-nums"
                    >
                      {unread}
                    </span>
                  )}
                </Link>
              );
            })}
          </div>
        </div>
      ))}
    </nav>
  );
}

function Brand() {
  return (
    <Link href="/" className="flex items-center gap-2.5 px-4 py-4">
      <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-gradient-to-br from-blue-500 to-indigo-600 text-sm font-bold text-white shadow-sm">
        A
      </span>
      <span className="leading-tight">
        <span className="block text-sm font-semibold tracking-tight">AlphaPilot</span>
        <span className="block text-[10px] text-slate-400 dark:text-slate-500">量化投研终端</span>
      </span>
    </Link>
  );
}

function ThemeToggle() {
  const { mode, resolved, cycleMode } = useTheme();
  const label = `${THEME_MODE_LABELS[mode]} · 当前${resolved === "dark" ? "深色" : "浅色"}`;
  return (
    <button
      type="button"
      data-testid="theme-toggle"
      onClick={cycleMode}
      title={label}
      aria-label={`切换主题（${label}）`}
      className="ap-press flex h-8 items-center gap-1.5 rounded-lg border border-slate-200 px-2 text-xs text-slate-600 hover:bg-slate-100 dark:border-white/10 dark:text-slate-300 dark:hover:bg-white/[0.06]"
    >
      <svg
        aria-hidden="true"
        viewBox="0 0 24 24"
        className="ap-theme-icon h-3.5 w-3.5"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.8"
      >
        {resolved === "dark" ? (
          <path d="M20 14.5A8.5 8.5 0 0 1 9.5 4 8.5 8.5 0 1 0 20 14.5Z" />
        ) : (
          <>
            <circle cx="12" cy="12" r="4" />
            <path d="M12 2v2m0 16v2M4 12H2m20 0h-2M5.6 5.6 4.2 4.2m15.6 15.6-1.4-1.4m0-12.8 1.4-1.4M5.6 18.4l-1.4 1.4" />
          </>
        )}
      </svg>
      <span className="hidden sm:inline">{THEME_MODE_LABELS[mode]}</span>
    </button>
  );
}

/** U06: subtle backend liveness dot, low-frequency polling, links to /diagnostics on failure. */
function HealthIndicator() {
  const [health, setHealth] = useState<"checking" | "ok" | "error">("checking");

  useEffect(() => {
    let active = true;
    const check = () => {
      fetchHealthLive()
        .then((res) => {
          if (active) setHealth(res?.status === "ok" ? "ok" : "error");
        })
        .catch(() => {
          if (active) setHealth("error");
        });
    };
    check();
    const timer = window.setInterval(check, 60_000);
    return () => {
      active = false;
      window.clearInterval(timer);
    };
  }, []);

  const label =
    health === "ok"
      ? "后端存活正常 · 点击查看运维诊断"
      : health === "error"
        ? "后端连接异常 · 点击查看运维诊断"
        : "正在检查后端状态 · 点击查看运维诊断";
  const dotClass =
    health === "ok"
      ? "bg-emerald-500/80"
      : health === "error"
        ? "bg-amber-500"
        : "bg-slate-400";

  return (
    <Link
      href="/diagnostics"
      data-testid="nav-health-indicator"
      data-health={health}
      title={label}
      aria-label={label}
      className="flex h-8 items-center gap-1.5 rounded-lg px-1.5 text-slate-500 transition-colors hover:bg-slate-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500 dark:text-slate-400 dark:hover:bg-white/[0.06]"
    >
      <span
        data-testid="nav-health-dot"
        className={`inline-block h-1.5 w-1.5 rounded-full ${dotClass}`}
      />
      {health === "error" && (
        <span className="hidden text-[11px] text-amber-600 dark:text-amber-400 sm:inline">
          后端异常
        </span>
      )}
    </Link>
  );
}

export function Nav() {
  const pathname = usePathname();
  const [unread, setUnread] = useState(0);
  const [providerLabel, setProviderLabel] = useState("Mock 离线数据");
  const [providerClass, setProviderClass] = useState(
    "border-amber-200 bg-amber-50 text-amber-700 dark:border-amber-500/20 dark:bg-amber-500/10 dark:text-amber-300",
  );
  const [providerTitle, setProviderTitle] = useState("演示数据，非真实行情；不访问外部数据源");
  const [auth, setAuth] = useState<AuthMe | null>(null);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [realtimeMode, setRealtimeMode] = useState<RealtimeMode>("unknown");
  const [inSession, setInSession] = useState(false);
  const locked = Boolean(auth?.auth_required && !auth.authenticated);

  useEffect(() => {
    let active = true;
    setInSession(isTradingSessionClient());
    if (locked) return;
    const loadMode = () => {
      fetchLatestQuotes()
        .then((res) => {
          if (active) setRealtimeMode(res?.mode ?? "unknown");
        })
        .catch(() => undefined);
    };
    loadMode();
    const timer = window.setInterval(() => {
      setInSession(isTradingSessionClient());
      loadMode();
    }, 60_000);
    return () => {
      active = false;
      window.clearInterval(timer);
    };
  }, [locked]);

  const realtimeEnabled = realtimeMode === "direct" || realtimeMode === "ingest";
  const realtimeLabel = !realtimeEnabled ? "未启用" : inSession ? "实时" : "已休市";
  const realtimeDotClass = !realtimeEnabled
    ? "bg-slate-400"
    : inSession
      ? "bg-emerald-500"
      : "bg-amber-500";

  useEffect(() => {
    let active = true;
    fetchAuthMe()
      .then((me) => {
        if (active) setAuth(me);
      })
      .catch(() => undefined);
    return () => {
      active = false;
    };
  }, [pathname]);

  async function onLogout() {
    try {
      const res = await logoutAuth();
      setAuth(res);
    } catch {
      // ignore logout errors (cookie may already be gone)
    }
  }

  useEffect(() => {
    let active = true;
    if (locked) return () => { active = false; };
    fetchAlertEvents({ is_read: false, limit: 1 })
      .then((res) => {
        if (active) setUnread(res.total);
      })
      .catch(() => undefined);
    fetchDataSource()
      .then((ds) => {
        if (!active) return;
        const meta = dataSourceBadgeMeta(ds);
        let label = meta.label;
        const last = ds.last_sync;
        if (ds.is_mock === false && last?.started_at) {
          label = `${label} · ${formatDateTime(last.started_at).slice(5, 16)}`;
        }
        if (last && (last.status === "failed" || last.status === "partial")) {
          label = `${label} ⚠`;
        }
        setProviderLabel(label);
        setProviderClass(meta.className);
        setProviderTitle(meta.title);
      })
      .catch(() => undefined);
    return () => {
      active = false;
    };
  }, [pathname, locked]);

  useEffect(() => {
    setDrawerOpen(false);
  }, [pathname]);

  useEffect(() => {
    if (!drawerOpen) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") setDrawerOpen(false);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [drawerOpen]);

  function openCommand() {
    window.dispatchEvent(new Event("alphapilot:command"));
  }

  return (
    <>
      <aside
        data-testid="sidebar"
        className="fixed inset-y-0 left-0 z-40 hidden w-60 flex-col border-r border-slate-200 bg-white dark:border-white/10 dark:bg-[#0d111a] lg:flex"
      >
        <Brand />
        <div className="mx-4 h-px bg-slate-100 dark:bg-white/[0.06]" />
        <NavLinks pathname={pathname} unread={unread} locked={locked} />
        <div className="border-t border-slate-100 px-4 py-3 text-[10px] leading-relaxed text-slate-400 dark:border-white/[0.06] dark:text-slate-500">
          仅研究辅助 · 不构成投资建议
          <br />
          不接券商 · 手动下单
        </div>
      </aside>

      <header className="sticky top-0 z-30 border-b border-slate-200 bg-white/85 backdrop-blur-md dark:border-white/10 dark:bg-[#0b0e14]/85 lg:pl-60">
        <div className="flex h-14 items-center gap-2 px-3 sm:px-5">
          <button
            type="button"
            data-testid="mobile-menu-button"
            aria-label="打开导航菜单"
            aria-expanded={drawerOpen}
            onClick={() => setDrawerOpen(true)}
            className="flex h-8 w-8 items-center justify-center rounded-lg border border-slate-200 text-slate-600 dark:border-white/10 dark:text-slate-300 lg:hidden"
          >
            <svg aria-hidden="true" viewBox="0 0 24 24" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth="2">
              <path d="M4 6h16M4 12h16M4 18h16" />
            </svg>
          </button>

          <button
            type="button"
            data-testid="command-palette-trigger"
            onClick={openCommand}
            className="flex h-8 min-w-0 flex-1 items-center gap-2 rounded-lg border border-slate-200 bg-slate-50 px-2.5 text-left text-xs text-slate-500 transition-colors hover:border-slate-300 hover:bg-white dark:border-white/10 dark:bg-white/[0.04] dark:text-slate-400 dark:hover:border-white/20 dark:hover:bg-white/[0.07] sm:max-w-xs"
          >
            <svg aria-hidden="true" viewBox="0 0 24 24" className="h-3.5 w-3.5 shrink-0" fill="none" stroke="currentColor" strokeWidth="1.8">
              <circle cx="11" cy="11" r="7" />
              <path d="m16 16 4.5 4.5" />
            </svg>
            <span className="truncate">Search (⌘K)</span>
            <kbd className="ml-auto hidden rounded border border-slate-200 bg-white px-1.5 py-0.5 text-[10px] text-slate-400 dark:border-white/10 dark:bg-white/[0.05] dark:text-slate-500 sm:inline">
              ⌘K
            </kbd>
          </button>

          <div className="ml-auto flex items-center gap-1.5 sm:gap-2">
            <HealthIndicator />
            <span
              data-testid="realtime-status-dot"
              title={`实时报价：${realtimeLabel}（${realtimeMode}）`}
              className="hidden items-center gap-1 rounded-full border border-slate-200 px-2 py-0.5 text-[11px] text-slate-500 dark:border-white/10 dark:text-slate-400 sm:inline-flex"
            >
              <span className={`inline-block h-1.5 w-1.5 rounded-full ${realtimeDotClass}`} />
              {realtimeLabel}
            </span>
            <span
              data-testid="provider-badge"
              title={providerTitle}
              className={`hidden rounded-full border px-2 py-0.5 text-[11px] font-medium sm:inline ${providerClass}`}
            >
              {providerLabel}
            </span>
            {!locked && (
            <Link
              href="/alerts"
              aria-label={`告警中心${unread > 0 ? `（${unread} 条未读）` : ""}`}
              title="告警中心"
              className="relative flex h-8 w-8 items-center justify-center rounded-lg text-slate-500 transition-colors hover:bg-slate-100 hover:text-slate-900 dark:text-slate-400 dark:hover:bg-white/[0.06] dark:hover:text-white"
            >
              <svg aria-hidden="true" viewBox="0 0 24 24" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth="1.8">
                <path d="M6 17h12l-1.5-2.5V10a4.5 4.5 0 0 0-9 0v4.5L6 17Zm4 3h4" />
              </svg>
              {unread > 0 && (
                <span className="absolute -right-0.5 -top-0.5 flex h-4 min-w-4 items-center justify-center rounded-full bg-red-500 px-1 text-[9px] font-semibold text-white tabular-nums">
                  {unread > 99 ? "99+" : unread}
                </span>
              )}
            </Link>
            )}
            <ThemeToggle />
            {auth?.auth_required && (
              <span data-testid="auth-area" className="flex items-center gap-1.5 text-xs">
                {auth.authenticated ? (
                  <>
                    <span
                      data-testid="auth-username"
                      className="hidden max-w-[96px] truncate text-slate-600 dark:text-slate-300 sm:inline"
                    >
                      {auth.username}
                    </span>
                    <Link
                      data-testid="security-link"
                      href="/settings/security"
                      className="rounded-lg border border-slate-200 px-2 py-1 text-slate-600 transition-colors hover:bg-slate-100 dark:border-white/10 dark:text-slate-300 dark:hover:bg-white/[0.06]"
                    >
                      安全设置
                    </Link>
                    <button
                      type="button"
                      data-testid="auth-logout"
                      onClick={() => void onLogout()}
                      className="rounded-lg border border-slate-200 px-2 py-1 text-slate-600 transition-colors hover:bg-slate-100 dark:border-white/10 dark:text-slate-300 dark:hover:bg-white/[0.06]"
                    >
                      退出
                    </button>
                  </>
                ) : (
                  <Link
                    data-testid="auth-login-link"
                    href={`/login?next=${encodeURIComponent(pathname || "/")}`}
                    className="rounded-lg bg-slate-900 px-2.5 py-1 font-medium text-white transition-opacity hover:opacity-90 dark:bg-white dark:text-slate-900"
                  >
                    登录
                  </Link>
                )}
              </span>
            )}
          </div>
        </div>
      </header>
      {drawerOpen && (
        <div className="fixed inset-0 z-50 lg:hidden" data-testid="mobile-drawer">
          <button
            type="button"
            aria-label="关闭导航菜单"
            className="absolute inset-0 bg-slate-950/50 backdrop-blur-sm"
            onClick={() => setDrawerOpen(false)}
          />
          <aside className="absolute inset-y-0 left-0 flex w-64 flex-col border-r border-slate-200 bg-white shadow-xl dark:border-white/10 dark:bg-[#0d111a]">
            <div className="flex items-center justify-between pr-3">
              <Brand />
              <button
                type="button"
                aria-label="关闭导航菜单"
                onClick={() => setDrawerOpen(false)}
                className="flex h-8 w-8 items-center justify-center rounded-lg text-slate-500 hover:bg-slate-100 dark:hover:bg-white/[0.06]"
              >
                <svg aria-hidden="true" viewBox="0 0 24 24" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth="2">
                  <path d="M6 6l12 12M18 6 6 18" />
                </svg>
              </button>
            </div>
            <NavLinks pathname={pathname} unread={unread} locked={locked} onNavigate={() => setDrawerOpen(false)} />
          </aside>
        </div>
      )}
    </>
  );
}


