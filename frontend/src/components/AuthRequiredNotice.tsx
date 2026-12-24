"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

/** Friendly lock banner shown instead of raw 401 errors on protected pages (Phase N). */
export default function AuthRequiredNotice({ what }: { what?: string }) {
  const pathname = usePathname();
  const next = encodeURIComponent(pathname || "/");
  return (
    <div
      data-testid="auth-required-notice"
      className="mb-4 rounded-lg border border-amber-300 bg-amber-50 p-4 text-sm text-amber-900 dark:border-amber-700 dark:bg-amber-950 dark:text-amber-100"
    >
      <p className="font-medium">
        登录后即可管理自选股、提醒与个人账本{what ? `（${what}）` : ""}。
      </p>
      <p className="mt-1 text-xs">
        当前站点开启了登录保护（AUTH_REQUIRED=true），未登录时仅可浏览公开行情与研究数据。
      </p>
      <Link
        data-testid="auth-required-login-link"
        href={`/login?next=${next}`}
        className="mt-2 inline-block rounded bg-slate-900 px-3 py-1.5 text-xs text-white dark:bg-slate-100 dark:text-slate-900"
      >
        前往登录
      </Link>
    </div>
  );
}
