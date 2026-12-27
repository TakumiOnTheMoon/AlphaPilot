import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import RegimeRibbon from "@/components/RegimeRibbon";
import RegimeRibbonCard from "@/components/RegimeRibbonCard";

const regimeData = {
  has_regime: true,
  reason: null,
  segments: [
    { regime: "bull_low_vol" as const, start: "2025-01-01", end: "2025-03-31", days: 90 },
    { regime: "bear_high_vol" as const, start: "2025-04-01", end: "2025-04-30", days: 30 },
  ],
  current_regime: "bear_high_vol" as const,
  attribution_by_regime: {
    bull_low_vol: { days: 90, share_pct: 75, cumulative_return_pct: 12, annualized_return_pct: 15, sharpe_ratio: 1.2, max_drawdown_pct: 2 },
    bear_high_vol: { days: 30, share_pct: 25, cumulative_return_pct: -6, annualized_return_pct: -10, sharpe_ratio: -0.5, max_drawdown_pct: 8 },
  },
  defensive_comparison: {
    high_vol_cash_ratio: 0.5,
    raw_metrics: { total_return_pct: 6, max_drawdown_pct: 8, sharpe_ratio: 0.5 },
    defensive_metrics: { total_return_pct: 7, max_drawdown_pct: 5, sharpe_ratio: 0.7 },
    max_drawdown_improvement_pct: 3,
    return_delta_pct: 1,
  },
  notice: "研究模拟",
};

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("U13 regime ribbon", () => {
  it("renders current badge, segments and attribution table", () => {
    render(<RegimeRibbon data={regimeData} />);
    expect(screen.getByTestId("regime-current-badge")).toHaveTextContent("高波恐慌");
    expect(screen.getByTestId("regime-ribbon-bar").children).toHaveLength(2);
    expect(screen.getByTestId("regime-attribution-table")).toHaveTextContent("低波上涨");
    expect(screen.getByTestId("regime-ribbon")).toHaveTextContent("高波降仓回撤改善 3.00%");
  });

  it("loads regime data on demand from /backtest card", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("/api/v1/watchlists")) {
        return new Response(JSON.stringify([{ id: 1, name: "默认", items: [{ security_id: 1 }, { security_id: 2 }] }]), { status: 200 });
      }
      if (url.includes("/research/regime/analyze")) {
        return new Response(JSON.stringify(regimeData), { status: 200 });
      }
      return new Response("{}", { status: 200 });
    });
    vi.stubGlobal("fetch", fetchMock);
    render(<RegimeRibbonCard />);
    fireEvent.click(screen.getByText("市场环境状态（Trend × Volatility Ribbon）"));
    await waitFor(() => expect(screen.getByTestId("regime-ribbon")).toBeInTheDocument());
    expect(fetchMock.mock.calls.some((c) => String(c[0]).includes("/research/regime/analyze"))).toBe(true);
  });
});
