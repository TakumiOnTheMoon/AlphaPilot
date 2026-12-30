"use client";

import { useCallback, useEffect, useState } from "react";
import {
  ApiError,
  createManagedUser,
  fetchManagedUsers,
  updateManagedUser,
  type ManagedUser,
} from "@/lib/api";
import { formatDateTime } from "@/lib/format";

function errText(err: unknown): string {
  return err instanceof ApiError ? `${err.code}: ${err.message}` : String(err);
}

/** Admin-only user management: create users, toggle activation, change roles, reset passwords. */
export default function UserManagementPanel() {
  const [users, setUsers] = useState<ManagedUser[]>([]);
  const [loading, setLoading] = useState(true);
  const [forbidden, setForbidden] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [createdPassword, setCreatedPassword] = useState<string | null>(null);
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [role, setRole] = useState<"admin" | "viewer">("viewer");
  const [resetInputs, setResetInputs] = useState<Record<number, string>>({});
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await fetchManagedUsers();
      setUsers(Array.isArray(res.items) ? res.items : []);
      setForbidden(false);
    } catch (err) {
      if (err instanceof ApiError && (err.status === 403 || err.status === 401)) {
        setForbidden(true);
      } else {
        setError(errText(err));
      }
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  async function onCreate() {
    setBusy(true);
    setError(null);
    setNotice(null);
    setCreatedPassword(null);
    try {
      const res = await createManagedUser({
        username: username.trim(),
        password: password.trim() || undefined,
        role,
      });
      setCreatedPassword(res.generated_password);
      setNotice(`已创建用户 ${res.user.username}（${res.user.role}）`);
      setUsername("");
      setPassword("");
      await load();
    } catch (err) {
      setError(errText(err));
    } finally {
      setBusy(false);
    }
  }

  async function onToggle(user: ManagedUser) {
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      await updateManagedUser(user.id, { is_active: !user.is_active });
      setNotice(`${user.username} 已${user.is_active ? "停用" : "启用"}`);
      await load();
    } catch (err) {
      setError(errText(err));
    } finally {
      setBusy(false);
    }
  }

  async function onRole(user: ManagedUser, nextRole: "admin" | "viewer") {
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      await updateManagedUser(user.id, { role: nextRole });
      setNotice(`${user.username} 角色已更新为 ${nextRole}`);
      await load();
    } catch (err) {
      setError(errText(err));
    } finally {
      setBusy(false);
    }
  }

  async function onResetPassword(user: ManagedUser) {
    const next = (resetInputs[user.id] ?? "").trim();
    if (!next) {
      setError("请输入至少 8 位的新密码");
      return;
    }
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      await updateManagedUser(user.id, { password: next });
      setResetInputs((prev) => ({ ...prev, [user.id]: "" }));
      setNotice(`${user.username} 密码已重置（仅以 PBKDF2 哈希保存）`);
    } catch (err) {
      setError(errText(err));
    } finally {
      setBusy(false);
    }
  }

  if (forbidden) {
    return (
      <section
        data-testid="user-management-panel"
        className="mt-6 rounded-xl border border-slate-200 p-4 dark:border-white/10"
      >
        <h2 className="mb-1 text-base font-semibold">多用户管理</h2>
        <p data-testid="user-management-forbidden" className="text-xs text-slate-500">
          仅管理员可创建与管理用户账号。
        </p>
      </section>
    );
  }

  return (
    <section
      data-testid="user-management-panel"
      className="mt-6 rounded-xl border border-slate-200 p-4 dark:border-white/10"
    >
      <h2 className="mb-1 text-base font-semibold">多用户管理</h2>
      <p className="mb-3 text-xs text-slate-500">
        管理员创建/启用/停用账号与分配角色；密码仅以 PBKDF2 哈希保存，自动生成密码仅显示一次。
      </p>
      <div data-testid="user-create-form" className="mb-3 flex flex-wrap items-end gap-2 text-xs">
        <label className="block">
          <span className="mb-1 block text-slate-500">用户名</span>
          <input
            data-testid="user-create-username"
            value={username}
            onChange={(e) => setUsername(e.target.value)}
            placeholder="3~64 位字母/数字/_.-"
            className="w-44 rounded border border-slate-300 px-2 py-1 dark:border-white/10 dark:bg-white/[0.04]"
          />
        </label>
        <label className="block">
          <span className="mb-1 block text-slate-500">密码（留空自动生成）</span>
          <input
            data-testid="user-create-password"
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            placeholder="可选，至少 8 位"
            className="w-44 rounded border border-slate-300 px-2 py-1 dark:border-white/10 dark:bg-white/[0.04]"
          />
        </label>
        <label className="block">
          <span className="mb-1 block text-slate-500">角色</span>
          <select
            data-testid="user-create-role"
            value={role}
            onChange={(e) => setRole(e.target.value as "admin" | "viewer")}
            className="rounded border border-slate-300 px-2 py-1 dark:border-white/10 dark:bg-white/[0.04]"
          >
            <option value="viewer">viewer</option>
            <option value="admin">admin</option>
          </select>
        </label>
        <button
          type="button"
          data-testid="user-create-submit"
          disabled={busy || !username.trim()}
          onClick={() => void onCreate()}
          className="rounded bg-slate-900 px-3 py-1 text-white disabled:opacity-40 dark:bg-slate-100 dark:text-slate-900"
        >
          创建用户
        </button>
      </div>
      {createdPassword && (
        <div
          data-testid="user-created-password"
          className="mb-3 rounded-lg border border-emerald-300 bg-emerald-50 px-3 py-2 text-xs text-emerald-800 dark:border-emerald-500/30 dark:bg-emerald-500/10 dark:text-emerald-300"
        >
          一次性初始密码（立即转交用户，关闭后不再显示）：
          <code className="ml-1 font-mono font-semibold select-all">{createdPassword}</code>
        </div>
      )}
      {error && <p data-testid="user-management-error" className="mb-2 text-xs text-red-600">{error}</p>}
      {notice && <p data-testid="user-management-notice" className="mb-2 text-xs text-emerald-600">{notice}</p>}

      {loading ? (
        <p data-testid="user-management-loading" className="text-xs text-slate-500">
          正在加载用户…
        </p>
      ) : (
        <div className="overflow-x-auto rounded-lg border border-slate-200 dark:border-white/10">
          <table data-testid="user-list" className="w-full text-xs tabular-nums">
            <thead className="bg-slate-50 text-left text-slate-500 dark:bg-white/[0.04]">
              <tr>
                <th className="px-2 py-1.5">ID</th>
                <th className="px-2 py-1.5">用户名</th>
                <th className="px-2 py-1.5">角色</th>
                <th className="px-2 py-1.5">状态</th>
                <th className="px-2 py-1.5">2FA / Passkey</th>
                <th className="px-2 py-1.5">重置密码</th>
                <th className="px-2 py-1.5">操作</th>
              </tr>
            </thead>
            <tbody>
              {users.map((u) => (
                <tr
                  key={u.id}
                  data-testid={`user-row-${u.id}`}
                  className="border-t border-slate-100 dark:border-white/[0.06]"
                >
                  <td className="px-2 py-1.5">{u.id}</td>
                  <td className="px-2 py-1.5 font-medium">{u.username}</td>
                  <td className="px-2 py-1.5">
                    <select
                      data-testid={`user-role-${u.id}`}
                      value={u.role}
                      disabled={busy}
                      onChange={(e) => void onRole(u, e.target.value as "admin" | "viewer")}
                      className="rounded border border-slate-300 px-1 py-0.5 dark:border-white/10 dark:bg-white/[0.04]"
                    >
                      <option value="viewer">viewer</option>
                      <option value="admin">admin</option>
                    </select>
                  </td>
                  <td className="px-2 py-1.5">{u.is_active ? "启用" : "停用"}</td>
                  <td className="px-2 py-1.5">
                    {u.totp_enabled ? "2FA" : "-"} / {u.passkey_count}
                  </td>
                  <td className="px-2 py-1.5">
                    <span className="inline-flex items-center gap-1">
                      <input
                        data-testid={`user-password-input-${u.id}`}
                        type="password"
                        placeholder="新密码 ≥8 位"
                        value={resetInputs[u.id] ?? ""}
                        onChange={(e) => setResetInputs((prev) => ({ ...prev, [u.id]: e.target.value }))}
                        className="w-28 rounded border border-slate-300 px-1 py-0.5 dark:border-white/10 dark:bg-white/[0.04]"
                      />
                      <button
                        type="button"
                        data-testid={`user-password-submit-${u.id}`}
                        disabled={busy}
                        onClick={() => void onResetPassword(u)}
                        className="rounded border border-slate-300 px-1.5 py-0.5 disabled:opacity-40 dark:border-white/10"
                      >
                        重置
                      </button>
                    </span>
                  </td>
                  <td className="px-2 py-1.5">
                    <button
                      type="button"
                      data-testid={`user-toggle-${u.id}`}
                      disabled={busy}
                      onClick={() => void onToggle(u)}
                      className="rounded border border-slate-300 px-2 py-0.5 disabled:opacity-40 dark:border-white/10"
                    >
                      {u.is_active ? "停用" : "启用"}
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <p className="mt-2 text-[11px] text-slate-400">
        最近创建：{users.length > 0 ? formatDateTime(users[users.length - 1].created_at ?? "") : "—"}
      </p>
    </section>
  );
}

