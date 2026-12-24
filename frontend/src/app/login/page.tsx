"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import {
  ApiError,
  fetchAuthMe,
  fetchPasskeyLoginOptions,
  loginAuth,
  verifyLogin2fa,
  verifyPasskeyLogin,
} from "@/lib/api";
import { getPasskeyCredential, isPasskeySupported } from "@/lib/webauthn-browser";
import { sanitizeNextPath } from "@/lib/auth-redirect";

/** Phase N/O login page: password (+ optional 2FA step) or passkey -> session cookie. */
export default function LoginPage() {
  const router = useRouter();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [code, setCode] = useState("");
  const [mfaChallenge, setMfaChallenge] = useState<string | null>(null);
  const [passkeySupported, setPasskeySupported] = useState(false);
  const [next, setNext] = useState("/");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    setPasskeySupported(isPasskeySupported());
    const params = new URLSearchParams(window.location.search);
    const target = sanitizeNextPath(params.get("next"), "/");
    setNext(target);
    fetchAuthMe()
      .then((me) => {
        if (me.authenticated) router.replace(target);
      })
      .catch(() => undefined);
  }, [router]);

  function errText(err: unknown): string {
    return err instanceof ApiError ? `${err.code}: ${err.message}` : "登录失败";
  }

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
      } else if (me.mfa_required && me.mfa_challenge_token) {
        setMfaChallenge(me.mfa_challenge_token);
        setCode("");
      } else {
        setError("登录失败，请重试");
      }
    } catch (err) {
      setError(errText(err));
    } finally {
      setBusy(false);
    }
  }

  async function onVerify2fa() {
    if (!mfaChallenge) return;
    if (!code.trim()) {
      setError("请输入 6 位动态码或恢复码");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const me = await verifyLogin2fa(mfaChallenge, code.trim());
      if (me.authenticated) {
        router.replace(next);
      } else {
        setError("两步验证未通过");
      }
    } catch (err) {
      setError(errText(err));
    } finally {
      setBusy(false);
    }
  }

  async function onPasskeyLogin() {
    setBusy(true);
    setError(null);
    try {
      const { challenge_id, options } = await fetchPasskeyLoginOptions(
        username.trim() || undefined,
      );
      const credential = await getPasskeyCredential(options);
      const me = await verifyPasskeyLogin({ challenge_id, credential });
      if (me.authenticated) {
        router.replace(next);
      } else {
        setError("Passkey 登录未通过");
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : errText(err));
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
      {mfaChallenge ? (
        <form
          data-testid="login-mfa-form"
          onSubmit={(e) => {
            e.preventDefault();
            void onVerify2fa();
          }}
          className="rounded-xl border border-slate-200 p-4 dark:border-white/10"
        >
          <p className="mb-3 text-sm">两步验证：请输入 6 位动态码，或使用一次性恢复码。</p>
          <label className="mb-3 block text-xs text-slate-600 dark:text-slate-300">
            <span className="mb-1 block">动态码 / 恢复码</span>
            <input
              data-testid="login-mfa-code"
              value={code}
              onChange={(e) => setCode(e.target.value)}
              autoComplete="one-time-code"
              placeholder="123456 或 xxxx-xxxx"
              className="w-full rounded border border-slate-300 px-2 py-1.5 text-sm dark:border-white/10 dark:bg-white/[0.04]"
            />
          </label>
          <div className="flex flex-wrap items-center gap-3">
            <button
              type="submit"
              data-testid="login-mfa-submit"
              disabled={busy}
              className="rounded bg-slate-900 px-4 py-1.5 text-sm text-white disabled:opacity-40 dark:bg-slate-100 dark:text-slate-900"
            >
              {busy ? "校验中…" : "验证并登录"}
            </button>
            <button
              type="button"
              data-testid="login-mfa-cancel"
              onClick={() => {
                setMfaChallenge(null);
              }}
              className="text-xs text-slate-500 hover:underline"
            >
              返回上一步
            </button>
            {error && (
              <span data-testid="login-error" className="text-xs text-red-600 dark:text-red-400">
                {error}
              </span>
            )}
          </div>
        </form>
      ) : (
        <>
      <form
        data-testid="login-form"
        onSubmit={(e) => {
          e.preventDefault();
          void onSubmit();
        }}
        className="rounded-xl border border-slate-200 p-4 dark:border-white/10"
      >
        <label className="mb-3 block text-xs text-slate-600 dark:text-slate-300">
          <span className="mb-1 block">用户名</span>
          <input
            data-testid="login-username"
            value={username}
            onChange={(e) => setUsername(e.target.value)}
            autoComplete="username webauthn"
            className="w-full rounded border border-slate-300 px-2 py-1.5 text-sm dark:border-white/10 dark:bg-white/[0.04]"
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
            className="w-full rounded border border-slate-300 px-2 py-1.5 text-sm dark:border-white/10 dark:bg-white/[0.04]"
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

          {passkeySupported ? (
            <div className="mt-4">
              <button
                type="button"
                data-testid="login-passkey-btn"
                onClick={() => void onPasskeyLogin()}
                disabled={busy}
                className="w-full rounded border border-slate-300 px-4 py-1.5 text-sm hover:bg-slate-100 disabled:opacity-40 dark:border-white/10 dark:hover:bg-white/[0.06]"
              >
                {busy ? "等待通行密钥…" : "使用 Passkey 登录"}
              </button>
              <p className="mt-1 text-[11px] text-slate-500">
                无需密码：使用当前设备的指纹 / 面容 / 安全密钥（可留空用户名进行无用户名登录）。
              </p>
            </div>
          ) : (
            <p data-testid="passkey-unavailable-hint" className="mt-4 text-[11px] text-slate-500">
              当前浏览器不支持 Passkey，请使用账号密码登录。
            </p>
          )}
        </>
      )}
    </main>
  );
}
