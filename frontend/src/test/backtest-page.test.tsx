import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import BacktestPage from "@/app/backtest/page";

function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status });
}

const run = {
  id: 1,
  strategy_name: "MA_CROSS",
  params: { fast_window: 5, slow_window: 20 },
  security_id: 1,
  code: "600000",
  name: "浦发银行(MOCK)",
  start_date: "2026-01-01",
  end_date: "2026-06-30",
  initial_cash: 100000,
  fee_rate: 0.0003,
  slippage_bps: 5,
  metrics: {
    total_return_pct: 4.2,
    annualized_return_pct: 8.4,
    max_drawdown_pct: 1.5,
    trade_count: 1,
    win_rate_pct: 100,
    final_cash: 104200,
    bar_count: 2,
    skipped_quality_bars: 0,
    start_date: "2026-01-01",
    end_date: "2026-06-30",
  },
  equity_curve: [
    { date: "2026-01-01", equity: 100000, cash: 100000, position: 0, close: 10 },
    { date: "2026-01-02", equity: 104200, cash: 0, position: 10000, close: 10.42 },
  ],
  trades: [
    {
      side: "BUY", signal_date: "2026-01-01", fill_date: "2026-01-02", fill_price: 10.05,
      quantity: 10000, gross: 100500, fee: 30.15, slippage_cost: 50, cash_after: -530.15, realized_pnl: null,
    },
  ],
  data_source: "mock",
  notice: "历史模拟，不构成投资建议",
  captured_at: "2026-06-30T10:00:00Z",
};

function stubFetch() {
  const createSpy = vi.fn(async () => jsonResponse(run, 201));
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init?: RequestInit) => {
      if (url.includes("/api/v1/backtest/strategies")) {
        return jsonResponse([
          { name: "MA_CROSS", description: "双均线", parameters: { fast_window: { type: "integer", minimum: 2, maximum: 60, default: 5 }, slow_window: { type: "integer", minimum: 3, maximum: 200, default: 20 } } },
          { name: "MOMENTUM", description: "动量", parameters: { lookback_window: { type: "integer", minimum: 2, maximum: 120, default: 10 }, threshold_pct: { type: "number", minimum: 0.1, maximum: 100, default: 2 } } },
        ]);
      }
      if (url.includes("/api/v1/backtest/runs") && init?.method === "POST") return createSpy();
      if (url.includes("/api/v1/backtest/runs")) return jsonResponse([run]);
      if (url.includes("/api/v1/securities")) {
        return jsonResponse({ items: [{ security_id: 1, code: "600000", name: "浦发银行(MOCK)", exchange: "SH", security_type: "stock", listing_status: "listed", industry: "银行", latest_close: 10, latest_trade_date: "2026-06-30", change_pct: 0, quality_status: "ok", source: "mock" }], total: 1, limit: 200, offset: 0 });
      }
      if (url.includes("/api/v1/data-health")) {
        return jsonResponse({ mock_data: true, active_provider_mode: "mock", provider: { name: "mock", healthy: true, message: "mock", is_mock: true }, job_runs: [], quality_alert_count: 0, conflict_count: 0, latest_disclosed_at: null });
      }
      return jsonResponse({});
    }),
  );
  return createSpy;
}

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("BacktestPage", () => {
  it("runs backtest and renders metrics, SVG equity curve and trades", async () => {
    const createSpy = stubFetch();
    render(<BacktestPage />);
    await waitFor(() => expect(screen.getByTestId("backtest-form")).toBeInTheDocument());
    expect(screen.getByText("Simulation / Mock Data")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "执行回测" }));
    await waitFor(() => expect(screen.getByTestId("backtest-result")).toBeInTheDocument());
    expect(createSpy).toHaveBeenCalled();
    expect(screen.getAllByText("+4.20%").length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText("-1.50%").length).toBeGreaterThanOrEqual(1);
    expect(screen.getByRole("img", { name: "回测净值曲线" })).toBeInTheDocument();
    expect(screen.getByText("BUY")).toBeInTheDocument();
    expect(screen.getAllByText(/历史模拟，不构成投资建议/).length).toBeGreaterThanOrEqual(1);
  });
});
