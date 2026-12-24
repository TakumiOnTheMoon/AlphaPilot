import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import ReturnDistributionChart from "@/components/ReturnDistributionChart";
import TopDrawdownsTable from "@/components/TopDrawdownsTable";

const distribution = {
  mean_pct: 0.12,
  median_pct: 0.1,
  skewness: -0.35,
  var_95_pct: -1.85,
  std_pct: 1.2,
  sample_size: 120,
  histogram: [
    { lower_pct: -2.5, upper_pct: -1.5, count: 3 },
    { lower_pct: -1.5, upper_pct: -0.5, count: 18 },
    { lower_pct: -0.5, upper_pct: 0.5, count: 60 },
    { lower_pct: 0.5, upper_pct: 1.5, count: 30 },
    { lower_pct: 1.5, upper_pct: 2.5, count: 9 },
  ],
};

const drawdowns = [
  {
    depth_pct: 12.5,
    start_date: "2026-02-01",
    trough_date: "2026-02-10",
    recovery_date: "2026-03-01",
    recovery_days: 19,
    recovered: true,
  },
  {
    depth_pct: 6.3,
    start_date: "2026-04-01",
    trough_date: "2026-04-08",
    recovery_date: null,
    recovery_days: 5,
    recovered: false,
  },
];

describe("ReturnDistributionChart", () => {
  it("renders SVG bars, VaR marker and summary", () => {
    render(<ReturnDistributionChart distribution={distribution} />);
    expect(screen.getByRole("img", { name: "收益分布直方图" })).toBeInTheDocument();
    expect(screen.getByTestId("return-bar-0")).toBeInTheDocument();
    expect(screen.getByTestId("return-bar-4")).toBeInTheDocument();
    expect(screen.getByTestId("return-var-line")).toBeInTheDocument();
    const summary = screen.getByTestId("return-distribution-summary");
    expect(summary).toHaveTextContent("样本 120 天");
    expect(summary).toHaveTextContent("95% 日 VaR -1.85%");
  });

  it("shows empty state without buckets", () => {
    render(
      <ReturnDistributionChart
        distribution={{
          ...distribution,
          sample_size: 0,
          histogram: [],
          mean_pct: 0,
          median_pct: 0,
          var_95_pct: 0,
          std_pct: 0,
        }}
      />,
    );
    expect(screen.getByTestId("return-distribution-empty")).toBeInTheDocument();
  });
});

describe("TopDrawdownsTable", () => {
  it("renders top drawdown episodes with recovery status", () => {
    render(<TopDrawdownsTable drawdowns={drawdowns} />);
    expect(screen.getByTestId("top-drawdowns-table")).toBeInTheDocument();
    expect(screen.getByTestId("drawdown-row-0")).toHaveTextContent("-12.50%");
    expect(screen.getByTestId("drawdown-row-0")).toHaveTextContent("已修复");
    expect(screen.getByTestId("drawdown-row-1")).toHaveTextContent("-6.30%");
    expect(screen.getByTestId("drawdown-row-1")).toHaveTextContent("未修复");
    expect(screen.getByTestId("drawdown-row-1")).toHaveTextContent("--");
  });

  it("shows empty text when there are no drawdowns", () => {
    render(<TopDrawdownsTable drawdowns={[]} />);
    expect(screen.getByTestId("top-drawdowns-empty")).toBeInTheDocument();
  });
});
