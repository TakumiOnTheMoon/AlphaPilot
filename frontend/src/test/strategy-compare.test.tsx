import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import StrategyComparePanel from "@/components/StrategyComparePanel";

function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status });
}

const securities = [
  {
    security_id: 1,
    code: "600000",
    name: "浦发银行",
    exchange: "SH",
    security_type: "stock",
    listing_status: "listed",
    industry: "银行",
    latest_close: 10.0,
    latest_trade_date: "2026-06-30",
    change_pct: 0.5,
    quality_status: "ok",
    source: "mock",
  },
  {
    security_id: 2,
    code: "000001",
    name: "上证指数",
    exchange: "SH",
    security_type: "index",
    listing_status: "listed",
    industry: "指数",
    latest_close: 3100.0,
    latest_trade_date: "2026-06-30",
    change_pct: 0.2,
    quality_status: "ok",
    source: "mock",
  },
];

const metrics = (over: Record<string, number>) => ({
  total_return_pct: 1,
  annualized_return_pct: 1,
  max_drawdown_pct: 5,
  sharpe_ratio: 0.5,
  calmar_ratio: 0.2,
  risk_free_rate: 0.02,
  trade_count: 4,
  win_rate_pct: 50,
  final_cash: 100000,
  bar_count: 130,
  skipped_quality_bars: 0,
  blocked_count: 0,
  blocked_by_reason: {},
  start_date: "2026-01-01",
  end_date: "2026-06-30",
  ...over,
});

const compareResponse = {
  security_id: 1,
  code: "600000",
  name: "浦发银行",
  execution_model: "stateless_target_weight",
  best_sharpe: "MA_CROSS",
  lowest_drawdown: "MOMENTUM",
  risk_free_rate: 0.02,
  notice: "研究辅助，不构成投资建议",
  rows: [
    {
      strategy: "MA_CROSS",
      label: "双均线交叉",
      params: { fast_window: 3, slow_window: 15 },
      execution_model: "stateless_target_weight",
      caveat: "双均线交叉：无状态目标仓位。",
      metrics: metrics({ sharpe_ratio: 1.5, max_drawdown_pct: 8, total_return_pct: 10 }),
      equity_curve: [],
      trades: [],
    },
    {
      strategy: "MOMENTUM",
      label: "N 日动量突破",
      params: { lookback_window: 5, threshold_pct: 1 },
      execution_model: "stateless_target_weight",
      caveat: "N 日动量突破：无状态目标仓位。",
      metrics: metrics({ sharpe_ratio: 0.8, max_drawdown_pct: 3, total_return_pct: 5 }),
      equity_curve: [],
      trades: [],
    },
    {
      strategy: "turtle_breakout",
      label: "海龟唐奇安通道突破",
      params: { entry_window: 10, exit_window: 5 },
      execution_model: "stateless_target_weight",
      caveat: "海龟通道突破：无状态近似持仓。",
      metrics: metrics({ sharpe_ratio: 0.6, max_drawdown_pct: 6, total_return_pct: 4 }),
      equity_curve: [],
      trades: [],
    },
    {
      strategy: "rsi_reversion",
      label: "RSI 超买超卖",
      params: { rsi_window: 6, oversold: 20, overbought: 60 },
      execution_model: "stateless_target_weight",
      caveat: "RSI 超买超卖：无状态近似。",
      metrics: metrics({ sharpe_ratio: 0.4, max_drawdown_pct: 7, total_return_pct: 2 }),
      equity_curve: [],
      trades: [],
    },
  ],
};

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("Phase X StrategyComparePanel", () => {
  it("runs comparison, highlights best sharpe/lowest drawdown and sorts", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = String(input);
        if (url.includes("/backtest/compare-strategies") && init?.method === "POST") {
          return jsonResponse(compareResponse);
        }
        return jsonResponse({});
      }),
    );
    render(<StrategyComparePanel securities={securities} />);
    fireEvent.click(screen.getByTestId("compare-strategies-run"));
    await waitFor(() => expect(screen.getByTestId("compare-table")).toBeInTheDocument());

    // Default sort by sharpe desc: MA_CROSS first.
    const rows = screen.getAllByTestId(/compare-row-/);
    expect(rows[0]).toHaveTextContent("MA_CROSS");
    // Best sharpe & lowest drawdown highlighted with ★.
    expect(screen.getByTestId("compare-row-MA_CROSS")).toHaveTextContent("★");
    expect(screen.getByTestId("compare-row-MOMENTUM")).toHaveTextContent("★");

    // Sort by total_return ascending after two clicks.
    fireEvent.click(screen.getByTestId("compare-sort-total_return_pct"));
    fireEvent.click(screen.getByTestId("compare-sort-total_return_pct"));
    const rows2 = screen.getAllByTestId(/compare-row-/);
    expect(rows2[0]).toHaveTextContent("rsi_reversion");
  });

  it("shows stateless-approx caveat badge and expands detail", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = String(input);
        if (url.includes("/backtest/compare-strategies") && init?.method === "POST") {
          return jsonResponse(compareResponse);
        }
        return jsonResponse({});
      }),
    );
    render(<StrategyComparePanel securities={securities} />);
    fireEvent.click(screen.getByTestId("compare-strategies-run"));
    await waitFor(() => expect(screen.getByTestId("compare-table")).toBeInTheDocument());
    expect(screen.getByTestId("caveat-badge-turtle_breakout")).toBeInTheDocument();
    fireEvent.click(screen.getByTestId("caveat-badge-turtle_breakout"));
    expect(screen.getByTestId("caveat-detail")).toHaveTextContent("无状态近似持仓");
  });

  it("supports stateful_event mode, best badge and one-click strategy prefill", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      if (String(input).includes("/backtest/compare-strategies") && init?.method === "POST") {
        return jsonResponse({
          ...compareResponse,
          best_sharpe_strategy: "MA_CROSS",
          lowest_drawdown_strategy: "MOMENTUM",
          execution_model: "stateful_event",
        });
      }
      return jsonResponse({});
    });
    vi.stubGlobal("fetch", fetchMock);
    const onPickStrategy = vi.fn();
    render(<StrategyComparePanel securities={securities} onPickStrategy={onPickStrategy} />);
    fireEvent.change(screen.getByTestId("compare-execution-mode"), {
      target: { value: "stateful_event" },
    });
    fireEvent.click(screen.getByTestId("compare-strategies-run"));
    await waitFor(() => expect(screen.getByTestId("compare-table")).toBeInTheDocument());
    expect(screen.getByTestId("compare-best-badge")).toHaveTextContent("MA_CROSS");
    expect(
      fetchMock.mock.calls.some((c) =>
        String(c[1]?.body ?? "").includes('"execution_mode":"stateful_event"'),
      ),
    ).toBe(true);

    fireEvent.click(screen.getByTestId("compare-pick-rsi_reversion"));
    expect(onPickStrategy).toHaveBeenCalledWith("rsi_reversion", 1);
    expect(screen.getByTestId("compare-picked-notice")).toHaveTextContent("rsi_reversion");
  });
});
