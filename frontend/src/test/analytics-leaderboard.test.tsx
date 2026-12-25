import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import AnalyticsLeaderboard from "@/components/AnalyticsLeaderboard";
import StrategyMixPanel from "@/components/StrategyMixPanel";
import type { BacktestRun } from "@/lib/api";

function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status });
}

const leaderboard = {
  sort_by: "trend_score",
  order: "desc",
  tag: null,
  limit: 50,
  total: 2,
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
    {
      symbol: "2",
      security_id: 2,
      code: "000001",
      name: "上证指数",
      as_of_date: "2026-06-30",
      trend_score: 10.0,
      sharpe_ratio: 0.4,
      annualized_volatility_pct: 15.0,
      max_drawdown_pct: 8.0,
      beta: null,
      alpha_annualized: null,
      correlation_to_benchmark: null,
      benchmark_symbol: null,
      data_source: "mock",
    },
  ],
};

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("F02 analytics leaderboard", () => {
  it("renders empty state and sorted leaderboard with links", async () => {
    let seeded = false;
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.includes("/analytics/leaderboard")) {
          return jsonResponse(
            seeded
              ? leaderboard
              : { ...leaderboard, items: [], total: 0 },
          );
        }
        return jsonResponse({});
      }),
    );
    render(<AnalyticsLeaderboard />);
    await waitFor(() => expect(screen.getByTestId("leaderboard-empty")).toBeInTheDocument());
    seeded = true;
    fireEvent.click(screen.getByTestId("leaderboard-refresh"));
    await waitFor(() => expect(screen.getByTestId("leaderboard-table")).toBeInTheDocument());
    expect(screen.getByTestId("leaderboard-table")).toHaveTextContent("42.50");
    const link = screen.getByRole("link", { name: /600000/ });
    expect(link).toHaveAttribute("href", "/securities/1");
    fireEvent.click(screen.getByTestId("leaderboard-order"));
    await waitFor(() =>
      expect(screen.getByTestId("leaderboard-order")).toHaveTextContent("升序"),
    );
  });
});

const runFixture = (id: number, strategy_name: string): BacktestRun => ({
  id,
  strategy_name: strategy_name as BacktestRun["strategy_name"],
  params: {},
  security_id: 1,
  code: "600000",
  name: "浦发银行",
  start_date: "2026-01-01",
  end_date: "2026-06-30",
  initial_cash: 100000,
  fee_rate: 0.0003,
  slippage_bps: 5,
  metrics: {
    total_return_pct: 5,
    annualized_return_pct: 5,
    max_drawdown_pct: 4,
    sharpe_ratio: 0.8,
    calmar_ratio: 0.2,
    risk_free_rate: 0.02,
    trade_count: 3,
    win_rate_pct: 50,
    final_cash: 105000,
    bar_count: 130,
    skipped_quality_bars: 0,
    start_date: "2026-01-01",
    end_date: "2026-06-30",
  },
  equity_curve: [],
  trades: [],
  data_source: "mock",
  notice: "研究辅助",
  captured_at: "2026-06-30T10:00:00Z",
});

describe("F02 strategy mix CSV export", () => {
  it("exports portfolio mix report CSV", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.includes("/portfolio-mix/export.csv") && init?.method === "POST") {
        return new Response("section,key,value,detail\n", { status: 200 });
      }
      if (url.includes("/backtest/portfolio-mix") && init?.method === "POST") {
        return jsonResponse({
          weights: { MA_CROSS: 0.5, MOMENTUM: 0.5 },
          total_return_pct: 6.5,
          annualized_return_pct: 12.3,
          sharpe_ratio: 1.1,
          max_drawdown_pct: 3.4,
          bar_count: 100,
          equity_curve: [1.0, 1.065],
          correlation_matrix: { MA_CROSS: { MA_CROSS: 1.0 }, MOMENTUM: { MOMENTUM: 1.0 } },
          correlation_labels: ["MA_CROSS", "MOMENTUM"],
          risk_free_rate: 0.02,
          notice: "纯模拟",
        });
      }
      return jsonResponse({});
    });
    vi.stubGlobal("fetch", fetchMock);
    render(<StrategyMixPanel runs={[runFixture(1, "MA_CROSS"), runFixture(2, "MOMENTUM")]} />);
    await waitFor(() => expect(screen.getByTestId("mix-correlation-matrix")).toBeInTheDocument());
    fireEvent.click(screen.getByTestId("mix-export-csv"));
    await waitFor(() =>
      expect(screen.getByTestId("mix-notice")).toHaveTextContent("组合报告 CSV 已导出"),
    );
    expect(fetchMock.mock.calls.some((c) => String(c[0]).includes("portfolio-mix/export.csv"))).toBe(true);
  });
});

describe("U03 leaderboard empty state & a11y", () => {
  it("shows reset tag button when tag filter yields no results and exposes aria labels", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input);
        const tag = new URLSearchParams(url.split("?")[1] ?? "").get("tag");
        return jsonResponse({
          sort_by: "trend_score",
          order: "desc",
          tag,
          limit: 50,
          total: 0,
          items: [],
          notice: "研究辅助",
        });
      }),
    );
    render(<AnalyticsLeaderboard />);
    await waitFor(() => expect(screen.getByTestId("leaderboard-empty")).toBeInTheDocument());
    expect(screen.getByLabelText("自选标签筛选")).toBeInTheDocument();
    expect(screen.getByLabelText("刷新排行榜")).toBeInTheDocument();

    fireEvent.change(screen.getByTestId("leaderboard-tag"), { target: { value: "none" } });
    await waitFor(() =>
      expect(screen.getByTestId("leaderboard-reset-tag")).toBeInTheDocument(),
    );
    fireEvent.click(screen.getByTestId("leaderboard-reset-tag"));
    await waitFor(() =>
      expect(screen.getByTestId("leaderboard-tag")).toHaveValue(""),
    );
  });

  it("offers a one-click CTA in the empty state", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () =>
        jsonResponse({ sort_by: "trend_score", order: "desc", tag: null, limit: 50, total: 0, items: [] }),
      ),
    );
    render(<AnalyticsLeaderboard />);
    await waitFor(() => expect(screen.getByTestId("leaderboard-empty-cta")).toBeInTheDocument());
    expect(screen.getByTestId("leaderboard-empty-cta")).toHaveAttribute("href", "/securities");
  });
});
