import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import NotificationStatusCard from "@/components/NotificationStatusCard";

function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status });
}

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("Phase U Stage 2 notification channel card", () => {
  it("shows secret-free readiness and sends a test notification", async () => {
    const calls: string[] = [];
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string) => {
        calls.push(url);
        if (url.includes("/system/notification-status")) {
          return jsonResponse({
            enabled: true,
            state: "ready",
            telegram_configured: true,
            token_configured: true,
            chat_id_configured: true,
            alert_cooldown_minutes: 30,
            channel: "telegram",
          });
        }
        if (url.includes("/system/notification-test")) {
          return jsonResponse({ sent: true, message: "测试通知已发送" });
        }
        return jsonResponse({});
      }),
    );
    render(<NotificationStatusCard />);
    await waitFor(() =>
      expect(screen.getByTestId("notification-state-badge")).toHaveTextContent("已就绪"),
    );
    expect(screen.getByTestId("notification-token-state")).toHaveTextContent("已配置");
    await act(async () => {
      fireEvent.click(screen.getByTestId("notification-test-button"));
    });
    await waitFor(() =>
      expect(screen.getByTestId("notification-notice")).toHaveTextContent("测试通知已发送"),
    );
    expect(calls.some((u) => u.includes("/system/notification-test"))).toBe(true);
  });

  it("disables test send when channel is off", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () =>
        jsonResponse({
          enabled: false,
          state: "disabled",
          telegram_configured: false,
          token_configured: false,
          chat_id_configured: false,
          alert_cooldown_minutes: 30,
          channel: "telegram",
        }),
      ),
    );
    render(<NotificationStatusCard />);
    await waitFor(() =>
      expect(screen.getByTestId("notification-state-badge")).toHaveTextContent("未启用"),
    );
    expect(screen.getByTestId("notification-test-button")).toBeDisabled();
  });
});
