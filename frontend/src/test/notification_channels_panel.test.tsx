import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import NotificationChannelsPanel from "@/components/NotificationChannelsPanel";

const channelStatus = [
  { channel: "telegram", enabled: true, configured: true },
  { channel: "feishu", enabled: true, configured: true },
  { channel: "dingtalk", enabled: false, configured: false },
  { channel: "wecom", enabled: false, configured: false },
  { channel: "discord", enabled: false, configured: false },
  { channel: "slack", enabled: false, configured: false },
  { channel: "webhook", enabled: false, configured: false },
];

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("U15 notification channels center", () => {
  it("renders 7 status cards, tests a channel and dispatches selected channels", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      const body = String(init?.body ?? "");
      if (url.includes("/notifications/channels")) {
        return new Response(JSON.stringify({ channels: channelStatus, notice: "脱敏" }), { status: 200 });
      }
      if (url.includes("/notifications/test")) {
        return new Response(
          JSON.stringify({ results: [{ channel: "feishu", ok: true, status_code: 200, error_code: null, duration_ms: 12 }], notice: "脱敏" }),
          { status: 200 },
        );
      }
      if (url.includes("/notifications/dispatch")) {
        return new Response(
          JSON.stringify({
            results: [{ channel: "feishu", ok: true, status_code: 200, error_code: null, duration_ms: 8 }],
            message: { title: "AlphaPilot 自选股每日巡检摘要", preview: "- 暂无" },
            notice: "脱敏",
          }),
          { status: 200 },
        );
      }
      return new Response("{}", { status: 200 });
    });
    vi.stubGlobal("fetch", fetchMock);
    render(<NotificationChannelsPanel />);

    await waitFor(() => expect(screen.getByTestId("notification-card-feishu")).toBeInTheDocument());
    expect(screen.getByTestId("notification-channel-cards").children).toHaveLength(7);
    expect(screen.getByTestId("notification-card-dingtalk")).toHaveTextContent("未配置");
    expect(screen.queryByTestId("notification-test-dingtalk")).not.toBeInTheDocument();

    fireEvent.click(screen.getByTestId("notification-test-feishu"));
    await waitFor(() => expect(screen.getByTestId("notification-receipt-feishu")).toHaveTextContent("成功 · 200 · 12ms"));

    fireEvent.click(screen.getByTestId("notification-dispatch"));
    await waitFor(() => expect(screen.getByTestId("notification-notice")).toHaveTextContent("已分发"));
    expect(fetchMock.mock.calls.some((c) => String(c[0]).includes("/notifications/dispatch"))).toBe(true);
    expect(JSON.stringify(channelStatus)).not.toContain("SECRET");
  });
});
