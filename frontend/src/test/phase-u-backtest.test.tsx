import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import ParameterHeatmap from "@/components/ParameterHeatmap";
import ParameterHeatmapPanel, { parseNumberList } from "@/components/ParameterHeatmapPanel";
import StrategyCombinePanel from "@/components/StrategyCombinePanel";
import type { BacktestRun, ParamHeatmapResponse, PortfolioCombineResponse } from "@/lib/api";

function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status });
}

const heatmapData: ParamHeatmapResponse = {
  strategy: "MA_CROSS",
  x_param: "fast_window",
  y_param: "slow_window",
  x_values: [3, 5],
  y_values: [10, 20],
  metric: "sharpe",
  metric_key: "sharpe_ratio",
  metric_label: "夏普比率",
  higher_is_better: true,
  cells: [
    { x_index: 0, y_index: 0, x: 3, y: 10, params: { fast_window: 3, slow_window: 10 }, valid: true, error: null, total_return_pct: 12.5, annualized_return_pct: 10.1, sharpe_ratio: 0.82, calmar_ratio: 0.9, max_drawdown_pct: 8.2, trade_count: 4 },
    { x_index: 1, y_index: 0, x: 5, y: 10, params: { fast_window: 5, slow_window: 10 }, valid: true, error: null, total_return_pct: 9.5, annualized_return_pct: 7.1, sharpe_ratio: 0.45, calmar_ratio: 0.5, max_drawdown_pct: 9.5, trade_count: 3 },
    { x_index: 0, y_index: 1, x: 3, y: 20, params: { fast_window: 3, slow_window: 20 }, valid: true, error: null, total_return_pct: 14.5, annualized_return_pct: 11.1, sharpe_ratio: 0.92, calmar_ratio: 1.0, max_drawdown_pct: 7.2, trade_count: 5 },
    { x_index: 1, y_index: 1, x: 5, y: 20, params: { fast_window: 5, slow_window: 20 }, valid: false, error: "invalid", total_return_pct: null, annualized_return_pct: null, sharpe_ratio: null, calmar_ratio: null, max_drawdown_pct: null, trade_count: null },
  ],
  evaluated_count: 3,
  skipped_invalid: 1,
  max_cells: 36,
  best_cell: { x: 3, y: 20, value: 0.92, params: { fast_window: 3, slow_window: 20 } },
  plateau_analysis: {
    is_plateau: true,
    neighbor_count: 2,
    neighbor_average: 0.64,
    best_value: 0.92,
    quality: "plateau",
    note: "邻域均值接近最优值，呈现稳定参数高原。",
  },
  risk_free_rate: 0.02,
  notice: "仅研究辅助",
};

const zeroMetrics = {
  total_return_pct: 0,
  annualized_return_pct: 0,
  max_drawdown_pct: 0,
  trade_count: 0,
  win_rate_pct: 0,
  final_cash: 100000,
  bar_count: 0,
  skipped_quality_bars: 0,
  start_date: null,
  end_date: null,
};

const runs: BacktestRun[] = [
  { id: 1, strategy_name: "MA_CROSS", params: { fast_window: 5, slow_window: 20 }, security_id: 1, code: "600000", name: "浦发银行", start_date: "2025-01-02", end_date: "2025-06-30", initial_cash: 100000, fee_rate: 0.0003, slippage_bps: 5, metrics: zeroMetrics, equity_curve: [], trades: [], data_source: "mock", notice: "sim", captured_at: "2026-12-24T00:00:00Z" },
  { id: 2, strategy_name: "MOMENTUM", params: { lookback_window: 10, threshold_pct: 2 }, security_id: 2, code: "000001", name: "平安银行", start_date: "2025-01-02", end_date: "2025-06-30", initial_cash: 100000, fee_rate: 0.0003, slippage_bps: 5, metrics: zeroMetrics, equity_curve: [], trades: [], data_source: "mock", notice: "sim", captured_at: "2026-12-24T00:00:00Z" },
];


const combineData: PortfolioCombineResponse = {
  run_ids: [1, 2],
  weights: { "1": 0.5, "2": 0.5 },
  aligned_dates: ["2025-01-02", "2025-01-03"],
  date_range: { start: "2025-01-02", end: "2025-01-03", points: 2 },
  equity_curve: [
    { date: "2025-01-02", equity: 100000 },
    { date: "2025-01-03", equity: 101500 },
  ],
  metrics: {
    total_return_pct: 1.5,
    annualized_return_pct: 8.5,
    sharpe_ratio: 1.1,
    calmar_ratio: 1.2,
    max_drawdown_pct: 3.2,
    annualized_volatility_pct: 12.4,
    final_equity: 101500,
    initial_cash: 100000,
    bar_count: 2,
    risk_free_rate: 0.02,
  },
  components: [
    { run_id: 1, code: "600000", name: "浦发银行", strategy_name: "MA_CROSS", params: {}, start_date: "2025-01-02", end_date: "2025-06-30", weight: 0.5, weight_pct: 50, normalized_total_return_pct: 2, normalized_annualized_return_pct: 6, annualized_volatility_pct: 10, sample_size: 1 },
    { run_id: 2, code: "000001", name: "平安银行", strategy_name: "MOMENTUM", params: {}, start_date: "2025-01-02", end_date: "2025-06-30", weight: 0.5, weight_pct: 50, normalized_total_return_pct: 1, normalized_annualized_return_pct: 4, annualized_volatility_pct: 9, sample_size: 1 },
  ],
  correlation: { run_ids: [1, 2], labels: ["#1", "#2"], matrix: [[1, 0.35], [0.35, 1]], sample_size: 1 },
  notice: "组合合成仅用于研究",
};

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("Phase U Stage 4 heatmap and strategy combine", () => {
  it("renders native SVG heatmap, switches metrics and shows hover details", () => {
    render(<ParameterHeatmap data={heatmapData} />);
    expect(screen.getByTestId("heatmap-plateau-badge")).toHaveTextContent("稳定参数高原");
    const cell = screen.getByTestId("param-heatmap-cell-0-0");
    fireEvent.mouseEnter(cell);
    expect(screen.getByTestId("heatmap-hover")).toHaveTextContent("fast_window=3");
    expect(screen.getByTestId("heatmap-hover")).toHaveTextContent("slow_window=10");
    expect(screen.getByTestId("param-heatmap-cell-0-0").parentElement).toHaveTextContent("0.82");
    fireEvent.click(screen.getByTestId("heatmap-metric-annualized"));
    expect(screen.getByTestId("param-heatmap-cell-0-0").parentElement).toHaveTextContent("10.10%");
    fireEvent.click(screen.getByTestId("heatmap-metric-max_drawdown"));
    expect(screen.getByTestId("param-heatmap-cell-0-0").parentElement).toHaveTextContent("8.20%");
    expect(screen.getByTestId("param-heatmap-cell-1-1")).toHaveAttribute("fill", "rgba(148, 163, 184, 0.25)");
  });

  it("auto-combines selected runs and updates weights", async () => {
    const bodies: unknown[] = [];
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string, init?: RequestInit) => {
        if (url.includes("/api/v1/backtest/portfolio-combine")) {
          bodies.push(JSON.parse(String(init?.body ?? "{}")));
          return jsonResponse(combineData);
        }
        return jsonResponse({});
      }),
    );
    render(<StrategyCombinePanel runs={runs} />);
    await waitFor(() => expect(screen.getByTestId("combine-result")).toBeInTheDocument());
    expect(screen.getByTestId("combine-sharpe")).toHaveTextContent("1.10");
    expect(screen.getByTestId("combine-correlation")).toBeInTheDocument();
    expect(screen.getByTestId("combine-component-1")).toHaveTextContent("50.00%");
    expect(bodies[0]).toEqual({ items: [{ run_id: 1, weight: 50 }, { run_id: 2, weight: 50 }], risk_free_rate: undefined });
    await act(async () => {
      fireEvent.change(screen.getByTestId("combine-weight-2"), { target: { value: "70" } });
    });
    await waitFor(() => expect(bodies.length).toBeGreaterThan(1));
    expect(bodies[bodies.length - 1]).toEqual({ items: [{ run_id: 1, weight: 50 }, { run_id: 2, weight: 70 }], risk_free_rate: undefined });
  });

  it("runs the heatmap panel request and parses candidate lists", async () => {
    expect(parseNumberList("3, 5, 8")).toEqual([3, 5, 8]);
    expect(parseNumberList("3,bad,")).toEqual([3]);
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string, init?: RequestInit) => {
        if (url.includes("/api/v1/backtest/param-heatmap")) {
          expect(JSON.parse(String(init?.body ?? "{}")).x_values).toEqual([3, 5, 8]);
          return jsonResponse(heatmapData);
        }
        return jsonResponse({});
      }),
    );
    render(
      <ParameterHeatmapPanel
        securities={[{ security_id: 1, code: "600000", exchange: "SH", name: "浦发银行", security_type: "stock", listing_status: "listed", industry: "银行", latest_close: 10, latest_trade_date: "2025-01-02", change_pct: 1, quality_status: "ok", source: "mock" }]}
      />,
    );
    await act(async () => {
      fireEvent.click(screen.getByTestId("param-heatmap-run"));
    });
    await waitFor(() => expect(screen.getByTestId("parameter-heatmap")).toBeInTheDocument());
  });
});
