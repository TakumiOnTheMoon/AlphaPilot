import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import PortfolioBacktestPanel from "@/components/PortfolioBacktestPanel";

function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status });
}

const securities = [
  { security_id: 1, code: "600000", exchange: "SH", name: "测试银行(MOCK)", security_type: "stock", listing_status: "listed", industry: "银行", latest_close: 12, latest_trade_date: "2026-06-30", change_pct: 0, quality_status: "ok", source: "mock" },
  { security_id: 2, code: "600519", exchange: "SH", name: "测试白酒(MOCK)", security_type: "stock", listing_status: "listed", industry: "食品饮料", latest_close: 1800, latest_trade_date: "2026-06-30", change_pct: 0, quality_status: "ok", source: "mock" },
  { security_id: 3, code: "000001", exchange: "SH", name: "上证指数(MOCK)", security_type: "index", listing_status: "listed", industry: "指数", latest_close: 3100, latest_trade_date: "2026-06-30", change_pct: 0, quality_status: "ok", source: "mock" },
];

const portfolioResponse = {
  strategy: "MA_CROSS",
  params: { fast_window: 5, slow_window: 20 },
  symbols: [
    { security_id: 1, code: "600000", name: "测试银行(MOCK)", weight_pct: 50, allocation: 50000, final_equity: 55000, total_return_pct: 10, contribution_pct: 5, trade_count: 2, win_rate_pct: 50, max_drawdown_pct: 3.2, board_type: "MAIN", limit_up_pct: 10 },
    { security_id: 2, code: "600519", name: "测试白酒(MOCK)", weight_pct: 50, allocation: 50000, final_equity: 48000, total_return_pct: -4, contribution_pct: -2, trade_count: 1, win_rate_pct: 0, max_drawdown_pct: 5.5, board_type: "MAIN", limit_up_pct: 5 },
  ],
  metrics: { total_return_pct: 3, annualized_return_pct: 6.1, max_drawdown_pct: 4.4, sharpe_ratio: 0.8, calmar_ratio: 1.38, trade_count: 3, win_rate_pct: 33.33, final_cash: 103000, bar_count: 120, skipped_quality_bars: 0 },
  equity_curve: [
    { date: "2026-01-05", equity: 100000 },
    { date: "2026-06-30", equity: 103000 },
  ],
  benchmark_security_id: null,
  benchmark_metrics: {},
  benchmark_curve: [],
  data_source: "mock",
  fee_model: { min_commission: 5 },
  rebalance_freq: "monthly",
  analytics: {
    return_distribution: {
      mean_pct: 0.1,
      median_pct: 0.05,
      skewness: -0.2,
      var_95_pct: -1.2,
      std_pct: 0.9,
      sample_size: 120,
      histogram: [
        { lower_pct: -2, upper_pct: -1, count: 4 },
        { lower_pct: -1, upper_pct: 0, count: 50 },
        { lower_pct: 0, upper_pct: 1, count: 50 },
        { lower_pct: 1, upper_pct: 2, count: 16 },
      ],
    },
    rolling: [{ date: "2026-06-30", sharpe: 0.85, annualized_volatility_pct: 14.2 }],
    rolling_window: 60,
    top_drawdowns: [
      {
        depth_pct: 8.5,
        start_date: "2026-02-01",
        trough_date: "2026-02-10",
        recovery_date: "2026-03-01",
        recovery_days: 19,
        recovered: true,
      },
    ],
  },
  notice: "历史模拟结果",
};

function stubFetch(onRun?: (body: unknown) => void) {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init?: RequestInit) => {
      if (url.includes("/api/v1/backtest/portfolio-run")) {
        if (init?.body) onRun?.(JSON.parse(String(init.body)));
        return jsonResponse(portfolioResponse);
      }
      return jsonResponse({});
    }),
  );
}

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("PortfolioBacktestPanel", () => {
  it("requires 2~10 securities before running", async () => {
    stubFetch();
    render(<PortfolioBacktestPanel securities={securities} />);
    await act(async () => {
      fireEvent.click(screen.getByTestId("pf-submit"));
    });
    expect(screen.getByTestId("pf-error")).toHaveTextContent("请选择 2~10 个标的");
  });

  it("submits equal-weight portfolio and renders symbols + chart", async () => {
    const bodies: unknown[] = [];
    stubFetch((b) => bodies.push(b));
    render(<PortfolioBacktestPanel securities={securities} />);

    await act(async () => {
      fireEvent.click(screen.getByTestId("pf-sec-1"));
      fireEvent.click(screen.getByTestId("pf-sec-2"));
    });
    expect(screen.getByTestId("pf-selected-count")).toHaveTextContent("已选 2/10");

    await act(async () => {
      fireEvent.click(screen.getByTestId("pf-submit"));
    });

    await waitFor(() => expect(screen.getByTestId("pf-result")).toBeInTheDocument());
    expect(bodies.length).toBe(1);
    const payload = bodies[0] as { security_ids: number[]; strategy: string };
    expect(payload.security_ids).toEqual([1, 2]);
    expect(payload.strategy).toBe("MA_CROSS");

    expect(screen.getByTestId("pf-equity-chart")).toBeInTheDocument();
    const result = screen.getByTestId("pf-result");
    expect(within(result).getByText("测试银行(MOCK)", { exact: false })).toBeInTheDocument();
    expect(within(result).getByText("测试白酒(MOCK)", { exact: false })).toBeInTheDocument();
    expect(within(result).getAllByText("50.0").length).toBeGreaterThanOrEqual(2);
    expect(within(result).getByTestId("pf-analytics")).toBeInTheDocument();
    expect(within(result).getByTestId("return-distribution-chart")).toBeInTheDocument();
    expect(within(result).getByTestId("top-drawdowns-table")).toBeInTheDocument();
    expect(within(result).getByTestId("pf-rolling-summary")).toHaveTextContent("夏普 0.85");
  });

  it("submits rebalance frequency and renders diagnostics", async () => {
    const bodies: unknown[] = [];
    stubFetch((b) => bodies.push(b));
    render(<PortfolioBacktestPanel securities={securities} />);
    fireEvent.change(screen.getByTestId("pf-rebalance-freq"), { target: { value: "monthly" } });
    await act(async () => {
      fireEvent.click(screen.getByTestId("pf-sec-1"));
      fireEvent.click(screen.getByTestId("pf-sec-2"));
      fireEvent.click(screen.getByTestId("pf-submit"));
    });
    await waitFor(() => expect(screen.getByTestId("pf-result")).toBeInTheDocument());
    const payload = bodies[0] as { rebalance_freq: string };
    expect(payload.rebalance_freq).toBe("monthly");
    expect(screen.getByTestId("pf-result")).toHaveTextContent("再平衡：月度");
  });
});
