import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { DataSourceBanner } from "@/components/DataSourceBanner";

function run(overrides: Record<string, unknown> = {}) {
  return {
    id: 1,
    provider: "akshare",
    trigger: "manual",
    status: "success",
    started_at: "2020-01-01T00:00:00Z",
    finished_at: "2020-01-01T00:00:02Z",
    duration_ms: 2000,
    targets_count: 2,
    bars_written: 60,
    errors: [],
    ...overrides,
  };
}

function source(overrides: Record<string, unknown> = {}) {
  return {
    provider: "akshare",
    is_mock: false,
    usage_boundary: "Personal research / non-commercial only",
    akshare_installed: true,
    provider_healthy: true,
    provider_message: "ok",
    sync_enabled: true,
    scheduler_enabled: true,
    sync_cron: "30 16 * * 1-5",
    request_interval_sec: 2,
    adjust: "none",
    lookback_days: 30,
    cooldown_sec: 60,
    last_sync: run(),
    ...overrides,
  };
}

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("DataSourceBanner", () => {
  it("shows Mock badge and hides sync button in mock mode", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () =>
        new Response(
          JSON.stringify(
            source({ provider: "mock", is_mock: true, last_sync: null, sync_enabled: false }),
          ),
          { status: 200 },
        ),
      ),
    );
    render(<DataSourceBanner />);
    await waitFor(() =>
      expect(screen.getByTestId("data-source-badge")).toHaveTextContent("Mock 离线数据"),
    );
    expect(screen.queryByTestId("sync-now-button")).toBeNull();
  });

  it("shows AKShare badge and triggers manual sync", async () => {
    let last = run();
    const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
      if (url.includes("/system/sync-now")) {
        last = run({ id: 2, bars_written: 75 });
        return new Response(JSON.stringify({ message: "同步完成，写入 75 条日线", sync: last }), {
          status: 200,
        });
      }
      return new Response(JSON.stringify(source({ last_sync: last })), { status: 200 });
    });
    vi.stubGlobal("fetch", fetchMock);
    render(<DataSourceBanner />);
    await waitFor(() =>
      expect(screen.getByTestId("data-source-badge")).toHaveTextContent("AKShare 实盘研究"),
    );
    const button = screen.getByTestId("sync-now-button");
    expect(button).toHaveTextContent("立即同步");
    fireEvent.click(button);
    await waitFor(() =>
      expect(screen.getByTestId("sync-message")).toHaveTextContent("同步完成，写入 75 条日线"),
    );
    expect(fetchMock.mock.calls.some(([url]) => String(url).endsWith("/system/sync-now"))).toBe(true);
  });

  it("disables sync button during cooldown and shows partial-failure warning", async () => {
    const recent = run({
      status: "partial",
      started_at: new Date().toISOString(),
      errors: [{ target: "600000.SH", error: "限流" }],
    });
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => new Response(JSON.stringify(source({ last_sync: recent })), { status: 200 })),
    );
    render(<DataSourceBanner compact />);
    await waitFor(() => expect(screen.getByTestId("sync-now-button")).toBeDisabled());
    expect(screen.getByTestId("sync-now-button")).toHaveTextContent("冷却中");
    expect(screen.getByTestId("sync-warning")).toHaveTextContent("1 个标的失败");
    expect(screen.getByTestId("sync-warning")).toHaveTextContent("600000.SH");
  });

  it("surfaces backend sync errors without crashing", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string) => {
        if (url.includes("/system/sync-now")) {
          return new Response(
            JSON.stringify({ detail: { error: { code: "sync_cooldown", message: "请稍后重试" } } }),
            { status: 429 },
          );
        }
        return new Response(JSON.stringify(source()), { status: 200 });
      }),
    );
    render(<DataSourceBanner />);
    await waitFor(() => expect(screen.getByTestId("sync-now-button")).toBeEnabled());
    fireEvent.click(screen.getByTestId("sync-now-button"));
    await waitFor(() =>
      expect(screen.getByTestId("sync-message")).toHaveTextContent("sync_cooldown"),
    );
  });
});
