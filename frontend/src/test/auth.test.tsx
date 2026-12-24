import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

const replaceSpy = vi.hoisted(() => vi.fn());

vi.mock("next/navigation", () => ({
  usePathname: () => "/portfolio",
  useRouter: () => ({ replace: replaceSpy, push: vi.fn() }),
}));

import LoginPage from "@/app/login/page";
import PortfolioPage from "@/app/portfolio/page";
import { Nav } from "@/components/Nav";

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
