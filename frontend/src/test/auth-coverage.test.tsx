import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

const replaceSpy = vi.hoisted(() => vi.fn());
let currentPath = "/portfolio";

vi.mock("next/navigation", () => ({
  usePathname: () => currentPath,
  useRouter: () => ({ replace: replaceSpy, push: vi.fn() }),
}));

import AuthGate from "@/components/AuthGate";
import CommandPalette from "@/components/CommandPalette";
import LoginPage from "@/app/login/page";
import {
  buildLoginHref,
  isSafeNextPath,
  sanitizeNextPath,
} from "@/lib/auth-redirect";

function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status });
}

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  replaceSpy.mockReset();
  currentPath = "/portfolio";
  window.history.replaceState({}, "", "/");
});

describe("Phase U Stage 1 auth redirects", () => {
  it("sanitizes next paths and blocks open redirects", () => {
    expect(isSafeNextPath("/watchlist?tag=core")).toBe(true);
    expect(isSafeNextPath("//evil.example")).toBe(false);
    expect(isSafeNextPath("https://evil.example")).toBe(false);
    expect(isSafeNextPath("/\\evil.example")).toBe(false);
    expect(sanitizeNextPath("//evil.example")).toBe("/");
    expect(buildLoginHref("/backtest?tab=grid")).toBe(
      "/login?next=%2Fbacktest%3Ftab%3Dgrid",
    );
    expect(buildLoginHref("//evil.example")).toBe("/login");
  });

  it("redirects unauthenticated guests to /login?next=... and hides protected content", async () => {
    currentPath = "/watchlist";
    window.history.replaceState({}, "", "/watchlist?tag=core");
    vi.stubGlobal(
      "fetch",
      vi.fn(async () =>
        jsonResponse({ auth_required: true, authenticated: false }),
      ),
    );
    render(
      <AuthGate>
        <div data-testid="protected-content">secret</div>
      </AuthGate>,
    );
    await waitFor(() =>
      expect(replaceSpy).toHaveBeenCalledWith(
        "/login?next=%2Fwatchlist%3Ftag%3Dcore",
      ),
    );
    expect(screen.queryByTestId("protected-content")).toBeNull();
    expect(screen.getByTestId("auth-gate-pending")).toBeInTheDocument();
  });

  it("renders protected content when local auth is disabled", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () =>
        jsonResponse({ auth_required: false, authenticated: false }),
      ),
    );
    render(
      <AuthGate>
        <div data-testid="protected-content">local</div>
      </AuthGate>,
    );
    await waitFor(() =>
      expect(screen.getByTestId("protected-content")).toBeInTheDocument(),
    );
    expect(replaceSpy).not.toHaveBeenCalled();
  });

  it("disables Cmd/Ctrl+K and stock search requests for unauthenticated guests", async () => {
    const fetchMock = vi.fn(async (url: string) => {
      if (url.includes("/api/v1/auth/me")) {
        return jsonResponse({ auth_required: true, authenticated: false });
      }
      return jsonResponse({});
    });
    vi.stubGlobal("fetch", fetchMock);
    render(<CommandPalette />);
    await waitFor(() =>
      expect(fetchMock.mock.calls.some(([u]) => String(u).includes("/auth/me"))).toBe(true),
    );
    act(() => {
      window.dispatchEvent(new KeyboardEvent("keydown", { key: "k", metaKey: true }));
    });
    expect(screen.queryByTestId("command-palette")).toBeNull();
    expect(
      fetchMock.mock.calls.some(([u]) => String(u).includes("/market/search")),
    ).toBe(false);
  });

  it("ignores unsafe login next query and falls back to /", async () => {
    window.history.replaceState({}, "", "/login?next=//evil.example");
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string) => {
        if (url.includes("/api/v1/auth/me")) {
          return jsonResponse({ auth_required: true, authenticated: false });
        }
        if (url.includes("/api/v1/auth/login")) {
          return jsonResponse({ auth_required: true, authenticated: true });
        }
        return jsonResponse({});
      }),
    );
    render(<LoginPage />);
    fireEvent.change(screen.getByTestId("login-username"), { target: { value: "admin" } });
    fireEvent.change(screen.getByTestId("login-password"), { target: { value: "secret" } });
    await act(async () => {
      fireEvent.click(screen.getByTestId("login-submit"));
    });
    await waitFor(() => expect(replaceSpy).toHaveBeenCalledWith("/"));
  });
});
