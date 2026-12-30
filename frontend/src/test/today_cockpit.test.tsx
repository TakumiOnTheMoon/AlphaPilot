import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import TodayCockpit from "@/components/TodayCockpit";

function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status });
}

const PRESET_KEY = "alphapilot.portfolio_studio.presets";
const PRESET = JSON.stringify([
  { name: "核心组合", config: { symbols: [1, 2, 3], allocation_method: "equal_weight" } },
]);

const regime = {
  has_regime: true,
  reason: null,
  segments: [{ regime: "bull_low_vol", start: "2025-01-01", end: "2025-03-31", days: 42 }],
  current_regime: "bull_low_vol",
  notice: "",
};
const plan = {
  orders: [
    { symbol: "1", side: "BUY", trade_shares: 100, estimated_amount: 1000, total_cost: 2, drift_pct: 0.08 },
    { symbol: "2", side: "SELL", trade_shares: 50, estimated_amount: 500, total_cost: 1, drift_pct: -0.06 },
  ],
  summary: { total_buy_amount: 1000, total_sell_amount: 500, total_estimated_cost: 3, total_turnover: 0.1, cash_before: 100000, projected_cash: 100497, order_count: 2 },
  notice: "",
};
const risk = {
  window: 120,
  symbols: ["1", "2", "3"],
  correlation_matrix: [[1, 0.4, 0.3], [0.4, 1, 0.5], [0.3, 0.5, 1]],
  weights: { "1": 0.4, "2": 0.35, "3": 0.25 },
  risk_contributions: [
    { symbol: "1", weight: 0.4, mrc: 0.01, rc: 0.004, rc_pct: 0.45 },
    { symbol: "2", weight: 0.35, mrc: 0.01, rc: 0.0035, rc_pct: 0.35 },
    { symbol: "3", weight: 0.25, mrc: 0.008, rc: 0.002, rc_pct: 0.2 },
  ],
  portfolio_volatility: 14.2,
  diversification_ratio: 1.12,
  notice: "",
};
const digest = {
  as_of: "2026-12-27",
  symbols: ["1", "2", "3"],
  resonance: [
    { symbol: "600000", long_count: 5 },
    { symbol: "000001", long_count: 4 },
    { symbol: "600036", long_count: 3 },
    { symbol: "000002", long_count: 2 },
  ],
  snapshot_changes: [
    { symbol: "600000", score: 0.85 },
    { symbol: "000001", score: 0.42 },
    { symbol: "600036", score: 0.21 },
  ],
  quality_audit: {},
  markdown_summary: "AlphaPilot 自选股每日巡检摘要\n多头共振",
  notice: "",
};

function mockFetch(overrides: Record<string, number | { status: number; body: unknown }> = {}) {
  return vi.fn(async (input: RequestInfo | URL) => {
    const url = String(input);
    const pick = (key: string, fallback: unknown, numberOrObj?: number | { status: number; body: unknown }) => {
      if (url.includes(key)) {
        if (numberOrObj === undefined) return jsonResponse(fallback);
        return typeof numberOrObj === "number"
          ? new Response("err", { status: numberOrObj })
          : jsonResponse(numberOrObj.body, numberOrObj.status);
      }
      return undefined;
    };
    return (
      pick("/research/regime/analyze", regime, overrides.regime) ??
      pick("/portfolio/rebalance/plan", plan, overrides.plan) ??
      pick("/portfolio/correlation-risk", risk, overrides.risk) ??
      pick("/research/digest/preview", digest, overrides.digest) ??
      (url.includes("/notifications/dispatch")
        ? jsonResponse({ results: [], message: { title: "推送", preview: "" }, notice: "" })
        : jsonResponse({}))
    );
  });
}

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});


describe("Today Cockpit", () => {
  it("renders 4 aggregated cards with deep links and one-click push", async () => {
    const store = new Map<string, string>([[PRESET_KEY, PRESET]]);
    vi.stubGlobal("localStorage", { getItem: (k: string) => store.get(k) ?? null, setItem: (k: string, v: string) => store.set(k, v) });
    const fetchMock = mockFetch();
    vi.stubGlobal("fetch", fetchMock);
    render(<TodayCockpit />);

    await waitFor(() => expect(screen.getByTestId("today-regime-badge")).toHaveTextContent("低波上涨"));
    expect(screen.getByTestId("today-thinking-pill")).toHaveClass("ap-pill-surface");
    expect(screen.getByTestId("today-thinking-pill-status")).toBeInTheDocument();
    expect(
      ["/research/regime/analyze", "/portfolio/rebalance/plan", "/portfolio/correlation-risk", "/research/digest/preview"].every((p) =>
        fetchMock.mock.calls.some((c) => String(c[0]).includes(p)),
      ),
    ).toBe(true);
    expect(screen.getByTestId("today-regime-badge")).toHaveTextContent("低波上涨");
    expect(screen.getByTestId("today-regime-days")).toHaveTextContent("持续 42 个交易日");
    expect(screen.getByTestId("today-rebalance-card")).toHaveTextContent("BUY 1 笔");
    expect(screen.getByTestId("today-rebalance-card")).toHaveTextContent("SELL 1 笔");
    expect(screen.getByTestId("today-risk-card")).toHaveTextContent("分散化比率 1.120");
    expect(screen.getByTestId("today-resonance")).toHaveTextContent("600000");
    expect(screen.getByTestId("today-resonance")).not.toHaveTextContent("000002");
    expect(screen.getByTestId("today-snapshot-changes")).toHaveTextContent("0.8500");
    expect(screen.getByTestId("today-regime-link").getAttribute("href")).toBe("/portfolio?view=studio");
    expect(screen.getByTestId("today-screener-link").getAttribute("href")).toBe("/screener");
    expect(screen.getByTestId("today-diagnostics-link").getAttribute("href")).toBe("/diagnostics");

    fireEvent.click(screen.getByTestId("today-push-digest"));
    await waitFor(() => expect(screen.getByText("已推送至已启用渠道")).toBeInTheDocument());
    expect(screen.getByTestId("today-push-digest")).toHaveAttribute("data-pushed", "true");
    expect(screen.getByTestId("today-push-done")).toBeInTheDocument();
  });

  it("degrades only the failing card", async () => {
    const store = new Map<string, string>([[PRESET_KEY, PRESET]]);
    vi.stubGlobal("localStorage", { getItem: (k: string) => store.get(k) ?? null });
    vi.stubGlobal("fetch", mockFetch({ risk: 500 }));
    render(<TodayCockpit />);

    await waitFor(() => expect(screen.getByTestId("today-rebalance-card")).toHaveTextContent("BUY 1 笔"));
    expect(screen.getByTestId("today-risk-card")).toHaveTextContent("局部降级");
    expect(screen.getByTestId("today-regime-badge")).toHaveTextContent("低波上涨");
    expect(screen.getByTestId("today-resonance")).toHaveTextContent("600000");
  });

  it("shows gentle empty state when no portfolio preset exists", async () => {
    const store = new Map<string, string>();
    vi.stubGlobal("localStorage", { getItem: (k: string) => store.get(k) ?? null });
    const fetchMock = mockFetch();
    vi.stubGlobal("fetch", fetchMock);
    render(<TodayCockpit />);

    await waitFor(() => expect(screen.getByTestId("today-rebalance-empty")).toBeInTheDocument());
    expect(screen.getByTestId("today-rebalance-empty")).toHaveTextContent("组合工作室");
    expect(fetchMock.mock.calls.some((c) => String(c[0]).includes("/research/digest/preview"))).toBe(true);
  });
});
