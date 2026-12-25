import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import SymbolAnalyticsCard from "@/components/SymbolAnalyticsCard";

function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status });
}

const snapshot = {
  id: 1,
  symbol: "1",
  as_of_date: "2026-06-30",
  data_source: "mock",
  benchmark_symbol: "000001",
  alpha_annualized: 3.21,
  correlation_to_benchmark: 0.876,
  benchmark_window_days: 60,
  notice: "研究辅助，不构成投资建议",
  metrics_json: {
    symbol: "1",
    as_of_date: "2026-06-30",
    bar_count: 130,
    last_close: 12.5,
    annualized_volatility_pct: 23.45,
    beta: 1.023,
    sharpe_ratio: 0.85,
    max_drawdown_pct: 12.34,
    ma_alignment: "bullish",
    ma5: 12.4,
    ma10: 12.2,
    ma20: 11.9,
    ma60: 11.1,
    rsi_14: 58.5,
    bollinger_position: 0.72,
    trend_score: 42.5,
  },
};

const historyItem = (id: number, date: string, trend: number, sharpe: number, vol: number) => ({
  id,
  symbol: "1",
  as_of_date: date,
  data_source: "mock",
  benchmark_symbol: "000001",
  alpha_annualized: 3.21,
  correlation_to_benchmark: 0.876,
  benchmark_window_days: 60,
  metrics_json: {
    ...snapshot.metrics_json,
    as_of_date: date,
    trend_score: trend,
    sharpe_ratio: sharpe,
    annualized_volatility_pct: vol,
  },
});

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("Phase W/X SymbolAnalyticsCard", () => {
  it("shows empty hint and generate button when there is no history", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () =>
        jsonResponse({ symbol: "1", items: [], total: 0, limit: 30, notice: null }),
      ),
    );
    render(<SymbolAnalyticsCard securityId={1} />);
    await waitFor(() => expect(screen.getByTestId("analytics-empty")).toBeInTheDocument());
    expect(screen.getByTestId("generate-analytics-snapshot")).toBeInTheDocument();
  });

  it("renders benchmark metrics, saves a snapshot and switches trend metric", async () => {
    let saved = false;
    const items = [
      historyItem(1, "2026-06-28", 10.0, 0.5, 20.0),
      historyItem(2, "2026-06-29", 25.0, 0.7, 22.0),
      historyItem(3, "2026-06-30", 42.5, 0.85, 23.45),
    ];
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = String(input);
        if (url.includes("/analytics/snapshot") && init?.method === "POST") {
          saved = true;
          return jsonResponse(snapshot, 201);
        }
        if (url.includes("/analytics/history")) {
          return jsonResponse({
            symbol: "1",
            items: saved ? items : [],
            total: saved ? items.length : 0,
            limit: 30,
            notice: null,
          });
        }
        return jsonResponse({});
      }),
    );
    render(<SymbolAnalyticsCard securityId={1} />);
    await waitFor(() => expect(screen.getByTestId("analytics-empty")).toBeInTheDocument());

    fireEvent.click(screen.getByTestId("save-analytics-snapshot"));
    await waitFor(() => expect(screen.getByTestId("analytics-as-of")).toHaveTextContent("2026-06-30"));
    const card = screen.getByTestId("symbol-analytics-card");
    expect(card).toHaveTextContent("多头排列");
    expect(card).toHaveTextContent("23.45%");
    expect(card).toHaveTextContent("基准 000001");
    expect(card).toHaveTextContent("0.876"); // correlation
    expect(card).toHaveTextContent("3.21%"); // alpha

    // Trend chart appears with >=2 snapshots and metric switching works.
    expect(screen.getByTestId("trend-chart")).toBeInTheDocument();
    fireEvent.click(screen.getByTestId("trend-metric-sharpe_ratio"));
    expect(screen.getByTestId("trend-chart")).toBeInTheDocument();
    fireEvent.click(screen.getByTestId("trend-metric-annualized_volatility_pct"));
    expect(screen.getByTestId("trend-chart")).toBeInTheDocument();
  });
});

