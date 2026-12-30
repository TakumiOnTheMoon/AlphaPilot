import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import UserManagementPanel from "@/components/settings/UserManagementPanel";

function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status });
}

const initialUsers = {
  items: [
    {
      id: 1,
      username: "takumi",
      role: "admin",
      is_active: true,
      totp_enabled: false,
      recovery_codes_remaining: 0,
      passkey_count: 0,
      created_at: "2026-12-30T00:00:00Z",
      updated_at: null,
    },
  ],
  total: 1,
};

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("Admin user management panel", () => {
  it("lists users, creates a user with one-time generated password and toggles activation", async () => {
    const calls: Array<{ method: string; url: string; body?: unknown }> = [];
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = String(input);
        const method = init?.method ?? "GET";
        const body = init?.body ? JSON.parse(String(init.body)) : undefined;
        calls.push({ method, url, body });
        if (url.endsWith("/api/v1/auth/users") && method === "POST") {
          return jsonResponse({
            user: {
              id: 2,
              username: "alice",
              role: "viewer",
              is_active: true,
              totp_enabled: false,
              recovery_codes_remaining: 0,
              passkey_count: 0,
              created_at: "2026-12-30T01:00:00Z",
              updated_at: null,
            },
            generated_password: "one-time-generated-secret",
            notice: "仅显示一次",
          });
        }
        if (url.endsWith("/api/v1/auth/users/1") && method === "PATCH") {
          return jsonResponse({ ...initialUsers.items[0], is_active: false });
        }
        return jsonResponse(initialUsers);
      }),
    );
    render(<UserManagementPanel />);
    await waitFor(() => expect(screen.getByTestId("user-row-1")).toHaveTextContent("takumi"));

    fireEvent.change(screen.getByTestId("user-create-username"), { target: { value: "alice" } });
    fireEvent.click(screen.getByTestId("user-create-submit"));
    await waitFor(() => expect(screen.getByTestId("user-created-password")).toHaveTextContent("one-time-generated-secret"));
    expect(calls.some((c) => c.method === "POST" && (c.body as { username?: string })?.username === "alice")).toBe(true);

    fireEvent.click(screen.getByTestId("user-toggle-1"));
    await waitFor(() =>
      expect(calls.some((c) => c.method === "PATCH" && c.url.includes("/api/v1/auth/users/1"))).toBe(true),
    );
  });

  it("shows admin-only hint on 403", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => jsonResponse({ detail: { error: { code: "forbidden" } } }, 403)));
    render(<UserManagementPanel />);
    await waitFor(() => expect(screen.getByTestId("user-management-forbidden")).toBeInTheDocument());
    expect(screen.queryByTestId("user-create-form")).toBeNull();
  });
});
