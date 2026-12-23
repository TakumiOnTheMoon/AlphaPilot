"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { fetchAlertEvents, fetchDataSource } from "@/lib/api";
import { dataSourceBadgeMeta } from "@/lib/data-source";
import { formatDateTime } from "@/lib/format";

const NAV_ITEMS = [
  { href: "/", label: "市场总览" },
  { href: "/securities", label: "标的搜索" },
  { href: "/watchlist", label: "自选股" },
  { href: "/portfolio", label: "持仓与账本" },
  { href: "/backtest", label: "策略回测" },
  { href: "/alerts", label: "提醒中心" },
  { href: "/system", label: "数据健康" },
];

export function Nav() {
  const pathname = usePathname();
  const [unread, setUnread] = useState(0);
  const [providerLabel, setProviderLabel] = useState("Mock 离线数据");
  const [providerClass, setProviderClass] = useState(
    "bg-amber-100 text-amber-800 dark:bg-amber-900 dark:text-amber-200",
  );
  const [providerTitle, setProviderTitle] = useState("演示数据，非真实行情；不访问外部数据源");
  useEffect(() => {
    let active = true;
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
  }, [pathname]);
  return (
    <header className="border-b border-slate-200 bg-white/90 dark:border-slate-700 dark:bg-slate-900/90">
      <div className="mx-auto flex max-w-6xl flex-wrap items-center gap-2 px-4 py-3">
        <Link href="/" className="mr-4 font-semibold tracking-tight">
          AlphaPilot
        </Link>
        <nav className="flex flex-wrap items-center gap-1">
          {NAV_ITEMS.map((item) => {
            const active =
              item.href === "/" ? pathname === "/" : pathname?.startsWith(item.href);
            return (
              <Link
                key={item.href}
                href={item.href}
                aria-current={active ? "page" : undefined}
                className={`rounded px-3 py-1.5 text-sm transition-colors ${
                  active
                    ? "bg-slate-900 text-white dark:bg-slate-100 dark:text-slate-900"
                    : "text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800"
                }`}
              >
                {item.label}
                {item.href === "/alerts" && unread > 0 && (
                  <span
                    data-testid="unread-badge"
                    className="ml-1 rounded-full bg-red-600 px-1.5 py-0.5 text-[10px] text-white"
                  >
                    {unread}
                  </span>
                )}
              </Link>
            );
          })}
        </nav>
        <span
          data-testid="provider-badge"
          title={providerTitle}
          className={`ml-auto rounded px-2 py-0.5 text-xs font-medium ${providerClass}`}
        >
          {providerLabel}
        </span>
      </div>
    </header>
  );
}
