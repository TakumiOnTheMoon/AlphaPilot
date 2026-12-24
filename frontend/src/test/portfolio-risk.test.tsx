import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import MonthlyReturnHeatmap, {
  returnColorClass,
  returnIntensity,
} from "@/components/MonthlyReturnHeatmap";
import PortfolioRiskCard from "@/components/PortfolioRiskCard";
import type { PortfolioRiskReport } from "@/lib/api";

const report: PortfolioRiskReport = {
  data_source: "mock",
  note: "风险体检说明",
  as_of: "2026-06-30",
  position_count: 2,
  total_market_value: 1000,
  total_cost: 900,
  cash: 100,
  cash_share_pct: 9.09,
  invested_share_pct: 90.91,
  cr1_pct: 70,
  cr3_pct: 100,
  cr5_pct: 100,
  hhi: 0.58,
  top_positions: [
    {
      security_id: 1,
      code: "600000",
      name: "*ST测试",
      board_type: "MAIN",
      industry: "银行",
      is_st: true,
      quantity: 100,
      total_cost: 500,
      market_value: 700,
      weight_pct: 70,
    },
  ],
  monthly_returns: [{ year: 2026, month: 3, return_pct: 5.5, start_equity: 1000, end_equity: 1055 }],
  drawdown: {
    current_drawdown_pct: 0,
    max_drawdown_pct: 12.5,
    max_drawdown_start: "2026-02-01",
    max_drawdown_trough: "2026-02-20",
    recovery_days: 30,
    recovered: true,
  },
  hints: [
    { code: "single_position_concentration", level: "warning", message: "单一持仓占比 70.00% 超过阈值 35%（集中度偏高，仅供参考）。" },
    { code: "st_exposure", level: "warning", message: "ST/风险警示持仓 1 只（600000），市值占比 70.00%" },
  ],
};

describe("MonthlyReturnHeatmap", () => {
  it("renders year x month cells and an empty state", () => {
    render(<MonthlyReturnHeatmap cells={report.monthly_returns} />);
    expect(screen.getByTestId("monthly-return-heatmap")).toBeInTheDocument();
    expect(screen.getByTestId("heatmap-cell-2026-3")).toHaveTextContent("+5.5%");
    expect(screen.getByTestId("heatmap-cell-2026-1")).toBeInTheDocument();
  });

  it("shows an empty state when there are no cells", () => {
    render(<MonthlyReturnHeatmap cells={[]} />);
    expect(screen.getByTestId("monthly-return-heatmap-empty")).toBeInTheDocument();
  });

  it("maps sign and magnitude to color/intensity helpers", () => {
    expect(returnColorClass(6)).toContain("red");
    expect(returnColorClass(-6)).toContain("green");
    expect(returnColorClass(0)).toContain("slate");
    expect(returnColorClass(null)).toContain("slate");
    expect(returnIntensity(0)).toBeLessThan(returnIntensity(5));
    expect(returnIntensity(50)).toBeLessThanOrEqual(0.9);
  });
});

describe("PortfolioRiskCard", () => {
  it("renders concentration metrics, drawdowns, hints and the heatmap", () => {
    render(<PortfolioRiskCard report={report} />);
    expect(screen.getByTestId("risk-cr1")).toHaveTextContent("70.00%");
    expect(screen.getByTestId("risk-hhi")).toHaveTextContent("0.5800");
    expect(screen.getByTestId("risk-max-drawdown")).toHaveTextContent("-12.50%");
    expect(screen.getByTestId("risk-recovery-days")).toHaveTextContent("30 天");
    expect(screen.getByTestId("risk-hint-single_position_concentration")).toBeInTheDocument();
    expect(screen.getByTestId("risk-hint-message-st_exposure")).toBeInTheDocument();
    expect(screen.getByTestId("risk-pos-1")).toHaveTextContent("ST");
    expect(screen.getByTestId("monthly-return-heatmap")).toBeInTheDocument();
    expect(screen.getByText(report.note)).toBeInTheDocument();
  });

  it("shows the no-hint badge when hints are empty", () => {
    render(<PortfolioRiskCard report={{ ...report, hints: [] }} />);
    expect(screen.getByTestId("risk-hint-none")).toBeInTheDocument();
  });
});
