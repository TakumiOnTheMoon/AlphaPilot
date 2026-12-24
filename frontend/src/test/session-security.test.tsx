import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import SecuritySettingsPage from "@/app/settings/security/page";

function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status });
}

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("Phase U Stage 3 active sessions and audit timeline", () => {
  it("lists sessions, revokes a session and revokes other devices with audit rows", async () => {
    const calls: { url: string; method: string }[] = [];
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string, init?: RequestInit) => {
        const method = (init?.method ?? "GET").toUpperCase();
        calls.push({ url, method });
        if (url.includes("/api/v1/auth/2fa/status")) {
          return jsonResponse({ totp_enabled: false, recovery_codes_remaining: 0 });
        }
        if (url.includes("/api/v1/auth/passkey/list")) return jsonResponse([]);
        if (url.includes("/api/v1/auth/sessions/revoke-others") && method === "POST") {
          return jsonResponse({ revoked_count: 1, current_session_id: 11 });
        }
        if (url.includes("/api/v1/auth/sessions/12") && method === "DELETE") {
          return jsonResponse({ revoked: true, id: 12, current: false });
        }
        if (url.includes("/api/v1/auth/sessions")) {
          return jsonResponse({
            items: [
              {
                id: 11,
                ip_address: "203.0.113.10",
                user_agent: "Chrome · macOS",
                created_at: "2026-12-24T01:00:00Z",
                last_seen_at: "2026-12-24T02:00:00Z",
                expires_at: "2026-12-24T13:00:00Z",
                is_current: true,
              },
              {
                id: 12,
                ip_address: "198.51.100.7",
                user_agent: "Safari · iOS",
                created_at: "2026-12-23T01:00:00Z",
                last_seen_at: "2026-12-23T02:00:00Z",
                expires_at: "2026-12-23T13:00:00Z",
                is_current: false,
              },
            ],
            total: 2,
            current_session_id: 11,
          });
        }
        if (url.includes("/api/v1/auth/audit-logs")) {
          return jsonResponse({
            items: [
              {
                id: 31,
                event_type: "login_success",
                ip_address: "203.0.113.10",
                user_agent: "Chrome · macOS",
                created_at: "2026-12-24T01:00:00Z",
              },
              {
                id: 30,
                event_type: "session_revoked",
                ip_address: "203.0.113.10",
                user_agent: "Chrome · macOS",
                created_at: "2026-12-23T05:00:00Z",
              },
            ],
            total: 2,
            limit: 30,
          });
        }
        return jsonResponse({});
      }),
    );
    render(<SecuritySettingsPage />);
    await waitFor(() => expect(screen.getByTestId("session-row-11")).toBeInTheDocument());
    expect(screen.getByTestId("session-row-11")).toHaveTextContent("当前设备");
    expect(screen.getByTestId("session-row-12")).toHaveTextContent("Safari · iOS");
    expect(screen.getByTestId("audit-row-31")).toHaveTextContent("密码登录成功");
    expect(screen.getByTestId("audit-row-30")).toHaveTextContent("会话吊销");

    await act(async () => {
      fireEvent.click(screen.getByTestId("session-revoke-12"));
    });
    await waitFor(() =>
      expect(screen.getByTestId("security-notice")).toHaveTextContent("会话已吊销"),
    );
    expect(
      calls.some(
        (c) => c.method === "DELETE" && c.url.includes("/api/v1/auth/sessions/12"),
      ),
    ).toBe(true);

    await act(async () => {
      fireEvent.click(screen.getByTestId("revoke-others-btn"));
    });
    await waitFor(() =>
      expect(screen.getByTestId("security-notice")).toHaveTextContent("已退出其他设备（1 个会话）"),
    );
    expect(
      calls.some(
        (c) => c.method === "POST" && c.url.includes("/api/v1/auth/sessions/revoke-others"),
      ),
    ).toBe(true);
  });
});
