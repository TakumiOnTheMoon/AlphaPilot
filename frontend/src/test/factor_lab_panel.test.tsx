import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import FactorLabPanel from "@/components/FactorLabPanel";

function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status });
}

const scorecard = {
  scored_rows: [
    {
      symbol: "1",
      code: "600000",
      name: "浦发银行",
      rank: 1,
      total_score: 1.25,
      passed_filters: true,
      rsi: 55,
      factor_breakdown: {
        trend_score: { raw: 60, score: 1.2, weight: 0.1667 },
        sharpe: { raw: 1.1, score: 0.8, weight: 0.1667 },
        annualized_volatility: { raw: 18, score: 0.4, weight: 0.1667 },
        max_drawdown: { raw: 12, score: 0.5, weight: 0.1667 },
        alpha: { raw: 3, score: 0.9, weight: 0.1667 },
        signal_confluence: { raw: 4, score: 1.5, weight: 0.1667 },
      },
    },
    {
      symbol: "2",
      code: "000001",
      name: "平安银行",
      rank: 2,
      total_score: -0.5,
      passed_filters: true,
      rsi: 60,
      factor_breakdown: {},
    },
  ],
  filtered_out_count: 0,
  factor_coverage: {
    trend_score: 1,
    sharpe: 1,
    annualized_volatility: 1,
    max_drawdown: 1,
    alpha: 0.5,
    signal_confluence: 1,
  },
  weights: {},
  normalization: "zscore",
  filters: {},
  notice: "研究辅助",
};

const validation = {
  has_validation: true,
  reason: null,
  total_symbols: 2,
  groups: [
    { group: "Top", count: 1, symbols: ["1"], avg_return_pct: 4.0, avg_sharpe: 1.1, avg_drawdown_pct: 12 },
    { group: "Mid", count: 0, symbols: [], avg_return_pct: null, avg_sharpe: null, avg_drawdown_pct: null },
    { group: "Bottom", count: 1, symbols: ["2"], avg_return_pct: 1.0, avg_sharpe: 0.2, avg_drawdown_pct: 20 },
  ],
  top_vs_bottom_spread_pct: 3.0,
  notice: "研究辅助",
};

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("U10 factor lab panel", () => {
  it("applies presets, toggles filters, renders scorecard + validation and exports CSV", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.includes("/factors/export.csv")) {
        return new Response("\ufeffrank,symbol,total_score\n1,600000,1.25\n", { status: 200 });
      }
      if (url.includes("/factors/validate") && init?.method === "POST") return jsonResponse(validation);
      if (url.includes("/factors/score") && init?.method === "POST") return jsonResponse(scorecard);
      return jsonResponse({});
    });
    vi.stubGlobal("fetch", fetchMock);
    render(<FactorLabPanel />);

    await waitFor(() => expect(screen.getByTestId("factor-lab-table")).toBeInTheDocument());
    expect(screen.getByTestId("factor-validation-card")).toHaveTextContent("3.00%");
    expect(screen.getByTestId("factor-coverage")).toHaveTextContent("因子覆盖率");

    fireEvent.click(screen.getByTestId("factor-preset-momentum"));
    expect(screen.getByTestId("factor-weight-trend_score")).toHaveValue("2");
    fireEvent.change(screen.getByTestId("factor-normalization"), { target: { value: "minmax" } });

    fireEvent.click(screen.getByTestId("factor-filter-min_sharpe"));
    expect(screen.getByTestId("factor-filter-min_sharpe")).toHaveAttribute("aria-pressed", "true");
    await waitFor(() =>
      expect(
        fetchMock.mock.calls.some((c) => String(c[1]?.body ?? "").includes('"min_sharpe":0.5')),
      ).toBe(true),
    );

    fireEvent.change(screen.getByTestId("factor-scheme-name"), { target: { value: "我的方案" } });
    fireEvent.click(screen.getByTestId("factor-scheme-save"));
    expect(screen.getByTestId("factor-scheme-load-我的方案")).toBeInTheDocument();

    fireEvent.click(screen.getByTestId("factor-export-csv"));
    await waitFor(() =>
      expect(screen.getByTestId("factor-lab-notice")).toHaveTextContent("CSV 已导出"),
    );
    expect(
      fetchMock.mock.calls.some((c) => String(c[0]).includes("/factors/export.csv")),
    ).toBe(true);
  });
});


describe("U21 factor Rank IC bars", () => {
  it("renders Rank IC horizontal bars with effective/weak/reversed verdicts", async () => {
    const ic = {
      has_ic: true,
      forward_returns_key: "fwd_return_20d",
      total_symbols: 6,
      factors: [
        { factor: "trend_score", label: "趋势评分", rank_ic: 0.32, ic_abs: 0.32, sample_count: 6, coverage_pct: 100, verdict: "effective" },
        { factor: "sharpe", label: "夏普比率", rank_ic: -0.21, ic_abs: 0.21, sample_count: 6, coverage_pct: 100, verdict: "reversed" },
        { factor: "alpha", label: "年化 Alpha", rank_ic: 0.01, ic_abs: 0.01, sample_count: 6, coverage_pct: 100, verdict: "weak" },
      ],
      notice: "研究辅助",
    };
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("/factors/ic")) return jsonResponse(ic);
      if (url.includes("/factors/validate")) return jsonResponse({ has_validation: false, groups: [] });
      if (url.includes("/factors/score")) return jsonResponse(scorecard);
      return jsonResponse({});
    });
    vi.stubGlobal("fetch", fetchMock);
    render(<FactorLabPanel />);
    await waitFor(() => expect(screen.getByTestId("factor-ic-bars")).toBeInTheDocument());
    expect(screen.getByTestId("factor-ic-bars")).toHaveTextContent("0.32");
    expect(screen.getByTestId("factor-ic-bars")).toHaveTextContent("-0.21");
  });
});
