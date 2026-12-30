"use client";

import { useCallback, useEffect, useState } from "react";
import {
  ApiError,
  deletePasskey,
  disableTotp,
  enableTotp,
  fetchAuthAuditLogs,
  fetchAuthSessions,
  fetchPasskeys,
  fetchPasskeyRegisterOptions,
  fetchTotpStatus,
  revokeAuthSession,
  revokeOtherAuthSessions,
  setupTotp,
  verifyPasskeyRegistration,
  type AuthAuditLog,
  type AuthSessionInfo,
  type PasskeyInfo,
  type TotpSetup,
  type TotpStatus,
} from "@/lib/api";
import UserManagementPanel from "@/components/settings/UserManagementPanel";
import { createPasskeyCredential, isPasskeySupported } from "@/lib/webauthn-browser";
import { formatDateTime } from "@/lib/format";

const AUDIT_EVENT_LABELS: Record<string, string> = {
  login_success: "密码登录成功",
  login_failed: "登录失败",
  passkey_login: "Passkey 登录",
  totp_verified: "2FA 验证通过",
  logout: "退出登录",
  session_revoked: "会话吊销",
  user_created: "创建用户",
  user_updated: "更新用户",
};

function errText(err: unknown): string {
  return err instanceof ApiError ? `${err.code}: ${err.message}` : String(err);
}

/** Phase O security settings: optional TOTP 2FA + passkey management (login required). */
export default function SecuritySettingsPage() {
  const [needsLogin, setNeedsLogin] = useState(false);
  const [totp, setTotp] = useState<TotpStatus | null>(null);
  const [setup, setSetup] = useState<TotpSetup | null>(null);
  const [code, setCode] = useState("");
  const [recoveryCodes, setRecoveryCodes] = useState<string[] | null>(null);
  const [disablePassword, setDisablePassword] = useState("");
  const [disableCode, setDisableCode] = useState("");
  const [passkeys, setPasskeys] = useState<PasskeyInfo[]>([]);
  const [sessions, setSessions] = useState<AuthSessionInfo[]>([]);
  const [auditLogs, setAuditLogs] = useState<AuthAuditLog[]>([]);
  const [deviceName, setDeviceName] = useState("");
  const [passkeySupported, setPasskeySupported] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const loadAll = useCallback(async () => {
    try {
      const [status, keys, sessionRes, auditRes] = await Promise.all([
        fetchTotpStatus(),
        fetchPasskeys(),
        fetchAuthSessions().catch(() => null),
        fetchAuthAuditLogs().catch(() => null),
      ]);
      setTotp(status);
      setPasskeys(Array.isArray(keys) ? keys : []);
      setSessions(Array.isArray(sessionRes?.items) ? sessionRes.items : []);
      setAuditLogs(Array.isArray(auditRes?.items) ? auditRes.items : []);
      setNeedsLogin(false);
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) setNeedsLogin(true);
      else setError(errText(err));
    }
  }, []);

  useEffect(() => {
    setPasskeySupported(isPasskeySupported());
    void loadAll();
  }, [loadAll]);

  async function onSetup() {
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const res = await setupTotp();
      setSetup(res);
      setCode("");
    } catch (err) {
      setError(errText(err));
    } finally {
      setBusy(false);
    }
  }

  async function onEnable() {
    if (!code.trim()) {
      setError("请输入验证器中的 6 位动态码");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const res = await enableTotp(code.trim());
      setRecoveryCodes(res.recovery_codes);
      setSetup(null);
      setCode("");
      setNotice("两步验证已启用，请立即保存恢复码（仅显示一次）。");
      setTotp({ totp_enabled: true, recovery_codes_remaining: res.recovery_codes_count });
    } catch (err) {
      setError(errText(err));
    } finally {
      setBusy(false);
    }
  }

  async function onDisable() {
    if (!disablePassword && !disableCode) {
      setError("请填写当前密码或 6 位动态码/恢复码以关闭两步验证");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await disableTotp({
        password: disablePassword || undefined,
        code: disableCode || undefined,
      });
      setSetup(null);
      setRecoveryCodes(null);
      setDisablePassword("");
      setDisableCode("");
      setNotice("两步验证已关闭。");
      await loadAll();
    } catch (err) {
      setError(errText(err));
    } finally {
      setBusy(false);
    }
  }

  async function onAddPasskey() {
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const { challenge_id, options } = await fetchPasskeyRegisterOptions();
      const credential = await createPasskeyCredential(options);
      await verifyPasskeyRegistration({
        challenge_id,
        credential,
        device_name: deviceName.trim() || undefined,
      });
      setDeviceName("");
      setNotice("Passkey 已添加。");
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : errText(err));
    } finally {
      setBusy(false);
    }
  }

  async function onDeletePasskey(id: number) {
    setBusy(true);
    setError(null);
    try {
      await deletePasskey(id);
      setNotice("Passkey 已解绑。");
      await loadAll();
    } catch (err) {
      setError(errText(err));
    } finally {
      setBusy(false);
    }
  }

  async function onRevokeSession(id: number) {
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const res = await revokeAuthSession(id);
      setNotice(res.current ? "当前会话已吊销，请重新登录。" : "会话已吊销。");
      await loadAll();
    } catch (err) {
      setError(errText(err));
    } finally {
      setBusy(false);
    }
  }

  async function onRevokeOthers() {
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const res = await revokeOtherAuthSessions();
      setNotice(`已退出其他设备（${res.revoked_count} 个会话）。`);
      await loadAll();
    } catch (err) {
      setError(errText(err));
    } finally {
      setBusy(false);
    }
  }
  if (needsLogin) {
    return (
      <main className="mx-auto max-w-3xl p-6">
        <h1 className="mb-2 text-xl font-semibold">账号安全</h1>
        <div
          data-testid="security-login-required"
          className="rounded-lg border border-amber-300 bg-amber-50 p-4 text-sm text-amber-900 dark:border-amber-700 dark:bg-amber-950 dark:text-amber-100"
        >
          请先登录后再管理两步验证与 Passkey。{" "}
          <a href="/login?next=%2Fsettings%2Fsecurity" className="underline">
            前往登录
          </a>
        </div>
      </main>
    );
  }

  return (
    <main className="mx-auto max-w-3xl p-6">
      <h1 className="mb-1 text-xl font-semibold">账号安全</h1>
      <p className="mb-4 text-xs text-slate-500">
        可选的 TOTP 两步验证（2FA）与 Passkey / WebAuthn 通行密钥，不影响账号密码登录。
      </p>

      {error && (
        <div
          data-testid="security-error"
          className="mb-3 rounded border border-red-300 bg-red-50 px-3 py-2 text-xs text-red-700 dark:border-red-700 dark:bg-red-950 dark:text-red-200"
        >
          {error}
        </div>
      )}
      {notice && (
        <div
          data-testid="security-notice"
          className="mb-3 rounded border border-emerald-300 bg-emerald-50 px-3 py-2 text-xs text-emerald-800 dark:border-emerald-700 dark:bg-emerald-950 dark:text-emerald-200"
        >
          {notice}
        </div>
      )}

      {recoveryCodes && (
        <div
          data-testid="recovery-codes-panel"
          className="mb-4 rounded-lg border border-amber-300 bg-amber-50 p-4 dark:border-amber-700 dark:bg-amber-950"
        >
          <p className="mb-2 text-sm font-medium text-amber-900 dark:text-amber-100">
            一次性恢复码（请离线保存，仅显示这一次）
          </p>
          <ul
            data-testid="recovery-codes-list"
            className="grid grid-cols-2 gap-1 font-mono text-xs text-amber-900 sm:grid-cols-3 dark:text-amber-100"
          >
            {recoveryCodes.map((rc) => (
              <li key={rc}>{rc}</li>
            ))}
          </ul>
          <button
            type="button"
            data-testid="recovery-codes-dismiss"
            onClick={() => setRecoveryCodes(null)}
            className="mt-3 rounded border border-amber-400 px-3 py-1 text-xs"
          >
            我已保存，关闭
          </button>
        </div>
      )}
      <section
        data-testid="totp-section"
        className="mb-6 rounded-xl border border-slate-200 p-4 dark:border-white/10"
      >
        <div className="mb-2 flex items-center justify-between">
          <h2 className="text-base font-semibold">两步验证（TOTP）</h2>
          <span
            data-testid="totp-status-badge"
            className={`rounded px-2 py-0.5 text-xs ${
              totp?.totp_enabled
                ? "bg-emerald-100 text-emerald-800 dark:bg-emerald-900 dark:text-emerald-200"
                : "bg-slate-100 text-slate-600 dark:bg-white/[0.04] dark:text-slate-300"
            }`}
          >
            {totp?.totp_enabled
              ? `已启用 · 剩余恢复码 ${totp.recovery_codes_remaining}`
              : "未启用"}
          </span>
        </div>

        {!totp?.totp_enabled && !setup && (
          <button
            type="button"
            data-testid="totp-setup-btn"
            onClick={() => void onSetup()}
            disabled={busy}
            className="rounded bg-slate-900 px-3 py-1.5 text-sm text-white disabled:opacity-40 dark:bg-slate-100 dark:text-slate-900"
          >
            开始设置两步验证
          </button>
        )}

        {setup && !totp?.totp_enabled && (
          <div data-testid="totp-setup-panel" className="text-sm">
            <p className="mb-2 text-xs text-slate-600 dark:text-slate-300">
              在验证器 App（如 Google Authenticator / 1Password / Aegis）中手动添加以下密钥，然后输入生成的 6 位动态码完成绑定。
            </p>
            <div className="mb-3 rounded bg-slate-100 p-3 text-xs dark:bg-white/[0.04]">
              <p className="mb-1">
                账号：<span className="font-mono">{setup.account}</span> · 发行方：
                <span className="font-mono">{setup.issuer}</span>
              </p>
              <p className="mb-1">手动密钥（Base32）：</p>
              <code data-testid="totp-secret" className="break-all font-mono text-sm">
                {setup.secret}
              </code>
              <p className="mt-2">otpauth 链接：</p>
              <code className="break-all font-mono text-[11px] text-slate-500">
                {setup.otpauth_uri}
              </code>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <input
                data-testid="totp-enable-code"
                value={code}
                onChange={(e) => setCode(e.target.value)}
                placeholder="6 位动态码"
                inputMode="numeric"
                className="w-40 rounded border border-slate-300 px-2 py-1.5 text-sm dark:border-white/10 dark:bg-white/[0.04]"
              />
              <button
                type="button"
                data-testid="totp-enable-btn"
                onClick={() => void onEnable()}
                disabled={busy}
                className="rounded bg-slate-900 px-3 py-1.5 text-sm text-white disabled:opacity-40 dark:bg-slate-100 dark:text-slate-900"
              >
                确认启用
              </button>
              <button
                type="button"
                data-testid="totp-setup-cancel"
                onClick={() => setSetup(null)}
                className="text-xs text-slate-500 hover:underline"
              >
                取消
              </button>
            </div>
          </div>
        )}

        {totp?.totp_enabled && (
          <div data-testid="totp-disable-panel" className="text-sm">
            <p className="mb-2 text-xs text-slate-600 dark:text-slate-300">
              关闭两步验证需要验证当前密码或动态码 / 恢复码。
            </p>
            <div className="flex flex-wrap items-center gap-2">
              <input
                data-testid="totp-disable-password"
                type="password"
                value={disablePassword}
                onChange={(e) => setDisablePassword(e.target.value)}
                placeholder="当前密码"
                className="w-40 rounded border border-slate-300 px-2 py-1.5 text-sm dark:border-white/10 dark:bg-white/[0.04]"
              />
              <input
                data-testid="totp-disable-code"
                value={disableCode}
                onChange={(e) => setDisableCode(e.target.value)}
                placeholder="动态码 / 恢复码"
                className="w-40 rounded border border-slate-300 px-2 py-1.5 text-sm dark:border-white/10 dark:bg-white/[0.04]"
              />
              <button
                type="button"
                data-testid="totp-disable-btn"
                onClick={() => void onDisable()}
                disabled={busy}
                className="rounded border border-red-400 px-3 py-1.5 text-sm text-red-700 disabled:opacity-40 dark:text-red-300"
              >
                关闭两步验证
              </button>
            </div>
          </div>
        )}
      </section>
      <section
        data-testid="passkey-section"
        className="rounded-xl border border-slate-200 p-4 dark:border-white/10"
      >
        <h2 className="mb-2 text-base font-semibold">Passkey / 通行密钥</h2>
        {!passkeySupported && (
          <p data-testid="passkey-unsupported" className="mb-2 text-xs text-slate-500">
            当前浏览器不支持 WebAuthn / Passkey，可在支持的系统与浏览器中管理。
          </p>
        )}
        {passkeySupported && (
          <div className="mb-3 flex flex-wrap items-center gap-2">
            <input
              data-testid="passkey-device-name"
              value={deviceName}
              onChange={(e) => setDeviceName(e.target.value)}
              placeholder="设备名称（可选），如 我的笔记本"
              className="w-56 rounded border border-slate-300 px-2 py-1.5 text-sm dark:border-white/10 dark:bg-white/[0.04]"
            />
            <button
              type="button"
              data-testid="passkey-add-btn"
              onClick={() => void onAddPasskey()}
              disabled={busy}
              className="rounded bg-slate-900 px-3 py-1.5 text-sm text-white disabled:opacity-40 dark:bg-slate-100 dark:text-slate-900"
            >
              添加 Passkey
            </button>
          </div>
        )}
        {passkeys.length === 0 ? (
          <p data-testid="passkey-empty" className="text-xs text-slate-500">
            尚未绑定 Passkey。
          </p>
        ) : (
          <ul data-testid="passkey-list" className="space-y-2">
            {passkeys.map((pk) => (
              <li
                key={pk.id}
                data-testid={`passkey-item-${pk.id}`}
                className="flex flex-wrap items-center justify-between gap-2 rounded border border-slate-200 px-3 py-2 text-xs dark:border-white/10"
              >
                <span>
                  <span className="font-medium">{pk.device_name || `Passkey #${pk.id}`}</span>
                  <span className="ml-2 text-slate-500">
                    创建 {pk.created_at.slice(0, 10)}
                    {pk.last_used_at ? ` · 最近使用 ${pk.last_used_at.slice(0, 10)}` : " · 未使用"}
                  </span>
                </span>
                <button
                  type="button"
                  data-testid={`passkey-delete-${pk.id}`}
                  onClick={() => void onDeletePasskey(pk.id)}
                  disabled={busy}
                  className="rounded border border-red-400 px-2 py-1 text-red-700 disabled:opacity-40 dark:text-red-300"
                >
                  解绑
                </button>
              </li>
            ))}
          </ul>
        )}
      </section>
      <section
        data-testid="sessions-section"
        className="mt-6 rounded-xl border border-slate-200 p-4 dark:border-white/10"
      >
        <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-base font-semibold">活跃会话管理</h2>
            <p className="text-xs text-slate-500">
              列出当前账号未吊销且未过期的登录设备；可单独吊销或一键退出其他设备。
            </p>
          </div>
          <button
            type="button"
            data-testid="revoke-others-btn"
            onClick={() => void onRevokeOthers()}
            disabled={busy || sessions.filter((s) => !s.is_current).length === 0}
            className="rounded border border-red-400 px-3 py-1.5 text-xs text-red-700 disabled:opacity-40 dark:text-red-300"
          >
            一键退出其他设备
          </button>
        </div>
        {sessions.length === 0 ? (
          <p data-testid="sessions-empty" className="text-xs text-slate-500">
            暂无活跃会话。
          </p>
        ) : (
          <div className="overflow-x-auto rounded-lg border border-slate-200 dark:border-white/10">
            <table className="w-full text-xs tabular-nums">
              <thead className="bg-slate-50 text-left text-slate-500 dark:bg-white/[0.04]">
                <tr>
                  <th className="px-3 py-2">设备 / 浏览器</th>
                  <th className="px-3 py-2">IP</th>
                  <th className="px-3 py-2">最近活跃</th>
                  <th className="px-3 py-2">过期时间</th>
                  <th className="px-3 py-2 text-right">操作</th>
                </tr>
              </thead>
              <tbody>
                {sessions.map((sess) => (
                  <tr
                    key={sess.id}
                    data-testid={`session-row-${sess.id}`}
                    className="border-t border-slate-100 dark:border-white/[0.06]"
                  >
                    <td className="px-3 py-2">
                      <span>{sess.user_agent}</span>
                      {sess.is_current && (
                        <span
                          data-testid="session-current-badge"
                          className="ml-2 rounded bg-emerald-100 px-1.5 py-0.5 text-[10px] text-emerald-800 dark:bg-emerald-900 dark:text-emerald-200"
                        >
                          当前设备
                        </span>
                      )}
                    </td>
                    <td className="px-3 py-2 font-mono">{sess.ip_address ?? "--"}</td>
                    <td className="px-3 py-2">{formatDateTime(sess.last_seen_at)}</td>
                    <td className="px-3 py-2">{formatDateTime(sess.expires_at)}</td>
                    <td className="px-3 py-2 text-right">
                      <button
                        type="button"
                        data-testid={`session-revoke-${sess.id}`}
                        onClick={() => void onRevokeSession(sess.id)}
                        disabled={busy}
                        className="rounded border border-red-400 px-2 py-1 text-red-700 disabled:opacity-40 dark:text-red-300"
                      >
                        吊销
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <section
        data-testid="audit-logs-section"
        className="mt-6 rounded-xl border border-slate-200 p-4 dark:border-white/10"
      >
        <h2 className="mb-1 text-base font-semibold">最近登录记录</h2>
        <p className="mb-2 text-xs text-slate-500">
          登录、2FA 验证、登出与会话吊销审计（不记录密码或令牌内容）。
        </p>
        {auditLogs.length === 0 ? (
          <p data-testid="audit-logs-empty" className="text-xs text-slate-500">
            暂无登录审计记录。
          </p>
        ) : (
          <div className="overflow-x-auto rounded-lg border border-slate-200 dark:border-white/10">
            <table className="w-full text-xs tabular-nums">
              <thead className="bg-slate-50 text-left text-slate-500 dark:bg-white/[0.04]">
                <tr>
                  <th className="px-3 py-2">时间</th>
                  <th className="px-3 py-2">事件</th>
                  <th className="px-3 py-2">IP</th>
                  <th className="px-3 py-2">设备</th>
                </tr>
              </thead>
              <tbody>
                {auditLogs.map((log) => (
                  <tr
                    key={log.id}
                    data-testid={`audit-row-${log.id}`}
                    className="border-t border-slate-100 dark:border-white/[0.06]"
                  >
                    <td className="px-3 py-2">{formatDateTime(log.created_at)}</td>
                    <td className="px-3 py-2">
                      {AUDIT_EVENT_LABELS[log.event_type] ?? log.event_type}
                    </td>
                    <td className="px-3 py-2 font-mono">{log.ip_address ?? "--"}</td>
                    <td className="px-3 py-2">{log.user_agent}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <UserManagementPanel />
    </main>
  );
}
