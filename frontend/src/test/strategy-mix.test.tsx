import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import StrategyMixPanel from "@/components/StrategyMixPanel";
import type { BacktestRun } from "@/lib/api";

function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status });
}

const metrics = {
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
  blocked_count: 0,
  blocked_by_reason: {},
  start_date: "2026-01-01",
  end_date: "2026-06-30",
};

const run = (id: number, strategy_name: string): BacktestRun => ({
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
  metrics,
  equity_curve: [],
  trades: [],
  data_source: "mock",
  notice: "研究辅助",
  captured_at: "2026-06-30T10:00:00Z",
});

const runs = [run(1, "MA_CROSS"), run(2, "MOMENTUM")];

const mixResponse = {
  weights: { MA_CROSS: 0.5, MOMENTUM: 0.5 },
  total_return_pct: 6.5,
  annualized_return_pct: 12.3,
  sharpe_ratio: 1.1,
  max_drawdown_pct: 3.4,
  bar_count: 100,
  equity_curve: [1.0, 1.065],
  correlation_matrix: {
    MA_CROSS: { MA_CROSS: 1.0, MOMENTUM: 0.42 },
    MOMENTUM: { MA_CROSS: 0.42, MOMENTUM: 1.0 },
  },
  correlation_labels: ["MA_CROSS", "MOMENTUM"],
  risk_free_rate: 0.02,
  notice: "纯模拟研究辅助",
};

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("Phase X Stage 5 StrategyMixPanel", () => {
  it("renders equal-weight button and correlation matrix", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.includes("/backtest/portfolio-mix") && init?.method === "POST") {
        return jsonResponse(mixResponse);
      }
      return jsonResponse({});
    });
    vi.stubGlobal("fetch", fetchMock);
    render(<StrategyMixPanel runs={runs} />);

    expect(screen.getByTestId("mix-equal-weight")).toBeInTheDocument();

    // Debounced auto-compute fires and renders the correlation matrix + metrics.
    await waitFor(() => expect(screen.getByTestId("mix-correlation-matrix")).toBeInTheDocument(), {
      timeout: 2000,
    });
    expect(screen.getByTestId("mix-corr-MA_CROSS-MA_CROSS")).toHaveTextContent("1.00");
    expect(screen.getByTestId("mix-corr-MA_CROSS-MOMENTUM")).toHaveTextContent("0.42");
    expect(screen.getByTestId("strategy-mix-panel")).toHaveTextContent("6.50%");

    // Equal-weight button resets weights to 100 each.
    fireEvent.click(screen.getByTestId("mix-equal-weight"));
    await waitFor(() =>
      expect(screen.getByTestId("mix-weight-sum")).toHaveTextContent("200"),
    );
  });
});
