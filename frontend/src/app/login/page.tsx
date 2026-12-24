"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { ApiError, fetchAuthMe, loginAuth } from "@/lib/api";

/** Phase N login page: username/password -> signed HttpOnly session cookie. */
export default function LoginPage() {
  const router = useRouter();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [next, setNext] = useState("/");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const target = params.get("next");
    if (target && target.startsWith("/")) setNext(target);
    fetchAuthMe()
      .then((me) => {
        if (me.authenticated) router.replace(target && target.startsWith("/") ? target : "/");
      })
      .catch(() => undefined);
  }, [router]);

  async function onSubmit() {
    if (!username.trim() || !password) {
      setError("请输入用户名与密码");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const me = await loginAuth(username.trim(), password);
      if (me.authenticated) {
        router.replace(next);
      } else {
        setError("登录失败，请重试");
      }
    } catch (err) {
      setError(err instanceof ApiError ? `${err.code}: ${err.message}` : "登录失败");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="mx-auto max-w-md p-6">
      <h1 className="mb-2 text-xl font-semibold">登录</h1>
      <p className="mb-4 text-xs text-slate-500">
        登录后可管理自选股、提醒、个人账本与系统同步；未登录仅可浏览公开行情与研究数据。
      </p>
      <form
        data-testid="login-form"
        onSubmit={(e) => {
          e.preventDefault();
          void onSubmit();
        }}
        className="rounded-lg border border-slate-200 p-4 dark:border-slate-700"
      >
        <label className="mb-3 block text-xs text-slate-600 dark:text-slate-300">
          <span className="mb-1 block">用户名</span>
          <input
            data-testid="login-username"
            value={username}
            onChange={(e) => setUsername(e.target.value)}
            autoComplete="username"
            className="w-full rounded border border-slate-300 px-2 py-1.5 text-sm dark:border-slate-600 dark:bg-slate-800"
          />
        </label>
        <label className="mb-3 block text-xs text-slate-600 dark:text-slate-300">
          <span className="mb-1 block">密码</span>
          <input
            data-testid="login-password"
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            autoComplete="current-password"
            className="w-full rounded border border-slate-300 px-2 py-1.5 text-sm dark:border-slate-600 dark:bg-slate-800"
          />
        </label>
        <div className="flex flex-wrap items-center gap-3">
          <button
            type="submit"
            data-testid="login-submit"
            disabled={busy}
            className="rounded bg-slate-900 px-4 py-1.5 text-sm text-white disabled:opacity-40 dark:bg-slate-100 dark:text-slate-900"
          >
            {busy ? "登录中…" : "登录"}
          </button>
          <Link href="/" className="text-xs text-slate-500 hover:underline">
            返回首页
          </Link>
          {error && (
            <span data-testid="login-error" className="text-xs text-red-600 dark:text-red-400">
              {error}
            </span>
          )}
        </div>
      </form>
    </main>
  );
}
