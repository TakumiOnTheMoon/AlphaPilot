import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

const replaceSpy = vi.hoisted(() => vi.fn());

vi.mock("next/navigation", () => ({
  usePathname: () => "/portfolio",
  useRouter: () => ({ replace: replaceSpy, push: vi.fn() }),
}));

import LoginPage from "@/app/login/page";
import PortfolioPage from "@/app/portfolio/page";
import SecuritySettingsPage from "@/app/settings/security/page";
import { Nav } from "@/components/Nav";
import { base64urlToBuffer, isPasskeySupported, prepareRequestOptions } from "@/lib/webauthn-browser";

function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status });
}

const authRequiredGuest = {
  auth_required: true,
  authenticated: false,
  username: null,
  role: null,
  user_id: null,
  expires_at: null,
};

const authRequiredAdmin = {
  auth_required: true,
  authenticated: true,
  username: "admin",
  role: "admin",
  user_id: 1,
  expires_at: null,
};

function stubFetch(me: unknown, extra?: (url: string) => Response | null) {
  const calls: string[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string) => {
      calls.push(url);
      if (url.includes("/api/v1/auth/me")) return jsonResponse(me);
      const custom = extra?.(url);
      if (custom) return custom;
      if (url.includes("/api/v1/alerts/events")) {
        return jsonResponse({ items: [], total: 0, limit: 1, offset: 0 });
      }
      return jsonResponse({});
    }),
  );
  return calls;
}

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  replaceSpy.mockReset();
});

describe("Phase N auth", () => {
  it("logs in via /login and redirects to next", async () => {
    stubFetch(authRequiredGuest, (url) =>
      url.includes("/api/v1/auth/login") ? jsonResponse(authRequiredAdmin) : null,
    );
    render(<LoginPage />);
    fireEvent.change(screen.getByTestId("login-username"), { target: { value: "admin" } });
    fireEvent.change(screen.getByTestId("login-password"), { target: { value: "pass-12345" } });
    await act(async () => {
      fireEvent.click(screen.getByTestId("login-submit"));
    });
    await waitFor(() => expect(replaceSpy).toHaveBeenCalledWith("/"));
  });

  it("shows login link in nav for guests and username + logout for admins", async () => {
    stubFetch(authRequiredGuest);
    render(<Nav />);
    await waitFor(() => expect(screen.getByTestId("auth-login-link")).toBeInTheDocument());
    expect(screen.getByTestId("auth-login-link")).toHaveTextContent("登录");

    vi.unstubAllGlobals();
    stubFetch(authRequiredAdmin, (url) =>
      url.includes("/api/v1/auth/logout") ? jsonResponse(authRequiredGuest) : null,
    );
    render(<Nav />);
    await waitFor(() => expect(screen.getByTestId("auth-username")).toHaveTextContent("admin"));
    expect(screen.getByTestId("auth-logout")).toHaveTextContent("退出");
  });

  it("shows a friendly lock notice on /portfolio when auth is required and guest", async () => {
    const calls = stubFetch(authRequiredGuest);
    render(<PortfolioPage />);
    await waitFor(() => expect(screen.getByTestId("auth-required-notice")).toBeInTheDocument());
    expect(screen.getByTestId("auth-required-notice")).toHaveTextContent(
      "登录后即可管理自选股、提醒与个人账本",
    );
    expect(screen.queryByTestId("csv-import-panel")).toBeNull();
    // Locked page must not fire protected account/ledger requests (avoids raw 401 pages).
    expect(calls.some((u) => u.includes("/api/v1/accounts"))).toBe(false);
    expect(calls.some((u) => u.includes("/api/v1/ledger/transactions"))).toBe(false);
  });
});

describe("Phase O TOTP + passkey frontend", () => {
  it("logs in through the 2FA step after the password challenge", async () => {
    stubFetch(authRequiredGuest, (url) => {
      if (url.includes("/api/v1/auth/login")) {
        return jsonResponse({
          ...authRequiredGuest,
          mfa_required: true,
          mfa_challenge_token: "chal-123",
        });
      }
      if (url.includes("/api/v1/auth/2fa/verify-login")) return jsonResponse(authRequiredAdmin);
      return null;
    });
    render(<LoginPage />);
    fireEvent.change(screen.getByTestId("login-username"), { target: { value: "admin" } });
    fireEvent.change(screen.getByTestId("login-password"), { target: { value: "pass-12345" } });
    await act(async () => {
      fireEvent.click(screen.getByTestId("login-submit"));
    });
    await waitFor(() => expect(screen.getByTestId("login-mfa-form")).toBeInTheDocument());
    expect(replaceSpy).not.toHaveBeenCalled();
    fireEvent.change(screen.getByTestId("login-mfa-code"), { target: { value: "123456" } });
    await act(async () => {
      fireEvent.click(screen.getByTestId("login-mfa-submit"));
    });
    await waitFor(() => expect(replaceSpy).toHaveBeenCalledWith("/"));
  });

  it("hides the passkey button when WebAuthn is unavailable", async () => {
    stubFetch(authRequiredGuest);
    render(<LoginPage />);
    expect(screen.queryByTestId("login-passkey-btn")).toBeNull();
    expect(screen.getByTestId("passkey-unavailable-hint")).toBeInTheDocument();
  });

  it("sets up, enables and disables TOTP on /settings/security and shows recovery codes once", async () => {
    stubFetch(authRequiredAdmin, (url) => {
      if (url.includes("/api/v1/auth/2fa/status")) {
        return jsonResponse({ totp_enabled: false, recovery_codes_remaining: 0 });
      }
      if (url.includes("/api/v1/auth/passkey/list")) return jsonResponse([]);
      if (url.includes("/api/v1/auth/2fa/setup")) {
        return jsonResponse({
          totp_enabled: false,
          secret: "JBSWY3DPEHPK3PXP",
          otpauth_uri: "otpauth://totp/AlphaPilot:admin?secret=JBSWY3DPEHPK3PXP",
          issuer: "AlphaPilot",
          account: "admin",
        });
      }
      if (url.includes("/api/v1/auth/2fa/enable")) {
        return jsonResponse({
          totp_enabled: true,
          recovery_codes: ["AAAA-BBBB", "CCCC-DDDD"],
          recovery_codes_count: 2,
        });
      }
      if (url.includes("/api/v1/auth/2fa/disable")) return jsonResponse({ totp_enabled: false });
      return null;
    });
    render(<SecuritySettingsPage />);
    await waitFor(() => expect(screen.getByTestId("totp-status-badge")).toHaveTextContent("未启用"));
    await act(async () => {
      fireEvent.click(screen.getByTestId("totp-setup-btn"));
    });
    await waitFor(() => expect(screen.getByTestId("totp-secret")).toHaveTextContent("JBSWY3DPEHPK3PXP"));
    fireEvent.change(screen.getByTestId("totp-enable-code"), { target: { value: "123456" } });
    await act(async () => {
      fireEvent.click(screen.getByTestId("totp-enable-btn"));
    });
    await waitFor(() => expect(screen.getByTestId("recovery-codes-list")).toHaveTextContent("AAAA-BBBB"));
    expect(screen.getByTestId("totp-status-badge")).toHaveTextContent("已启用");
    fireEvent.click(screen.getByTestId("recovery-codes-dismiss"));
    expect(screen.queryByTestId("recovery-codes-panel")).toBeNull();

    fireEvent.change(screen.getByTestId("totp-disable-password"), { target: { value: "pass-12345" } });
    await act(async () => {
      fireEvent.click(screen.getByTestId("totp-disable-btn"));
    });
    await waitFor(() => expect(screen.getByTestId("security-notice")).toHaveTextContent("已关闭"));
  });

  it("lists and unlinks passkeys on /settings/security", async () => {
    stubFetch(authRequiredAdmin, (url) => {
      if (url.includes("/api/v1/auth/2fa/status")) {
        return jsonResponse({ totp_enabled: false, recovery_codes_remaining: 0 });
      }
      if (url.includes("/api/v1/auth/passkey/list")) {
        return jsonResponse([
          {
            id: 7,
            device_name: "我的笔记本",
            transports: ["internal"],
            sign_count: 3,
            created_at: "2026-12-20T10:00:00",
            last_used_at: null,
          },
        ]);
      }
      if (url.includes("/api/v1/auth/passkey/7")) return jsonResponse({ deleted: true, id: 7 });
      return null;
    });
    render(<SecuritySettingsPage />);
    await waitFor(() => expect(screen.getByTestId("passkey-item-7")).toHaveTextContent("我的笔记本"));
    await act(async () => {
      fireEvent.click(screen.getByTestId("passkey-delete-7"));
    });
    await waitFor(() => expect(screen.getByTestId("security-notice")).toHaveTextContent("Passkey 已解绑"));
  });

  it("shows a login-required panel for guests on security settings", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => jsonResponse({ detail: { code: "AUTH_REQUIRED", message: "login" } }, 401)),
    );
    render(<SecuritySettingsPage />);
    await waitFor(() => expect(screen.getByTestId("security-login-required")).toBeInTheDocument());
  });

  it("webauthn helpers convert base64url and detect missing support", () => {
    const buffer = base64urlToBuffer("AQID_-8");
    expect(new Uint8Array(buffer)).toEqual(new Uint8Array([1, 2, 3, 255, 239]));
    const opts = prepareRequestOptions({
      challenge: "AQID",
      allowCredentials: [{ id: "AQID", type: "public-key" }],
      rpId: "localhost",
    });
    expect(new Uint8Array(opts.challenge as ArrayBuffer)).toEqual(new Uint8Array([1, 2, 3]));
    expect(isPasskeySupported()).toBe(false);
  });
});
