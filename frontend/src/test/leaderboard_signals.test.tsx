import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import AnalyticsLeaderboard from "@/components/AnalyticsLeaderboard";
import LatestSignalsStrip from "@/components/LatestSignalsStrip";

function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status });
}

const leaderboard = {
  sort_by: "trend_score",
  order: "desc",
  tag: null,
  limit: 50,
  total: 1,
  notice: "研究辅助",
  items: [
    {
      symbol: "1",
      security_id: 1,
      code: "600000",
      name: "浦发银行",
      as_of_date: "2026-06-30",
      trend_score: 42.5,
      sharpe_ratio: 0.85,
      annualized_volatility_pct: 23.45,
      max_drawdown_pct: 12.34,
      beta: 1.023,
      alpha_annualized: 3.21,
      correlation_to_benchmark: 0.876,
      benchmark_symbol: "000001",
      data_source: "mock",
    },
  ],
};

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("F06 analytics leaderboard CSV export", () => {
  it("exports the current leaderboard view", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("/analytics/leaderboard/export.csv")) {
        return new Response("\ufeffsymbol,code\n1,600000\n", { status: 200 });
      }
      if (url.includes("/analytics/leaderboard")) return jsonResponse(leaderboard);
      return jsonResponse({});
    });
    vi.stubGlobal("fetch", fetchMock);
    render(<AnalyticsLeaderboard />);
    await waitFor(() => expect(screen.getByTestId("leaderboard-table")).toBeInTheDocument());
    fireEvent.click(screen.getByTestId("leaderboard-export-csv"));
    await waitFor(() =>
      expect(screen.getByTestId("leaderboard-export-notice")).toHaveTextContent("CSV 已导出"),
    );
    expect(
      fetchMock.mock.calls.some((c) => String(c[0]).includes("/analytics/leaderboard/export.csv")),
    ).toBe(true);
  });
});

describe("F06 latest 5-strategy signal capsules", () => {
  it("renders 5 signal capsules linking to strategy-specific backtest", async () => {
    const strategies = [
      "MA_CROSS",
      "MOMENTUM",
      "bollinger_reversion",
      "turtle_breakout",
      "rsi_reversion",
    ];
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL) => {
        if (String(input).includes("/signals/latest")) {
          return jsonResponse({
            symbol: "1",
            code: "600000",
            name: "浦发银行",
            as_of_date: "2026-06-30",
            data_source: "mock",
            notice: "研究辅助",
            items: strategies.map((strategy, idx) => ({
              strategy,
              label: strategy,
              status: idx === 0 ? "long" : idx === 4 ? "insufficient_data" : "flat",
              target_exposure: idx === 0 ? 1 : idx === 4 ? null : 0,
              description: "默认参数目标状态",
              required_bars: 20,
              available_bars: 130,
            })),
          });
        }
        return jsonResponse({});
      }),
    );
    render(<LatestSignalsStrip securityId={1} />);
    await waitFor(() => expect(screen.getByTestId("latest-signals-strip")).toBeInTheDocument());
    for (const strategy of strategies) {
      const link = screen.getByTestId(`signal-capsule-${strategy}`);
      expect(link).toHaveAttribute(
        "href",
        `/backtest?symbol=1&strategy=${encodeURIComponent(strategy)}`,
      );
    }
    expect(screen.getByTestId("signal-capsule-rsi_reversion")).toHaveTextContent("数据不足");
  });
});
