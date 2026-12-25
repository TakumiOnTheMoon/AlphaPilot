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

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("Phase W SymbolAnalyticsCard", () => {
  it("shows empty hint when there is no history", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () =>
        jsonResponse({ symbol: "1", items: [], total: 0, limit: 30, notice: null }),
      ),
    );
    render(<SymbolAnalyticsCard securityId={1} />);
    await waitFor(() => expect(screen.getByTestId("analytics-empty")).toBeInTheDocument());
  });

  it("renders latest metrics, history and saves a new snapshot", async () => {
    let saved = false;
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
            items: saved ? [snapshot] : [],
            total: saved ? 1 : 0,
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
    expect(screen.getByTestId("symbol-analytics-card")).toHaveTextContent("多头排列");
    expect(screen.getByTestId("symbol-analytics-card")).toHaveTextContent("23.45%");
  });
});
