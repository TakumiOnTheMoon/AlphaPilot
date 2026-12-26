import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import BacktestPage from "@/app/backtest/page";

function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status });
}

const run = {
  id: 1,
  strategy_name: "MA_CROSS",
  params: { fast_window: 5, slow_window: 20 },
  security_id: 1,
  code: "600000",
  name: "浦发银行(MOCK)",
  start_date: "2026-01-01",
  end_date: "2026-06-30",
  initial_cash: 100000,
  fee_rate: 0.0003,
  slippage_bps: 5,
  metrics: {
    total_return_pct: 4.2,
    annualized_return_pct: 8.4,
    max_drawdown_pct: 1.5,
    sharpe_ratio: 1.25,
    calmar_ratio: 2.8,
    risk_free_rate: 0.02,
    trade_count: 1,
    win_rate_pct: 100,
    final_cash: 104200,
    bar_count: 2,
    skipped_quality_bars: 0,
    start_date: "2026-01-01",
    end_date: "2026-06-30",
  },
  equity_curve: [
    { date: "2026-01-01", equity: 100000, cash: 100000, position: 0, close: 10 },
    { date: "2026-01-02", equity: 104200, cash: 0, position: 10000, close: 10.42 },
  ],
  trades: [
    {
      side: "BUY", signal_date: "2026-01-01", fill_date: "2026-01-02", fill_price: 10.05,
      quantity: 10000, gross: 100500, fee: 35.15, slippage_cost: 50, cash_after: -535.15, realized_pnl: null,
      commission: 30.15, stamp_tax: 0, transfer_fee: 5,
    },
  ],
  market_rules: { enable_t_plus_one: true, enable_price_limits: true, limit_up_pct: 10, limit_down_pct: 10 },
  fee_model: { commission_rate: 0.0003, min_commission: 5, stamp_tax_rate: 0.0005, transfer_fee_rate: 0.00001, slippage_bps: 5 },
  benchmark_security_id: 16,
  benchmark_metrics: { security_id: 16, total_return_pct: 2.1, excess_return_pct: 2.1 },
  benchmark_curve: [
    { date: "2026-01-01", equity: 100000, cash: 0, position: 10000, close: 3100 },
    { date: "2026-01-02", equity: 102100, cash: 0, position: 10000, close: 3165 },
  ],
  split_config: { split_date: "2026-01-02" },
  in_sample_metrics: { total_return_pct: 1.0, sharpe_ratio: 0.8, calmar_ratio: 1.2, max_drawdown_pct: 0.5, win_rate_pct: 100, trade_count: 1 },
  oos_metrics: { total_return_pct: 3.2, sharpe_ratio: 1.1, calmar_ratio: 2.1, max_drawdown_pct: 1.0, win_rate_pct: 100, trade_count: 1 },
  blocked_signals: [
    { reason: "LIMIT_UP_BLOCKED", side: "BUY", signal_date: "2026-01-01", fill_date: "2026-01-02", detail: "开盘触及涨停" },
  ],
  data_source: "mock",
  analytics: {
    return_distribution: {
      mean_pct: 0.2,
      median_pct: 0.1,
      skewness: -0.1,
      var_95_pct: -0.8,
      std_pct: 0.7,
      sample_size: 2,
      histogram: [
        { lower_pct: -1, upper_pct: 0, count: 1 },
        { lower_pct: 0, upper_pct: 1, count: 1 },
      ],
    },
    rolling: [],
    rolling_window: 60,
    top_drawdowns: [
      {
        depth_pct: 1.5,
        start_date: "2026-01-01",
        trough_date: "2026-01-01",
        recovery_date: "2026-01-02",
        recovery_days: 1,
        recovered: true,
      },
    ],
  },
  notice: "历史模拟，不构成投资建议",
  captured_at: "2026-06-30T10:00:00Z",
};

function stubFetch() {
  const createSpy = vi.fn(async () => jsonResponse(run, 201));
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init?: RequestInit) => {
      if (url.includes("/api/v1/backtest/strategies")) {
        return jsonResponse([
          { name: "MA_CROSS", description: "双均线", parameters: { fast_window: { type: "integer", minimum: 2, maximum: 60, default: 5 }, slow_window: { type: "integer", minimum: 3, maximum: 200, default: 20 } } },
          { name: "MOMENTUM", description: "动量", parameters: { lookback_window: { type: "integer", minimum: 2, maximum: 120, default: 10 }, threshold_pct: { type: "number", minimum: 0.1, maximum: 100, default: 2 } } },
        ]);
      }
      if (url.includes("/api/v1/backtest/grid-search")) {
        const payload = init?.body ? (JSON.parse(String(init.body)) as Record<string, unknown>) : {};
        return jsonResponse({
          strategy: "MA_CROSS",
          total_combinations: 4,
          evaluated: 3,
          skipped_invalid: 1,
          max_combinations: 25,
          sort_by: typeof payload.sort_by === "string" ? payload.sort_by : "in_sample_total_return",
          risk_free_rate: 0.02,
          split_config: { split_date: "2026-03-01" },
          market_rules: { board_type: "MAIN", limit_up_pct: 10, limit_down_pct: 10 },
          fee_model: {},
          rows: [
            {
              rank: 1,
              params: { fast_window: 3, slow_window: 20 },
              in_sample_metrics: { total_return_pct: 12.5, sharpe_ratio: 1.42, calmar_ratio: 2.1, max_drawdown_pct: 2.0 },
              oos_metrics: { total_return_pct: 6.25, sharpe_ratio: 0.9, calmar_ratio: 1.1, max_drawdown_pct: 3.0 },
              oos_degradation: 6.25,
            },
            {
              rank: 2,
              params: { fast_window: 5, slow_window: 20 },
              in_sample_metrics: { total_return_pct: 4.2, sharpe_ratio: 0.7, calmar_ratio: 1.3, max_drawdown_pct: 1.0 },
              oos_metrics: { total_return_pct: 10.0, sharpe_ratio: 1.5, calmar_ratio: 2.4, max_drawdown_pct: 1.5 },
              oos_degradation: -5.8,
            },
          ],
          notice: "历史模拟，不构成投资建议",
          persisted_run_ids: [],
        });
      }
      if (url.includes("/api/v1/backtest/runs") && init?.method === "POST") return createSpy();
      if (url.includes("/api/v1/backtest/runs")) return jsonResponse([run]);
      if (url.includes("/api/v1/backtest/presets") && init?.method === "POST") {
        const payload = init?.body ? (JSON.parse(String(init.body)) as Record<string, unknown>) : {};
        return jsonResponse(
          {
            id: 9,
            name: String(payload.name ?? "新预设"),
            mode: String(payload.mode ?? "single"),
            strategy_type: String(payload.strategy_type ?? "MA_CROSS"),
            params_json: (payload.params_json as Record<string, number>) ?? { fast_window: 5, slow_window: 20 },
            symbols_json: (payload.symbols_json as number[]) ?? [1],
            created_at: "2026-07-01T00:00:00Z",
          },
          201,
        );
      }
      if (url.includes("/api/v1/backtest/presets") && init?.method === "DELETE") {
        return jsonResponse({ deleted: true, id: 9 });
      }
      if (url.includes("/api/v1/backtest/presets")) {
        return jsonResponse([
          {
            id: 9,
            name: "MA20 默认",
            mode: "single",
            strategy_type: "MA_CROSS",
            params_json: { fast_window: 8, slow_window: 30 },
            symbols_json: [1],
            created_at: "2026-07-01T00:00:00Z",
          },
        ]);
      }
      if (url.includes("/api/v1/securities")) {
        return jsonResponse({ items: [{ security_id: 1, code: "600000", name: "浦发银行(MOCK)", exchange: "SH", security_type: "stock", listing_status: "listed", industry: "银行", latest_close: 10, latest_trade_date: "2026-06-30", change_pct: 0, quality_status: "ok", source: "mock" }], total: 1, limit: 200, offset: 0 });
      }
      if (url.includes("/api/v1/data-health")) {
        return jsonResponse({ mock_data: true, active_provider_mode: "mock", provider: { name: "mock", healthy: true, message: "mock", is_mock: true }, job_runs: [], quality_alert_count: 0, conflict_count: 0, latest_disclosed_at: null });
      }
      return jsonResponse({});
    }),
  );
  return createSpy;
}

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("BacktestPage", () => {
  it("runs backtest and renders metrics, SVG equity curve and trades", async () => {
    const createSpy = stubFetch();
    render(<BacktestPage />);
    await waitFor(() => expect(screen.getByTestId("backtest-form")).toBeInTheDocument());
    expect(screen.getByText("Simulation / Mock 离线数据")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "执行回测" }));
    await waitFor(() => expect(screen.getByTestId("backtest-result")).toBeInTheDocument());
    expect(createSpy).toHaveBeenCalled();
    expect(screen.getAllByText("+4.20%").length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText("-1.50%").length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText("夏普比率")).toBeInTheDocument();
    expect(screen.getByText("卡玛比率")).toBeInTheDocument();
    expect(screen.getByText("1.25")).toBeInTheDocument();
    expect(screen.getByText("2.80")).toBeInTheDocument();
    expect(screen.getByRole("img", { name: "回测净值曲线" })).toBeInTheDocument();
    expect(screen.getByText("基准净值")).toBeInTheDocument();
    expect(screen.getByText("超额收益(相对基准)")).toBeInTheDocument();
    expect(screen.getByTestId("is-oos-comparison")).toHaveTextContent("样本内 (IS)");
    expect(screen.getByTestId("is-oos-comparison")).toHaveTextContent("样本外 (OOS)");
    expect(screen.getByTestId("blocked-signals")).toHaveTextContent("LIMIT_UP_BLOCKED");
    expect(screen.getByTestId("single-analytics")).toBeInTheDocument();
    expect(screen.getByTestId("single-return-distribution")).toBeInTheDocument();
    expect(screen.getByTestId("single-top-drawdowns")).toBeInTheDocument();
    expect(screen.getByTestId("single-rolling-summary")).toHaveTextContent("数据不足");
    expect(screen.getByText(/30.15 \/ 0.00 \/ 5.00/)).toBeInTheDocument();
    expect(screen.getByText("BUY")).toBeInTheDocument();
    expect(screen.getAllByText(/历史模拟，不构成投资建议/).length).toBeGreaterThanOrEqual(1);
  });

  it("runs parameter grid search, renders IS/OOS comparison and backfills params", async () => {
    stubFetch();
    render(<BacktestPage />);
    await waitFor(() => expect(screen.getByTestId("backtest-grid")).toBeInTheDocument());

    // Grid requires the shared split date.
    fireEvent.click(screen.getByRole("button", { name: "运行网格扫描" }));
    await waitFor(() =>
      expect(screen.getByText("网格扫描必须填写样本外切分日期")).toBeInTheDocument(),
    );

    fireEvent.change(screen.getByLabelText("网格样本外切分日期"), {
      target: { value: "2026-03-01" },
    });
    fireEvent.click(screen.getByRole("button", { name: "运行网格扫描" }));
    await waitFor(() => expect(screen.getByTestId("grid-result")).toBeInTheDocument());
    expect(screen.getByTestId("grid-notice")).toHaveTextContent("按 in_sample_total_return 排序");
    expect(screen.getByText("fast_window=3, slow_window=20")).toBeInTheDocument();
    expect(screen.getByText("+12.50%")).toBeInTheDocument();
    expect(screen.getByText("-5.80%")).toBeInTheDocument(); // oos_degradation of rank 2

    // Phase L: IS-only sort selector and dual IS/OOS heatmap.
    fireEvent.change(screen.getByLabelText("排序依据（仅样本内）"), {
      target: { value: "in_sample_sharpe" },
    });
    fireEvent.click(screen.getByRole("button", { name: "运行网格扫描" }));
    await waitFor(() =>
      expect(screen.getByTestId("grid-notice")).toHaveTextContent("按 in_sample_sharpe 排序"),
    );
    expect(screen.getByTestId("grid-heatmap")).toBeInTheDocument();
    expect(screen.getByText("样本内 (IS) 总收益")).toBeInTheDocument();
    expect(screen.getByText("样本外 (OOS) 总收益")).toBeInTheDocument();

    // Backfill the rank-1 parameters into the main backtest form.
    fireEvent.click(screen.getAllByRole("button", { name: "回填参数" })[0]);
    expect(screen.getByLabelText("快线窗口")).toHaveValue("3");
    expect(screen.getByLabelText("慢线窗口")).toHaveValue("20");
    expect(screen.getByTestId("backtest-notice")).toHaveTextContent("回填");
  });

  it("switches to the multi-security portfolio tab", async () => {
    stubFetch();
    render(<BacktestPage />);
    await waitFor(() => expect(screen.getByTestId("tab-portfolio")).toBeInTheDocument());
    fireEvent.click(screen.getByTestId("tab-portfolio"));
    expect(screen.getByTestId("portfolio-backtest-panel")).toBeInTheDocument();
    expect(screen.queryByTestId("backtest-form")).toBeNull();
    fireEvent.click(screen.getByTestId("tab-single"));
    expect(screen.getByTestId("backtest-form")).toBeInTheDocument();
  });

  it("saves and loads strategy presets", async () => {
    stubFetch();
    render(<BacktestPage />);
    await waitFor(() => expect(screen.getByTestId("preset-panel")).toBeInTheDocument());
    // presets list loaded into the select
    expect(screen.getByTestId("preset-select")).toHaveTextContent("MA20 默认");
    // save current params
    fireEvent.change(screen.getByTestId("preset-name"), { target: { value: "我的预设" } });
    fireEvent.click(screen.getByTestId("preset-save"));
    await waitFor(() => expect(screen.getByTestId("preset-notice")).toHaveTextContent("预设已保存"));
    // load preset #9 with fast=8 slow=30
    fireEvent.change(screen.getByTestId("preset-select"), { target: { value: "9" } });
    fireEvent.click(screen.getByTestId("preset-load"));
    await waitFor(() => expect(screen.getByTestId("preset-notice")).toHaveTextContent("已加载预设"));
    expect(screen.getByLabelText("快线窗口")).toHaveValue("8");
    expect(screen.getByLabelText("慢线窗口")).toHaveValue("30");
  });

  it("prefills portfolio tab and symbols from the screener URL", async () => {
    window.history.pushState({}, "", "/backtest?mode=portfolio&symbols=1,2");
    try {
      stubFetch();
      render(<BacktestPage />);
      await waitFor(() => expect(screen.getByTestId("portfolio-backtest-panel")).toBeInTheDocument());
      await waitFor(() => expect(screen.getByTestId("pf-selected-count")).toHaveTextContent("已选 2/10"));
      expect(screen.getByTestId("tab-portfolio")).toHaveAttribute("aria-selected", "true");
    } finally {
      window.history.pushState({}, "", "/");
    }
  });

  it("prefills the single-symbol form from ?symbol=", async () => {
    window.history.pushState({}, "", "/backtest?symbol=1");
    try {
      stubFetch();
      render(<BacktestPage />);
      await waitFor(() => expect(screen.getByTestId("backtest-form")).toBeInTheDocument());
      expect(screen.getByTestId("tab-single")).toHaveAttribute("aria-selected", "true");
    } finally {
      window.history.pushState({}, "", "/");
    }
  });

  it("builds a structured research-note draft from the backtest result", async () => {
    stubFetch();
    render(<BacktestPage />);
    await waitFor(() => expect(screen.getByTestId("backtest-form")).toBeInTheDocument());
    fireEvent.click(screen.getByRole("button", { name: "执行回测" }));
    await waitFor(() => expect(screen.getByTestId("backtest-result")).toBeInTheDocument());
    fireEvent.click(screen.getByTestId("note-draft-btn"));
    const panel = await screen.findByTestId("note-draft-panel");
    expect(panel).toBeInTheDocument();
    const draft = (screen.getByTestId("note-draft-text") as HTMLTextAreaElement).value;
    expect(draft).toContain("回测笔记 · MA_CROSS · 600000 浦发银行(MOCK)");
    expect(draft).toContain("夏普比率");
    expect(draft).toContain("卡玛比率");
    expect(draft).toContain("最大回撤");
    fireEvent.click(screen.getByTestId("note-draft-close"));
    expect(screen.queryByTestId("note-draft-panel")).toBeNull();
  });

  it("exports Markdown research report and triggers print", async () => {
    stubFetch();
    const fetchMock = vi.mocked(globalThis.fetch);
    const printSpy = vi.fn();
    vi.stubGlobal("print", printSpy);
    render(<BacktestPage />);
    await waitFor(() => expect(screen.getByTestId("backtest-form")).toBeInTheDocument());
    fireEvent.click(screen.getByTestId("export-report-md"));
    await waitFor(() =>
      expect(screen.getByText("研究报告 Markdown 已导出。")).toBeInTheDocument(),
    );
    expect(
      fetchMock.mock.calls.some((c) => String(c[0]).includes("/backtest/report/export.md")),
    ).toBe(true);
    fireEvent.click(screen.getByTestId("print-report"));
    expect(printSpy).toHaveBeenCalled();
  });
});
