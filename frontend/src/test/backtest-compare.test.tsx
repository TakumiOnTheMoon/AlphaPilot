import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import BacktestCompareChart from "@/components/BacktestCompareChart";
import BacktestComparePanel from "@/components/BacktestComparePanel";
import type { BacktestCompareResponse } from "@/lib/api";

const response: BacktestCompareResponse = {
  run_ids: [1, 2],
  aligned_dates: ["2026-01-01", "2026-01-02"],
  date_range: { start: "2026-01-01", end: "2026-01-02", points: 2 },
  items: [
    {
      id: 1,
      code: "600000",
      name: "浦发银行",
      label: "#1 600000 浦发银行 · MA_CROSS",
      strategy_name: "MA_CROSS",
      params: { fast_window: 5, slow_window: 20 },
      start_date: "2026-01-01",
      end_date: "2026-01-02",
      initial_cash: 100000,
      metrics: {
        annualized_return_pct: 12,
        sharpe_ratio: 1.5,
        calmar_ratio: 2,
        max_drawdown_pct: 4,
        win_rate_pct: 60,
        turnover_ratio: 1.2,
        fee_drag_ratio_pct: 0.02,
        annualized_volatility_pct: 10,
        average_position_utilization_pct: 80,
      } as never,
      normalized_curve: [
        { date: "2026-01-01", equity: 100000, value: 1 },
        { date: "2026-01-02", equity: 110000, value: 1.1 },
      ],
    },
    {
      id: 2,
      code: "600001",
      name: "华夏银行",
      label: "#2 600001 华夏银行 · MOMENTUM",
      strategy_name: "MOMENTUM",
      params: { lookback_window: 10, threshold_pct: 2 },
      start_date: "2026-01-01",
      end_date: "2026-01-02",
      initial_cash: 100000,
      metrics: {
        annualized_return_pct: 6,
        sharpe_ratio: 0.8,
        calmar_ratio: 1,
        max_drawdown_pct: 8,
        win_rate_pct: 50,
        turnover_ratio: 0.8,
        fee_drag_ratio_pct: 0.03,
        annualized_volatility_pct: 14,
        average_position_utilization_pct: 60,
      } as never,
      normalized_curve: [
        { date: "2026-01-01", equity: 100000, value: 1 },
        { date: "2026-01-02", equity: 103000, value: 1.03 },
      ],
    },
  ],
  curves: [
    {
      run_id: 1,
      code: "600000",
      name: "浦发银行",
      strategy_name: "MA_CROSS",
      points: [
        { date: "2026-01-01", equity: 100000, value: 1 },
        { date: "2026-01-02", equity: 110000, value: 1.1 },
      ],
    },
    {
      run_id: 2,
      code: "600001",
      name: "华夏银行",
      strategy_name: "MOMENTUM",
      points: [
        { date: "2026-01-01", equity: 100000, value: 1 },
        { date: "2026-01-02", equity: 103000, value: 1.03 },
      ],
    },
  ],
  metric_matrix: [
    {
      key: "sharpe_ratio",
      label: "夏普比率",
      unit: "",
      better: "higher",
      values: { "1": 1.5, "2": 0.8 },
      best_run_id: 1,
    },
    {
      key: "max_drawdown_pct",
      label: "最大回撤",
      unit: "%",
      better: "lower",
      values: { "1": 4, "2": 8 },
      best_run_id: 1,
    },
    {
      key: "turnover_ratio",
      label: "换手率",
      unit: "x",
      better: "none",
      values: { "1": 1.2, "2": 0.8 },
      best_run_id: null,
    },
  ],
  best_by_metric: { sharpe_ratio: 1, max_drawdown_pct: 1, turnover_ratio: null },
  notice: "仅用于研究复盘",
};

describe("Phase S backtest comparison UI", () => {
  it("renders multi-line normalized chart with hover alignment", () => {
    render(<BacktestCompareChart curves={response.curves} />);
    expect(screen.getByRole("img", { name: "策略横向对比净值图" })).toBeInTheDocument();
    expect(screen.getByTestId("compare-line-1")).toBeInTheDocument();
    expect(screen.getByTestId("compare-line-2")).toBeInTheDocument();
  });

  it("renders comparison matrix and highlights best metrics", () => {
    const { container } = render(<BacktestComparePanel comparison={response} />);
    expect(screen.getByTestId("compare-panel")).toBeInTheDocument();
    expect(screen.getByTestId("compare-matrix")).toHaveTextContent("夏普比率");
    expect(screen.getByTestId("compare-matrix")).toHaveTextContent("1.50");
    expect(screen.getByTestId("metric-best-sharpe_ratio")).toHaveTextContent("★最优");
    expect(screen.getByTestId("metric-best-max_drawdown_pct")).toHaveTextContent("+4.00%");
    expect(container.textContent).toContain("费用拖累");
  });
});
