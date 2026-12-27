import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import PortfolioStudioPanel from "@/components/PortfolioStudioPanel";

function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status });
}

const metrics = {
  total_return_pct: 12.5,
  annualized_return_pct: 8.2,
  sharpe_ratio: 1.12,
  max_drawdown_pct: 7.3,
  annualized_volatility_pct: 14.1,
  final_equity: 112500,
  bar_count: 120,
};

const backtest = {
  dates: ["2025-01-01", "2025-01-02", "2025-01-03"],
  symbols: ["1", "2"],
  portfolio_curve: [100000, 102000, 112500],
  benchmark_equal_weight_curve: [100000, 101000, 108000],
  asset_curves: [[1, 1.02, 1.1], [1, 1.0, 1.15]],
  metrics,
  benchmark_metrics: metrics,
  excess_return: 4.5,
  drawdowns: [{ start_date: "2025-01-01", trough_date: "2025-01-02", recovery_date: null, depth_pct: 3.2 }],
  total_turnover: 0.45,
  avg_rebalance_turnover: 0.22,
  total_cost_pct: 0.18,
  rebalance_count: 2,
  rebalance_events: [
    {
      date: "2025-01-01",
      pre_weights: { "1": 0.5, "2": 0.5 },
      target_weights: { "1": 0.6, "2": 0.4 },
      turnover: 0.1,
      cost_pct: 0.03,
    },
  ],
  notice: "研究模拟",
};

const walkForward = {
  has_walk_forward: true,
  reason: null,
  folds: [
    {
      fold_index: 0,
      train_range: { start: "2025-01-01", end: "2025-03-31" },
      test_range: { start: "2025-04-01", end: "2025-04-30" },
      weights: { "1": 0.6, "2": 0.4 },
      oos_return: 3.1,
      benchmark_return: 2.0,
      excess_return: 1.1,
      oos_sharpe: 0.9,
      oos_max_drawdown: 1.2,
      weight_turnover_from_prev: 0.1,
    },
  ],
  oos_dates: ["2025-04-01"],
  oos_curve: [100000, 103100],
  oos_benchmark_curve: [100000, 102000],
  oos_metrics: metrics,
  oos_benchmark_metrics: metrics,
  stability: { win_rate_vs_benchmark: 1.0, avg_fold_turnover: 0.1, weight_std_by_asset: { "1": 0.02 } },
};

const stress = {
  scenarios: [
    { scenario: "market_crash_10", label: "全市场同步下跌 10%", estimated_return_pct: -10, var_95_daily_pct: null },
    { scenario: "market_crash_20", label: "全市场同步下跌 20%", estimated_return_pct: -20, var_95_daily_pct: null },
    { scenario: "vol_spike_2x", label: "波动率翻倍", estimated_return_pct: null, var_95_daily_pct: 1.2, spike_var_95_daily_pct: 2.4, annualized_vol_pct: 14, spike_annualized_vol_pct: 28 },
    { scenario: "worst_historical_20d", label: "历史最差 20 日", estimated_return_pct: -8.5, var_95_daily_pct: null, period: { start: "2025-01-01", end: "2025-01-20" } },
  ],
  weights: { "1": 0.6, "2": 0.4 },
  note: "研究模拟",
};

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});


describe("U11 portfolio studio", () => {
  it("submits config, switches tabs, renders SVG/weight/fold/stress views and exports", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.includes("/api/v1/securities")) return jsonResponse({ items: [{ security_id: 1, code: "600000", name: "A", security_type: "stock" }, { security_id: 2, code: "000001", name: "B", security_type: "stock" }] });
      if (url.includes("/api/v1/watchlists")) return jsonResponse([{ id: 1, name: "默认", items: [{ security_id: 1, tags: ["核心"] }, { security_id: 2, tags: ["核心"] }] }]);
      if (url.includes("/portfolio/walk-forward")) return jsonResponse(walkForward);
      if (url.includes("/portfolio/stress-test")) return jsonResponse(stress);
      if (url.includes("/portfolio/report/export.md") || url.includes("/portfolio/rebalance/export.csv")) {
        return new Response("# report\n", { status: 200 });
      }
      if (url.includes("/portfolio/backtest")) return jsonResponse(backtest);
      return jsonResponse({});
    });
    vi.stubGlobal("fetch", fetchMock);
    render(<PortfolioStudioPanel />);

    await waitFor(() => expect(screen.getByTestId("portfolio-symbol-1")).toBeInTheDocument());
    fireEvent.click(screen.getByTestId("portfolio-symbol-1"));
    fireEvent.click(screen.getByTestId("portfolio-symbol-2"));
    fireEvent.change(screen.getByTestId("portfolio-allocation-method"), { target: { value: "min_variance" } });
    fireEvent.change(screen.getByTestId("portfolio-rebalance-freq"), { target: { value: "weekly" } });
    fireEvent.click(screen.getByTestId("portfolio-studio-run"));

    await waitFor(() => expect(screen.getByTestId("portfolio-equity-chart")).toBeInTheDocument());
    expect(screen.getByTestId("portfolio-drawdown-chart")).toBeInTheDocument();
    expect(screen.getByTestId("portfolio-kpi-sharpe")).toHaveTextContent("1.120");
    expect(screen.getByTestId("portfolio-weights")).toHaveTextContent("60.0%");
    expect(screen.getByTestId("portfolio-rebalance-table")).toBeInTheDocument();
    expect(fetchMock.mock.calls.some((c) => String(c[1]?.body ?? "").includes('"allocation_method":"min_variance"'))).toBe(true);

    fireEvent.click(screen.getByTestId("portfolio-tab-walk-forward"));
    await waitFor(() => expect(screen.getByTestId("portfolio-fold-table")).toBeInTheDocument());
    expect(screen.getByTestId("portfolio-wf-winrate")).toHaveTextContent("100.0%");

    fireEvent.click(screen.getByTestId("portfolio-tab-stress"));
    await waitFor(() => expect(screen.getByTestId("portfolio-stress-market_crash_10")).toBeInTheDocument());
    expect(screen.getByTestId("portfolio-stress-vol_spike_2x")).toHaveTextContent("2.40%");

    fireEvent.change(screen.getByTestId("portfolio-preset-name"), { target: { value: "防御组合" } });
    fireEvent.click(screen.getByTestId("portfolio-preset-save"));
    expect(screen.getByTestId("portfolio-preset-load-防御组合")).toBeInTheDocument();
    fireEvent.click(screen.getByTestId("portfolio-preset-delete-防御组合"));
    expect(screen.queryByTestId("portfolio-preset-load-防御组合")).not.toBeInTheDocument();

    fireEvent.click(screen.getByTestId("portfolio-export-md"));
    fireEvent.click(screen.getByTestId("portfolio-export-csv"));
    await waitFor(() =>
      expect(fetchMock.mock.calls.some((c) => String(c[0]).includes("/portfolio/report/export.md"))).toBe(true),
    );
    expect(fetchMock.mock.calls.some((c) => String(c[0]).includes("/portfolio/rebalance/export.csv"))).toBe(true);
  });
});


describe("U12 rebalance plan tab", () => {
  it("renders rebalance plan table, balance bar and CSV export", async () => {
    const plan = {
      orders: [
        { symbol: "1", side: "SELL", shares: 100, trade_shares: 50, price: 100, current_value: 10000, current_weight: 0.5, target_value: 5000, target_weight: 0.25, drift_pct: -0.25, estimated_amount: 5000, fee: 5, slippage_cost: 2.5, total_cost: 7.5, reason: "drift_threshold" },
        { symbol: "2", side: "BUY", shares: 100, trade_shares: 50, price: 100, current_value: 10000, current_weight: 0.5, target_value: 15000, target_weight: 0.75, drift_pct: 0.25, estimated_amount: 5000, fee: 5, slippage_cost: 2.5, total_cost: 7.5, reason: "drift_threshold" },
      ],
      summary: { total_buy_amount: 5000, total_sell_amount: 5000, total_estimated_cost: 15, total_turnover: 0.25, cash_before: 10000, projected_cash: 9992.5, total_equity_before: 30000, total_equity_after: 29985, order_count: 2 },
      risk_comparison: { annualized_vol_before_pct: 18, annualized_vol_after_pct: 16, change_pct: -2 },
      notice: "研究模拟",
    };
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("/api/v1/securities")) return jsonResponse({ items: [{ security_id: 1, code: "600000", name: "A", security_type: "stock" }, { security_id: 2, code: "000001", name: "B", security_type: "stock" }] });
      if (url.includes("/api/v1/watchlists")) return jsonResponse([]);
      if (url.includes("/portfolio/rebalance/plan/export.csv")) return new Response("symbol,side\n", { status: 200 });
      if (url.includes("/portfolio/rebalance/plan")) return jsonResponse(plan);
      return jsonResponse(backtest);
    });
    vi.stubGlobal("fetch", fetchMock);
    render(<PortfolioStudioPanel />);
    await waitFor(() => expect(screen.getByTestId("portfolio-symbol-1")).toBeInTheDocument());
    fireEvent.click(screen.getByTestId("portfolio-symbol-1"));
    fireEvent.click(screen.getByTestId("portfolio-symbol-2"));
    fireEvent.click(screen.getByTestId("portfolio-tab-rebalance"));
    await waitFor(() => expect(screen.getByTestId("portfolio-fill-positions")).toBeInTheDocument());
    fireEvent.click(screen.getByTestId("portfolio-fill-positions"));
    fireEvent.click(screen.getByTestId("portfolio-studio-run"));
    await waitFor(() => expect(screen.getByTestId("portfolio-plan-table")).toBeInTheDocument());
    expect(screen.getByTestId("portfolio-plan-balance")).toHaveTextContent("预计剩余现金");
    fireEvent.click(screen.getByTestId("portfolio-plan-export-csv"));
    await waitFor(() =>
      expect(fetchMock.mock.calls.some((c) => String(c[0]).includes("/portfolio/rebalance/plan/export.csv"))).toBe(true),
    );
  });
});


describe("U14 correlation heatmap and risk parity", () => {
  it("renders ERC option, window switch, correlation matrix and weight vs risk bars", async () => {
    const corr = {
      window: 60,
      symbols: ["1", "2"],
      allocation_method: "erc",
      correlation_matrix: [[1, 0.6], [0.6, 1]],
      weights: { "1": 0.45, "2": 0.55 },
      risk_contributions: [
        { symbol: "1", weight: 0.45, mrc: 0.01, rc: 0.0045, rc_pct: 0.5 },
        { symbol: "2", weight: 0.55, mrc: 0.008, rc: 0.0045, rc_pct: 0.5 },
      ],
      portfolio_volatility: 14.2,
      diversification_ratio: 1.08,
      notice: "研究模拟",
    };
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.includes("/api/v1/securities")) return jsonResponse({ items: [{ security_id: 1, code: "600000", name: "A", security_type: "stock" }, { security_id: 2, code: "000001", name: "B", security_type: "stock" }] });
      if (url.includes("/api/v1/watchlists")) return jsonResponse([]);
      if (url.includes("/portfolio/correlation-risk")) return jsonResponse(corr);
      return jsonResponse(backtest);
    });
    vi.stubGlobal("fetch", fetchMock);
    render(<PortfolioStudioPanel />);
    await waitFor(() => expect(screen.getByTestId("portfolio-symbol-1")).toBeInTheDocument());
    fireEvent.click(screen.getByTestId("portfolio-symbol-1"));
    fireEvent.click(screen.getByTestId("portfolio-symbol-2"));
    expect(screen.getByTestId("portfolio-allocation-method")).toHaveTextContent("风险平价 (ERC)");
    fireEvent.change(screen.getByTestId("portfolio-allocation-method"), { target: { value: "erc" } });
    fireEvent.click(screen.getByTestId("portfolio-tab-correlation"));
    await waitFor(() => expect(screen.getByTestId("portfolio-correlation-matrix")).toBeInTheDocument());
    expect(screen.getByTestId("portfolio-weight-vs-risk")).toHaveTextContent("资金 45.0% · 风险 50.0%");
    fireEvent.click(screen.getByTestId("portfolio-corr-window-30"));
    await waitFor(() =>
      expect(fetchMock.mock.calls.some((c) => String(c[1]?.body ?? "").includes('"window":30'))).toBe(true),
    );
  });
});

describe("U17 parameter sensitivity plateau", () => {
  it("renders dimension/metric selectors, plateau heatmap and CSV export", async () => {
    const sens = {
      x_param: "lookback_days",
      y_param: "rebalance_freq",
      x_values: [20, 40],
      y_values: ["monthly", "quarterly"],
      symbols: ["1", "2"],
      sharpe_matrix: [[0.8, 0.9], [1.1, 1.0]],
      return_matrix: [[8, 9], [11, 10]],
      drawdown_matrix: [[5, 4], [3, 4]],
      cells: [
        { x_value: 20, y_value: "monthly", total_return: 8, sharpe: 0.8, max_drawdown: 5, robustness_score: 0.7 },
        { x_value: 20, y_value: "quarterly", total_return: 9, sharpe: 0.9, max_drawdown: 4, robustness_score: 0.8 },
        { x_value: 40, y_value: "monthly", total_return: 11, sharpe: 1.1, max_drawdown: 3, robustness_score: 0.95 },
        { x_value: 40, y_value: "quarterly", total_return: 10, sharpe: 1.0, max_drawdown: 4, robustness_score: 0.9 },
      ],
      best_cell: { x_value: 40, y_value: "monthly", total_return: 11, sharpe: 1.1, max_drawdown: 3, robustness_score: 0.95 },
      most_robust_cell: { x_value: 40, y_value: "monthly", total_return: 11, sharpe: 1.1, max_drawdown: 3, robustness_score: 0.95 },
      notice: "研究模拟",
    };
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("/api/v1/securities")) return jsonResponse({ items: [{ security_id: 1, code: "600000", name: "A", security_type: "stock" }, { security_id: 2, code: "000001", name: "B", security_type: "stock" }] });
      if (url.includes("/api/v1/watchlists")) return jsonResponse([]);
      if (url.includes("/portfolio/sensitivity/export.csv")) return new Response("x_value,y_value\n", { status: 200 });
      if (url.includes("/portfolio/sensitivity")) return jsonResponse(sens);
      return jsonResponse(backtest);
    });
    vi.stubGlobal("fetch", fetchMock);
    render(<PortfolioStudioPanel />);
    await waitFor(() => expect(screen.getByTestId("portfolio-symbol-1")).toBeInTheDocument());
    fireEvent.click(screen.getByTestId("portfolio-symbol-1"));
    fireEvent.click(screen.getByTestId("portfolio-symbol-2"));
    fireEvent.click(screen.getByTestId("portfolio-tab-sensitivity"));
    await waitFor(() => expect(screen.getByTestId("portfolio-sensitivity-matrix")).toBeInTheDocument());
    expect(screen.getByTestId("portfolio-sensitivity-matrix")).toHaveTextContent("★");
    fireEvent.change(screen.getByTestId("portfolio-sensitivity-metric"), { target: { value: "sharpe" } });
    expect(screen.getByTestId("portfolio-sensitivity-matrix")).toHaveTextContent("1.100");
    fireEvent.click(screen.getByTestId("portfolio-sensitivity-export"));
    await waitFor(() =>
      expect(fetchMock.mock.calls.some((c) => String(c[0]).includes("/portfolio/sensitivity/export.csv"))).toBe(true),
    );
  });
});


describe("U19 Black-Litterman view workbench", () => {
  it("adds a view and renders prior vs posterior returns and weight deltas", async () => {
    const bl = {
      symbols: ["1", "2"],
      implied_returns: { "1": 6.0, "2": 7.0 },
      posterior_returns: { "1": 12.0, "2": 5.5 },
      prior_weights: { "1": 0.5, "2": 0.5 },
      posterior_weights: { "1": 0.6, "2": 0.4 },
      weight_deltas: { "1": 0.1, "2": -0.1 },
      expected_return: 9.4,
      expected_volatility: 14.2,
      view_count: 1,
      notice: "研究模拟",
    };
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.includes("/api/v1/securities")) return jsonResponse({ items: [{ security_id: 1, code: "600000", name: "A", security_type: "stock" }, { security_id: 2, code: "000001", name: "B", security_type: "stock" }] });
      if (url.includes("/api/v1/watchlists")) return jsonResponse([]);
      if (url.includes("/portfolio/black-litterman")) {
        expect(String(init?.body ?? "")).toContain('"kind":"absolute"');
        return jsonResponse(bl);
      }
      return jsonResponse(backtest);
    });
    vi.stubGlobal("fetch", fetchMock);
    render(<PortfolioStudioPanel />);
    await waitFor(() => expect(screen.getByTestId("portfolio-symbol-1")).toBeInTheDocument());
    fireEvent.click(screen.getByTestId("portfolio-symbol-1"));
    fireEvent.click(screen.getByTestId("portfolio-symbol-2"));
    fireEvent.click(screen.getByTestId("portfolio-tab-black-litterman"));
    await waitFor(() => expect(screen.getByTestId("bl-view-symbol")).toBeInTheDocument());
    fireEvent.change(screen.getByTestId("bl-view-symbol"), { target: { value: "1" } });
    fireEvent.click(screen.getByTestId("bl-view-add"));
    expect(screen.getByTestId("bl-view-list")).toHaveTextContent("绝对 1");
    fireEvent.click(screen.getByTestId("portfolio-studio-run"));
    await waitFor(() => expect(screen.getByTestId("portfolio-bl-result")).toBeInTheDocument());
    expect(screen.getByTestId("portfolio-bl-result")).toHaveTextContent("+10.0%");
    expect(screen.getByTestId("portfolio-bl-result")).toHaveTextContent("-10.0%");
  });
});


describe("U20 Monte Carlo fan chart and tail risk", () => {
  it("renders SVG fan chart and 4 tail risk cards", async () => {
    const mc = {
      seed: 42,
      mode: "bootstrap",
      num_paths: 500,
      horizon_days: 120,
      p10_curve: [100000, 98000, 95000],
      p25_curve: [100000, 100500, 99000],
      p50_curve: [100000, 102000, 105000],
      p75_curve: [100000, 104000, 110000],
      p90_curve: [100000, 108000, 118000],
      var_95: 8.4,
      cvar_95: 11.2,
      prob_loss: 0.32,
      prob_drawdown_10: 0.25,
      prob_drawdown_20: 0.08,
      median_terminal_return: 5.0,
      notice: "研究辅助",
    };
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.includes("/api/v1/securities")) return jsonResponse({ items: [{ security_id: 1, code: "600000", name: "A", security_type: "stock" }, { security_id: 2, code: "000001", name: "B", security_type: "stock" }] });
      if (url.includes("/api/v1/watchlists")) return jsonResponse([]);
      if (url.includes("/portfolio/monte-carlo")) {
        expect(String(init?.body ?? "")).toContain('"seed":42');
        return jsonResponse(mc);
      }
      return jsonResponse(backtest);
    });
    vi.stubGlobal("fetch", fetchMock);
    render(<PortfolioStudioPanel />);
    await waitFor(() => expect(screen.getByTestId("portfolio-symbol-1")).toBeInTheDocument());
    fireEvent.click(screen.getByTestId("portfolio-symbol-1"));
    fireEvent.click(screen.getByTestId("portfolio-symbol-2"));
    fireEvent.click(screen.getByTestId("portfolio-tab-monte-carlo"));
    await waitFor(() => expect(screen.getByTestId("mc-horizon")).toBeInTheDocument());
    fireEvent.change(screen.getByTestId("mc-horizon"), { target: { value: "60" } });
    fireEvent.click(screen.getByTestId("portfolio-studio-run"));
    await waitFor(() => expect(screen.getByTestId("monte-carlo-fan-chart")).toBeInTheDocument());
    expect(screen.getByTestId("mc-tail-cards")).toHaveTextContent("8.4% / 11.2%");
    expect(screen.getByTestId("mc-tail-cards")).toHaveTextContent("32.0%");
  });
});


describe("U21 portfolio comparison arena", () => {
  it("renders 4-strategy SVG multi-line chart, hover legend and KPI table", async () => {
    const arena = {
      dates: ["2025-01-01", "2025-01-02"],
      symbols: ["1", "2"],
      strategies: [
        { name: "等权", config: {}, curve: [1, 1.02], metrics: {} },
        { name: "逆波动", config: {}, curve: [1, 1.01], metrics: {} },
        { name: "最小方差", config: {}, curve: [1, 1.005], metrics: {} },
        { name: "风险平价", config: {}, curve: [1, 1.015], metrics: {} },
      ],
      comparison_table: [
        { name: "等权", allocation_method: "equal_weight", rebalance_freq: "monthly", total_return_pct: 2, sharpe_ratio: 1.2, max_drawdown_pct: 3, annualized_vol_pct: 12, total_turnover: 0.1, total_cost_pct: 0.02 },
        { name: "逆波动", allocation_method: "inverse_vol", rebalance_freq: "monthly", total_return_pct: 1, sharpe_ratio: 1.0, max_drawdown_pct: 2.5, annualized_vol_pct: 11, total_turnover: 0.1, total_cost_pct: 0.02 },
        { name: "最小方差", allocation_method: "min_variance", rebalance_freq: "monthly", total_return_pct: 0.5, sharpe_ratio: 0.9, max_drawdown_pct: 2, annualized_vol_pct: 10, total_turnover: 0.1, total_cost_pct: 0.02 },
        { name: "风险平价", allocation_method: "erc", rebalance_freq: "monthly", total_return_pct: 1.5, sharpe_ratio: 1.1, max_drawdown_pct: 2.2, annualized_vol_pct: 11.5, total_turnover: 0.1, total_cost_pct: 0.02 },
      ],
      pairwise_win_rates: [],
      notice: "研究辅助",
    };
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.includes("/api/v1/securities")) return jsonResponse({ items: [{ security_id: 1, code: "600000", name: "A", security_type: "stock" }, { security_id: 2, code: "000001", name: "B", security_type: "stock" }] });
      if (url.includes("/api/v1/watchlists")) return jsonResponse([]);
      if (url.includes("/portfolio/compare")) {
        expect(String(init?.body ?? "")).toContain('"allocation_method":"erc"');
        return jsonResponse(arena);
      }
      return jsonResponse(backtest);
    });
    vi.stubGlobal("fetch", fetchMock);
    render(<PortfolioStudioPanel />);
    await waitFor(() => expect(screen.getByTestId("portfolio-symbol-1")).toBeInTheDocument());
    fireEvent.click(screen.getByTestId("portfolio-symbol-1"));
    fireEvent.click(screen.getByTestId("portfolio-symbol-2"));
    fireEvent.click(screen.getByTestId("portfolio-tab-arena"));
    await waitFor(() => expect(screen.getByTestId("portfolio-arena-view")).toBeInTheDocument());
    fireEvent.click(screen.getByTestId("portfolio-studio-run"));
    await waitFor(() => expect(screen.getByTestId("portfolio-arena-chart")).toBeInTheDocument());
    expect(screen.getByTestId("portfolio-arena-legend")).toHaveTextContent("风险平价");
    expect(screen.getByTestId("portfolio-arena-table")).toHaveTextContent("1.20");
  });
});

