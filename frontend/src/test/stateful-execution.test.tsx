import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import BacktestPage from "@/app/backtest/page";

function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status });
}

const statefulRun = {
  id: 7,
  strategy_name: "turtle_breakout",
  params: { entry_window: 5, exit_window: 3 },
  security_id: 1,
  code: "600000",
  name: "浦发银行(MOCK)",
  start_date: "2026-01-01",
  end_date: "2026-06-30",
  initial_cash: 100000,
  fee_rate: 0.0003,
  slippage_bps: 5,
  execution_model: "stateful_event",
  execution_stats: {
    fill_count: 2,
    round_trips: 1,
    avg_holding_days: 9,
    max_consecutive_losses: 0,
    profit_factor: 2.5,
    expectancy: 1200,
    win_rate_pct: 100,
    gross_profit: 1200,
    gross_loss: 0,
  },
  simulated_fills: [
    {
      date: "2026-01-12",
      side: "BUY",
      price: 12.5,
      quantity: 7900,
      reason: "breakout_entry",
      holding_days: null,
      realized_pnl: null,
    },
    {
      date: "2026-01-21",
      side: "SELL",
      price: 14.0,
      quantity: 7900,
      reason: "channel_exit",
      holding_days: 9,
      realized_pnl: 1200,
    },
  ],
  simulated_fills_truncated: false,
  metrics: {
    total_return_pct: 3.2,
    annualized_return_pct: 6.4,
    max_drawdown_pct: 1.1,
    sharpe_ratio: 1.1,
    calmar_ratio: 2.9,
    risk_free_rate: 0.02,
    trade_count: 2,
    win_rate_pct: 100,
    final_cash: 103200,
    bar_count: 25,
    skipped_quality_bars: 0,
    start_date: "2026-01-01",
    end_date: "2026-06-30",
  },
  equity_curve: [
    { date: "2026-01-12", equity: 100000, cash: 100000, position: 0, close: 12.5 },
    { date: "2026-01-21", equity: 103200, cash: 103200, position: 0, close: 14.0 },
  ],
  trades: [],
  market_rules: { enable_t_plus_one: true, enable_price_limits: true, limit_up_pct: 10, limit_down_pct: 10 },
  fee_model: {},
  blocked_signals: [],
};

function stubFetch() {
  const createSpy = vi.fn(async () => jsonResponse(statefulRun, 201));
  const bodies: Record<string, unknown>[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init?: RequestInit) => {
      if (url.includes("/api/v1/backtest/strategies")) {
        return jsonResponse([
          {
            name: "turtle_breakout",
            description: "海龟通道突破",
            parameters: {
              entry_window: { type: "integer", minimum: 5, maximum: 120, default: 20 },
              exit_window: { type: "integer", minimum: 2, maximum: 120, default: 10 },
            },
          },
        ]);
      }
      if (url.includes("/api/v1/backtest/runs") && init?.method === "POST") {
        bodies.push(init?.body ? JSON.parse(String(init.body)) : {});
        return createSpy();
      }
      if (url.includes("/api/v1/backtest/runs")) return jsonResponse([]);
      if (url.includes("/api/v1/backtest/presets")) return jsonResponse([]);
      if (url.includes("/api/v1/securities")) {
        return jsonResponse({
          items: [
            {
              security_id: 1,
              code: "600000",
              name: "浦发银行(MOCK)",
              exchange: "SH",
              security_type: "stock",
              listing_status: "listed",
              industry: "银行",
              latest_close: 10,
              latest_trade_date: "2026-06-30",
              change_pct: 0,
              quality_status: "ok",
              source: "mock",
            },
          ],
          total: 1,
          limit: 200,
          offset: 0,
        });
      }
      if (url.includes("/api/v1/data-health")) {
        return jsonResponse({
          mock_data: true,
          active_provider_mode: "mock",
          provider: { name: "mock", healthy: true, message: "mock", is_mock: true },
          job_runs: [],
          quality_alert_count: 0,
          conflict_count: 0,
          latest_disclosed_at: null,
        });
      }
      return jsonResponse({});
    }),
  );
  return { createSpy, bodies };
}

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("Phase Y stateful execution UI", () => {
  it("shows execution-model toggle and renders stateful fills + stats", async () => {
    const { createSpy, bodies } = stubFetch();
    render(<BacktestPage />);
    await waitFor(() => expect(screen.getByTestId("backtest-form")).toBeInTheDocument());

    // Switch strategy to turtle_breakout then the execution-model toggle appears.
    const strategySelect = screen.getByTestId("strategy-select");
    fireEvent.change(strategySelect, { target: { value: "turtle_breakout" } });
    await waitFor(() =>
      expect(screen.getByTestId("execution-model-select")).toBeInTheDocument(),
    );
    fireEvent.change(screen.getByTestId("execution-model-select"), {
      target: { value: "stateful_event" },
    });

    fireEvent.click(screen.getByRole("button", { name: "执行回测" }));
    await waitFor(() =>
      expect(screen.getByTestId("stateful-execution-panel")).toBeInTheDocument(),
    );
    expect(createSpy).toHaveBeenCalled();
    // Stats cards + fills table render.
    expect(screen.getByTestId("execution-fills-table")).toBeInTheDocument();
    expect(screen.getByText("breakout_entry")).toBeInTheDocument();
    expect(screen.getByText("channel_exit")).toBeInTheDocument();
    expect(screen.getByTestId("execution-model-badge")).toHaveTextContent("严格状态机");
    // The stats panel shows avg holding days (9) and profit factor (2.5) within the panel.
    const panel = screen.getByTestId("stateful-execution-panel");
    expect(panel).toHaveTextContent("9");
    expect(panel).toHaveTextContent("2.5");
    // Payload carried execution_model.
    expect(createSpy).toHaveBeenCalled();
    expect(bodies.length).toBeGreaterThanOrEqual(1);
    expect(bodies[0]?.execution_model).toBe("stateful_event");
  });
});
