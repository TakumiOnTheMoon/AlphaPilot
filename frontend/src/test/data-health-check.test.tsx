import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import DataHealthCheckCard from "@/components/DataHealthCheckCard";

function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status });
}

const healthy = {
  status: "healthy",
  stock_count: 15,
  bar_count: 2340,
  earliest_trade_date: "2025-11-01",
  latest_trade_date: "2026-06-30",
  recent_window_days: 10,
  missing_trading_days: 0,
  missing_dates: [],
  sync_success_rate_7d: 100,
  sync_success_count_7d: 2,
  sync_failed_count_7d: 0,
  sync_skipped_count_7d: 0,
  alert_hits_7d: 1,
  reasons: [],
  as_of: "2026-06-30T10:00:00Z",
  note: "仅研究辅助",
};

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("Phase V Stage 3 data health check card", () => {
  it("renders healthy status, coverage, missing days, sync rate and alert hits", async () => {
    let calls = 0;
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => {
        calls += 1;
        return jsonResponse(healthy);
      }),
    );
    render(<DataHealthCheckCard />);
    await waitFor(() => expect(screen.getByTestId("data-health-status")).toHaveTextContent("健康"));
    expect(screen.getByTestId("data-health-stocks")).toHaveTextContent("15");
    expect(screen.getByTestId("data-health-bars")).toHaveTextContent("2340");
    expect(screen.getByTestId("data-health-coverage")).toHaveTextContent("2025-11-01 ~ 2026-06-30");
    expect(screen.getByTestId("data-health-missing")).toHaveTextContent("0");
    expect(screen.getByTestId("data-health-sync-rate")).toHaveTextContent("100.0%");
    expect(screen.getByTestId("data-health-alert-hits")).toHaveTextContent("1");
    fireEvent.click(screen.getByTestId("data-health-refresh"));
    await waitFor(() => expect(calls).toBe(2));
  });

  it("shows attention badge, missing dates and reasons when unhealthy", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () =>
        jsonResponse({
          ...healthy,
          status: "attention",
          missing_trading_days: 1,
          missing_dates: ["2026-06-29"],
          sync_success_rate_7d: 50,
          sync_failed_count_7d: 1,
          reasons: ["近期 1 个交易日缺少可信日 K", "近 7 天同步成功率低于 80%"],
        }),
      ),
    );
    render(<DataHealthCheckCard />);
    await waitFor(() => expect(screen.getByTestId("data-health-status")).toHaveTextContent("待关注"));
    expect(screen.getByTestId("data-health-missing")).toHaveTextContent("1");
    expect(screen.getByTestId("data-health-missing-dates")).toHaveTextContent("2026-06-29");
    expect(screen.getByTestId("data-health-sync-rate")).toHaveTextContent("50.0%");
    expect(screen.getByTestId("data-health-reasons")).toHaveTextContent("同步成功率低于 80%");
  });
});
