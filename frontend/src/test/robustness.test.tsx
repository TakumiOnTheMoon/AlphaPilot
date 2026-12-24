import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import FanChart from "@/components/FanChart";
import RobustnessPanel from "@/components/RobustnessPanel";
import WindowComparisonChart from "@/components/WindowComparisonChart";
import type { BacktestRun, FanPoint, SecuritySummary, WalkForwardWindow } from "@/lib/api";

function jsonResponse(body: unknown) {
  return new Response(JSON.stringify(body), { status: 200 });
}

const securities: SecuritySummary[] = [
  {
    security_id: 1,
    code: "600000",
    exchange: "SH",
    name: "浦发银行",
    security_type: "stock",
    listing_status: "listed",
    industry: "银行",
    latest_close: 10,
    latest_trade_date: "2026-06-30",
    change_pct: 1,
    quality_status: "ok",
    source: "mock",
  },
];

const runs = [
  {
    id: 7,
    code: "600000",
    name: "浦发银行",
    strategy_name: "MA_CROSS",
    start_date: "2026-01-01",
    end_date: "2026-06-30",
    initial_cash: 100000,
    equity_curve: [],
  },
] as unknown as BacktestRun[];

const fan: FanPoint[] = [
  { index: 0, p5: 100000, p25: 100000, p50: 100000, p75: 100000, p95: 100000 },
  { index: 1, p5: 90000, p25: 97000, p50: 101000, p75: 104000, p95: 110000 },
  { index: 2, p5: 85000, p25: 95000, p50: 103000, p75: 108000, p95: 118000 },
];

const windows: WalkForwardWindow[] = [
  {
    window_index: 1,
    train_start: "2026-01-01",
    train_end: "2026-02-01",
    test_start: "2026-02-02",
    test_end: "2026-02-15",
    best_params: { fast_window: 2, slow_window: 6 },
    in_sample_metrics: { total_return_pct: 5, sharpe_ratio: 1.2 } as never,
    oos_metrics: { total_return_pct: 2, sharpe_ratio: 0.8 } as never,
    oos_degradation_pct: 3,
    is_candidates_evaluated: 4,
    is_skipped_invalid: 0,
  },
];

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("Phase S robustness UI", () => {
  it("renders Monte Carlo fan band and median path", () => {
    render(<FanChart points={fan} initialEquity={100000} terminal={{ p5: 85000, p50: 103000, p95: 118000 }} />);
    expect(screen.getByTestId("fan-chart")).toBeInTheDocument();
    expect(screen.getByRole("img", { name: "蒙特卡洛扇形图" })).toBeInTheDocument();
    expect(screen.getByTestId("fan-terminal")).toHaveTextContent("85000.00");
  });

  it("renders Walk-Forward IS/OOS window bars", () => {
    render(<WindowComparisonChart windows={windows} />);
    expect(screen.getByTestId("wf-window-chart")).toBeInTheDocument();
    expect(screen.getByTestId("wf-bar-is-1")).toBeInTheDocument();
    expect(screen.getByTestId("wf-bar-oos-1")).toBeInTheDocument();
  });

  it("runs walk-forward and monte carlo requests and shows results", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string) => {
        if (url.includes("/api/v1/backtest/walk-forward")) {
          return jsonResponse({
            strategy: "MA_CROSS",
            train_days: 30,
            test_days: 10,
            step_days: 10,
            sort_by: "in_sample_total_return",
            window_count: 1,
            windows,
            oos_equity_curve: [{ date: "2026-02-02", equity: 100000 }],
            oos_metrics: { total_return_pct: 2, max_drawdown_pct: 4, sharpe_ratio: 0.8, bar_count: 10 },
            avg_is_return_pct: 5,
            avg_oos_return_pct: 2,
            avg_is_sharpe: 1.2,
            avg_oos_sharpe: 0.8,
            avg_degradation_pct: 3,
            avg_degradation_rate_pct: 60,
            market_rules: {},
            fee_model: {},
            risk_free_rate: 0.02,
            notice: "模拟声明",
          });
        }
        if (url.includes("/api/v1/backtest/monte-carlo")) {
          return jsonResponse({
            n_paths: 500,
            seed: 42,
            sample_size: 100,
            horizon: 2,
            initial_equity: 100000,
            percentiles: [5, 25, 50, 75, 95],
            fan_curve: fan,
            terminal_percentiles: { p5: 85000, p25: 95000, p50: 103000, p75: 108000, p95: 118000 },
            max_drawdown_percentiles: { p50: 5, p75: 8, p95: 15 },
            extreme_max_drawdown_pct: 15,
            tail_survival_probability: 0.62,
            loss_probability: 0.38,
            source: "run",
            run_id: 7,
            notice: "模拟声明",
          });
        }
        return jsonResponse({});
      }),
    );
    render(<RobustnessPanel securities={securities} runs={runs} />);
    fireEvent.click(screen.getByTestId("wf-submit"));
    await waitFor(() => expect(screen.getByTestId("wf-result")).toBeInTheDocument());
    expect(screen.getByTestId("wf-table")).toHaveTextContent("W1");
    expect(screen.getByTestId("wf-bar-is-1")).toBeInTheDocument();

    fireEvent.click(screen.getByTestId("mc-submit"));
    await waitFor(() => expect(screen.getByTestId("mc-result")).toBeInTheDocument());
    expect(screen.getByTestId("mc-result")).toHaveTextContent("95% 极端最大回撤");
    expect(screen.getByTestId("fan-chart")).toBeInTheDocument();
  });
});
