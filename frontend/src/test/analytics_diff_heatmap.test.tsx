import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import SymbolAnalyticsCard from "@/components/SymbolAnalyticsCard";
import ParameterHeatmapPanel from "@/components/ParameterHeatmapPanel";

function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status });
}

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("F05 analytics diff bar", () => {
  it("renders delta capsules when diff exists", async () => {
    const snap = {
      id: 1,
      symbol: "1",
      as_of_date: "2026-06-30",
      data_source: "mock",
      metrics_json: {
        symbol: "1", as_of_date: "2026-06-30", bar_count: 130, last_close: 12.5,
        annualized_volatility_pct: 23.45, beta: 1.023, sharpe_ratio: 0.85,
        max_drawdown_pct: 12.34, ma_alignment: "bullish", rsi_14: 58.5,
        bollinger_position: 0.72, trend_score: 42.5,
      },
    };
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.includes("/analytics/diff")) {
          return jsonResponse({
            symbol: "1",
            has_diff: true,
            from_date: "2026-06-29",
            to_date: "2026-06-30",
            before: {},
            after: {},
            delta: { trend_score: 0.4, sharpe: 0.12, annualized_volatility: -1.3, max_drawdown: null, beta: null },
            notice: "研究辅助",
          });
        }
        if (url.includes("/analytics/history")) {
          return jsonResponse({ symbol: "1", items: [snap], total: 1, limit: 30, notice: null });
        }
        return jsonResponse({});
      }),
    );
    render(<SymbolAnalyticsCard securityId={1} />);
    await waitFor(() => expect(screen.getByTestId("analytics-diff-bar")).toBeInTheDocument());
    const bar = screen.getByTestId("analytics-diff-bar");
    expect(bar).toHaveTextContent("+0.4");
    expect(bar).toHaveTextContent("+0.12");
    expect(bar).toHaveTextContent("-1.3%");
  });
});

describe("F05 heatmap CSV export", () => {
  it("exports grid CSV", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("/heatmap/export.csv")) {
        return new Response("param_x,param_y,sharpe,total_return,max_drawdown\n", { status: 200 });
      }
      return jsonResponse({});
    });
    vi.stubGlobal("fetch", fetchMock);
    render(
      <ParameterHeatmapPanel
        securities={[
          {
            security_id: 1, code: "600000", name: "浦发", exchange: "SH", security_type: "stock",
            listing_status: "listed", industry: "银行", latest_close: 10, latest_trade_date: "2026-06-30",
            change_pct: 0, quality_status: "ok", source: "mock",
          },
        ]}
      />,
    );
    fireEvent.click(screen.getByTestId("heatmap-export-csv"));
    await waitFor(() =>
      expect(screen.getByTestId("heatmap-notice")).toHaveTextContent("网格 CSV 已导出"),
    );
    expect(fetchMock.mock.calls.some((c) => String(c[0]).includes("heatmap/export.csv"))).toBe(true);
  });
});
