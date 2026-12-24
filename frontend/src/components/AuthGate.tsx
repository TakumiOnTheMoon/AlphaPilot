"use client";

import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { fetchAuthMe, type AuthMe } from "@/lib/api";
import { buildLoginHref } from "@/lib/auth-redirect";

/** Phase U Stage 1: redirect unauthenticated guests to /login?next=... when auth is required. */
export default function AuthGate({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const isLogin = pathname === "/login";
  const [me, setMe] = useState<AuthMe | null>(null);
  const [resolved, setResolved] = useState(false);

  useEffect(() => {
    if (isLogin) return;
    let active = true;
    fetchAuthMe()
      .then((res) => {
        if (!active) return;
        setMe(res);
        setResolved(true);
        if (res.auth_required && !res.authenticated) {
          const fullPath = `${window.location.pathname}${window.location.search || ""}`;
          router.replace(buildLoginHref(fullPath));
        }
      })
      .catch(() => {
        if (active) setResolved(true);
      });
    return () => {
      active = false;
    };
  }, [isLogin, pathname, router]);

  if (isLogin) return <>{children}</>;
  const locked = Boolean(me?.auth_required && !me.authenticated);
  if (!resolved || locked) {
    return (
      <div
        data-testid="auth-gate-pending"
        className="mx-auto max-w-md p-6 text-sm text-slate-500 dark:text-slate-400"
      >
        {locked ? "登录保护已开启，正在前往登录页…" : "正在校验登录状态…"}
      </div>
    );
  }
  return <>{children}</>;
}
