import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import RiskStressPanel from "@/components/RiskStressPanel";

function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status });
}

const stressResponse = {
  security_id: 1,
  code: "600000",
  name: "浦发银行",
  window: 60,
  notice: "压力测试为纯参数冲击模拟",
  scenarios: [
    {
      scenario: "equity_crash_20",
      label: "急跌 -20%",
      before: {
        total_return_pct: 10,
        annualized_return_pct: 20,
        sharpe_ratio: 1.1,
        max_drawdown_pct: 5,
        var_95: -0.03,
        cvar_95: -0.05,
      },
      after: {
        total_return_pct: -12,
        annualized_return_pct: -20,
        sharpe_ratio: -0.6,
        max_drawdown_pct: 22,
        var_95: -0.08,
        cvar_95: -0.12,
      },
      equity_curve: [1, 0.88],
    },
  ],
  rolling: [
    { index: 0, rolling_volatility_pct: 20, rolling_sharpe: 0.5, rolling_max_drawdown_pct: 4 },
    { index: 1, rolling_volatility_pct: 25, rolling_sharpe: 0.8, rolling_max_drawdown_pct: 6 },
  ],
  top_drawdowns: [
    {
      start_date: "2026-01-01",
      trough_date: "2026-01-10",
      recovery_date: "2026-01-20",
      depth_pct: 12.5,
      duration_days: 9,
      recovery_days: 10,
      recovered: true,
    },
  ],
};

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("Phase Y RiskStressPanel", () => {
  it("shows empty state, runs stress test and renders results", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = String(input);
        if (url.includes("/research/risk/stress-test") && init?.method === "POST") {
          return jsonResponse(stressResponse);
        }
        return jsonResponse({});
      }),
    );
    render(<RiskStressPanel securityId={1} />);
    expect(screen.getByTestId("stress-empty")).toBeInTheDocument();

    fireEvent.click(screen.getByTestId("run-stress-test"));
    await waitFor(() => expect(screen.getByTestId("stress-table")).toBeInTheDocument());
    expect(screen.getByText(/equity_crash_20/)).toBeInTheDocument();
    expect(screen.getByTestId("stress-drawdowns")).toHaveTextContent("12.50%");
    expect(screen.getByTestId("stress-rolling-chart")).toBeInTheDocument();
  });
});
