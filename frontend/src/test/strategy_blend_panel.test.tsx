import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import StrategyBlendPanel from "@/components/StrategyBlendPanel";
import type { SecuritySummary } from "@/lib/api";

function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status });
}

const securities: SecuritySummary[] = [
  {
    security_id: 1,
    code: "600000",
    exchange: "SSE",
    name: "浦发银行",
    security_type: "stock",
    listing_status: "active",
    industry: null,
    latest_close: 10.0,
    latest_trade_date: "2026-06-30",
    change_pct: 1.0,
    quality_status: "ok",
    source: "mock",
  },
];

const blend = {
  symbol: 1,
  execution_model: "stateless_target_weight",
  normalized_weights: { MA_CROSS: 0.5, MOMENTUM: 0.5 },
  blended_metrics: {
    total_return_pct: 5.0,
    annualized_return_pct: 9.0,
    sharpe_ratio: 1.1,
    max_drawdown_pct: 3.2,
    final_equity: 105000,
    bar_count: 3,
  },
  dates: ["2026-01-01", "2026-01-02", "2026-01-03"],
  blended_curve: [100000, 102000, 105000],
  strategy_curves: {
    MA_CROSS: [100000, 101000, 104000],
    MOMENTUM: [100000, 103000, 106000],
  },
  degraded_strategies: [],
  notice: "仅历史模拟",
};

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("U08 strategy blend panel", () => {
  it("submits weights and renders multi-curve SVG and metrics table", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      if (String(input).includes("/backtest/blend-strategies/attribution") && init?.method === "POST") {
        return jsonResponse({
          symbol: 1,
          execution_model: "stateless_target_weight",
          dates: ["2026-01-01", "2026-01-02", "2026-01-03"],
          top_drawdowns: [
            {
              start_date: "2026-01-01",
              trough_date: "2026-01-02",
              recovery_date: "2026-01-03",
              depth_pct: 5.0,
              duration_days: 1,
              recovery_days: 1,
              status: "recovered",
            },
          ],
          monthly: {
            years: [2026],
            months: Array.from({ length: 12 }, (_, i) => i + 1),
            matrix: [[5.0, null, null, null, null, null, null, null, null, null, null, null]],
            items: [{ year: 2026, month: 1, return_pct: 5.0 }],
          },
          contributions: [
            { strategy: "MA_CROSS", weight: 0.5, weight_pct: 50, strategy_return_pct: 4, contribution_pct: 2 },
            { strategy: "MOMENTUM", weight: 0.5, weight_pct: 50, strategy_return_pct: 6, contribution_pct: 3 },
          ],
          blended_total_return_pct: 5.0,
          total_contribution_pct: 5.0,
          notice: "仅历史模拟",
        });
      }
      if (String(input).includes("/backtest/blend-strategies") && init?.method === "POST") {
        return jsonResponse(blend);
      }
      return jsonResponse({});
    });
    vi.stubGlobal("fetch", fetchMock);
    render(<StrategyBlendPanel securities={securities} />);

    fireEvent.click(screen.getByTestId("blend-equal-weights"));
    expect(screen.getByTestId("blend-weight-MA_CROSS")).toHaveValue(20);
    expect(screen.getByTestId("blend-normalized-hint")).toHaveTextContent("100");

    fireEvent.change(screen.getByTestId("blend-weight-MOMENTUM"), { target: { value: 40 } });
    fireEvent.click(screen.getByTestId("blend-run"));
    await waitFor(() => expect(screen.getByTestId("blend-curves-svg")).toBeInTheDocument());
    expect(screen.getByTestId("blend-metrics-table")).toHaveTextContent("5.00%");
    expect(screen.getByTestId("blend-drawdowns-table")).toHaveTextContent("-5.00%");
    expect(screen.getByTestId("blend-monthly-matrix")).toHaveTextContent("5.0");
    expect(screen.getByTestId("blend-contributions")).toHaveTextContent("MA_CROSS");
    expect(screen.getByTestId("blend-curves-svg").querySelectorAll("path").length).toBeGreaterThanOrEqual(3);

    fireEvent.click(screen.getByTestId("blend-legend-MA_CROSS"));
    expect(screen.getByTestId("blend-legend-MA_CROSS")).toHaveClass("opacity-40");
    expect(
      fetchMock.mock.calls.some((c) =>
        String(c[1]?.body ?? "").includes('"MOMENTUM":40'),
      ),
    ).toBe(true);
  });
});
