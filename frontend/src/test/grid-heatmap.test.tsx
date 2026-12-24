import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { GridHeatmap, buildHeatmapMatrix } from "@/components/GridHeatmap";
import type { GridCandidate } from "@/lib/api";

const rows: GridCandidate[] = [
  {
    rank: 1,
    params: { fast_window: 5, slow_window: 30 },
    in_sample_metrics: { total_return_pct: 4.2, annualized_return_pct: 8, max_drawdown_pct: 1, trade_count: 1, win_rate_pct: 100, final_cash: 1, bar_count: 1, skipped_quality_bars: 0, start_date: null, end_date: null },
    oos_metrics: { total_return_pct: 10.0, annualized_return_pct: 12, max_drawdown_pct: 1.5, trade_count: 1, win_rate_pct: 100, final_cash: 1, bar_count: 1, skipped_quality_bars: 0, start_date: null, end_date: null },
    oos_degradation: -5.8,
  },
  {
    rank: 2,
    params: { fast_window: 3, slow_window: 20 },
    in_sample_metrics: { total_return_pct: 12.5, annualized_return_pct: 20, max_drawdown_pct: 2, trade_count: 1, win_rate_pct: 100, final_cash: 1, bar_count: 1, skipped_quality_bars: 0, start_date: null, end_date: null },
    oos_metrics: { total_return_pct: 6.25, annualized_return_pct: 10, max_drawdown_pct: 3, trade_count: 1, win_rate_pct: 100, final_cash: 1, bar_count: 1, skipped_quality_bars: 0, start_date: null, end_date: null },
    oos_degradation: 6.25,
  },
];

describe("GridHeatmap", () => {
  it("builds sorted fast/slow matrix and renders dual IS/OOS SVG views", () => {
    const matrix = buildHeatmapMatrix(rows);
    expect(matrix.fasts).toEqual([3, 5]);
    expect(matrix.slows).toEqual([20, 30]);

    render(<GridHeatmap rows={rows} strategy="MA_CROSS" />);
    expect(screen.getByTestId("grid-heatmap")).toBeInTheDocument();
    expect(screen.getByText("样本内 (IS) 总收益")).toBeInTheDocument();
    expect(screen.getByText("样本外 (OOS) 总收益")).toBeInTheDocument();
    expect(screen.getByRole("img", { name: "样本内 (IS) 总收益热力图" })).toBeInTheDocument();
    expect(screen.getByRole("img", { name: "样本外 (OOS) 总收益热力图" })).toBeInTheDocument();

    // 3x20 IS = 12.5%, OOS = 6.3% (one decimal); missing 3x30 combination renders "--".
    expect(screen.getByTestId("heatmap-cell-is-3-20").parentElement).toHaveTextContent("+12.5%");
    expect(screen.getByTestId("heatmap-cell-oos-3-20").parentElement).toHaveTextContent("+6.3%");
    expect(screen.getByTestId("heatmap-cell-is-3-30").parentElement).toHaveTextContent("--");
  });

  it("shows a hint for non-MA_CROSS strategies", () => {
    render(<GridHeatmap rows={rows} strategy="MOMENTUM" />);
    expect(screen.getByTestId("grid-heatmap-note")).toHaveTextContent("仅支持 MA_CROSS");
    expect(screen.queryByTestId("grid-heatmap")).not.toBeInTheDocument();
  });
});
