import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import PortfolioPage from "@/app/portfolio/page";

function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status });
}

const accounts = [{ id: 1, name: "默认账户", currency: "CNY", benchmark_note: null, is_default: true, created_at: "2026-01-01T00:00:00Z" }];
const securities = [
  { security_id: 1, code: "600000", exchange: "SH", name: "测试银行(MOCK)", security_type: "stock", listing_status: "listed", industry: "银行", latest_close: 12, latest_trade_date: "2026-06-30", change_pct: 0, quality_status: "ok", source: "mock" },
];
const positions = {
  data_source: "mock",
  cost_basis_method: "weighted_average",
  fee_inclusive_cost: true,
  cost_basis_note: "加权平均成本法",
  valuation_note: "Mock Data 估值",
  summary: {
    total_market_value: 1200,
    total_cost: 1005,
    realized_pnl: 20,
    unrealized_pnl: 195,
    cash_flow: -1005,
    dividends: 0,
    fees: 5,
    position_count: 1,
    transaction_count: 1,
    active_transaction_count: 1,
  },
  positions: [
    {
      security_id: 1, code: "600000", exchange: "SH", name: "测试银行(MOCK)", industry: "银行",
      quantity: 100, avg_cost: 10.05, total_cost: 1005, latest_close: 12, latest_trade_date: "2026-06-30",
      market_value: 1200, unrealized_pnl: 195, unrealized_pnl_pct: 19.4, realized_pnl: 0,
      cash_flow: -1005, dividends: 0, fees: 5, quality_status: "ok",
    },
  ],
};
const transactions = {
  items: [
    {
      id: 7, account_id: 1, security_id: 1, tx_type: "BUY", quantity: 100, price: 10, fee: 5,
      tax: 0, other_fee: 0, business_time: "2026-01-10T09:30:00Z", captured_at: "2026-01-10T09:30:00Z",
      idempotency_key: "k1", reverses_tx_id: null, note: "建仓", reason: null, is_reversed: false,
    },
  ],
  total: 1, limit: 100, offset: 0,
};

const attribution = {
  data_source: "mock",
  cost_basis_method: "weighted_average",
  attribution_note: "收益归因说明",
  valuation_note: "Mock Data 估值",
  realized_pnl: 20,
  unrealized_pnl: 195,
  total_fees: 5,
  dividends: 10,
  cash_flow: -1005,
  total_market_value: 1200,
  total_cost: 1005,
  board_weights: [
    { board_type: "MAIN", market_value: 1200, weight_pct: 100, position_count: 1 },
  ],
  industry_weights: [
    { industry: "银行", market_value: 1200, weight_pct: 100, position_count: 1 },
  ],
  benchmark_comparison: {
    benchmark_security_id: 2,
    benchmark_code: "000001",
    benchmark_name: "上证指数(MOCK)",
    start_date: "2026-01-10",
    end_date: "2026-06-30",
    invested_cost: 1005,
    portfolio_total_return_pct: 19.4,
    benchmark_total_return_pct: 8.5,
    excess_return_pct: 10.9,
    portfolio_max_drawdown_pct: 6.2,
    benchmark_max_drawdown_pct: 12.1,
    note: "基准对比说明",
  },
  top_gainers: [
    {
      security_id: 1, code: "600000", name: "测试银行(MOCK)", board_type: "MAIN", quantity: 100,
      market_value: 1200, total_cost: 1005, unrealized_pnl: 195, realized_pnl: 0, fees: 5, contribution: 190,
      dividends: 0, industry: "银行",
    },
  ],
  top_losers: [],
  items: [
    {
      security_id: 1, code: "600000", name: "测试银行(MOCK)", board_type: "MAIN", quantity: 100,
      market_value: 1200, total_cost: 1005, unrealized_pnl: 195, realized_pnl: 0, fees: 5, contribution: 190,
      dividends: 0, industry: "银行",
    },
  ],
};

const portfolioAccounts = {
  data_source: "mock",
  note: "账户汇总说明",
  count: 1,
  total_net_value: 195,
  accounts: [
    {
      id: 1,
      name: "默认账户",
      broker_label: "华泰证券",
      currency: "CNY",
      is_default: true,
      note: null,
      ledger_account_id: 1,
      position_count: 1,
      transaction_count: 1,
      total_market_value: 1200,
      cash: -1005,
      net_value: 195,
      total_return: 215,
      total_return_pct: 21.39,
      position_ratio_pct: 543.36,
      valuation_complete: true,
    },
  ],
};

const portfolioSummary = {
  data_source: "mock",
  cost_basis_method: "weighted_average",
  note: "账户汇总说明",
  scope: "ALL",
  account_id: null,
  account_count: 1,
  position_count: 1,
  transaction_count: 1,
  active_transaction_count: 1,
  total_market_value: 1200,
  total_cost: 1005,
  cash: -1005,
  net_value: 195,
  realized_pnl: 20,
  unrealized_pnl: 195,
  dividends: 10,
  fees: 5,
  total_return: 225,
  total_return_pct: 22.39,
  position_ratio_pct: 543.36,
  valuation_complete: true,
  accounts: portfolioAccounts.accounts,
};

function stubFetch(reverseSpy: ReturnType<typeof vi.fn>, createAccountSpy?: ReturnType<typeof vi.fn>) {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init?: RequestInit) => {
      if (url.includes("/api/v1/portfolio/accounts") && init?.method === "POST") {
        createAccountSpy?.(url, init);
        return jsonResponse({ ...portfolioAccounts.accounts[0], id: 2, name: "华泰主账户" }, 201);
      }
      if (url.includes("/api/v1/portfolio/accounts")) return jsonResponse(portfolioAccounts);
      if (url.includes("/api/v1/portfolio/summary")) return jsonResponse(portfolioSummary);
      if (url.includes("/api/v1/accounts")) return jsonResponse(accounts);
      if (url.includes("/api/v1/securities?")) return jsonResponse({ items: securities, total: 1, limit: 200, offset: 0 });
      if (url.includes("/api/v1/portfolio/positions")) return jsonResponse(positions);
      if (url.includes("/api/v1/portfolio/attribution")) return jsonResponse(attribution);
      if (url.includes("/api/v1/portfolio/journal-stats")) return jsonResponse(journalStats);
      if (url.includes("/api/v1/portfolio/trade-review")) {
        return jsonResponse({
          data_source: "mock", cost_basis_method: "fifo", account_id: null,
          closed_trade_count: 2, realized_pnl: 120, win_rate_pct: 50,
          avg_holding_days: 5, max_consecutive_wins: 1, max_consecutive_losses: 1,
          avg_win: 150, avg_loss: -30, profit_loss_ratio: 5, max_win: 150, max_loss: -30,
          monthly: [{ month: "2026-01", trade_count: 2, win_count: 1, loss_count: 1, win_rate_pct: 50, net_pnl: 120, avg_pnl: 60, avg_win: 150, avg_loss: -30, profit_loss_ratio: 5, max_win: 150, max_loss: -30, avg_holding_days: 5 }],
          holding_buckets: [{ label: "1~3天", min_days: 1, max_days: 3, trade_count: 2, win_count: 1, loss_count: 1, win_rate_pct: 50, net_pnl: 120, avg_pnl: 60, avg_win: 150, avg_loss: -30, profit_loss_ratio: 5, max_win: 150, max_loss: -30, avg_holding_days: 2 }],
          note: "仅个人复盘统计，不构成投资建议。",
        });
      }
      if (url.includes("/api/v1/portfolio/risk-report")) return jsonResponse(riskReport);
      if (url.includes("/api/v1/portfolio/reconciliation-report")) return jsonResponse(reconciliation);
      if (url.includes("/reverse")) {
        reverseSpy(url);
        return jsonResponse({ ...transactions.items[0], id: 8, tx_type: "REVERSAL", reverses_tx_id: 7 }, 201);
      }
      if (url.includes("/api/v1/ledger/transactions") && (!init?.method || init.method === "GET")) {
        return jsonResponse(transactions);
      }
      return jsonResponse({});
    }),
  );
}

const riskReport = {
  data_source: "mock",
  note: "风险体检说明",
  as_of: "2026-06-30",
  position_count: 3,
  total_market_value: 1000,
  total_cost: 900,
  cash: 10,
  cash_share_pct: 0.99,
  invested_share_pct: 99.01,
  cr1_pct: 60,
  cr3_pct: 100,
  cr5_pct: 100,
  hhi: 0.46,
  top_positions: [
    {
      security_id: 1,
      code: "600000",
      name: "测试银行(MOCK)",
      board_type: "MAIN",
      industry: "银行",
      is_st: false,
      quantity: 100,
      total_cost: 500,
      market_value: 600,
      weight_pct: 60,
    },
  ],
  monthly_returns: [
    { year: 2026, month: 1, return_pct: 10, start_equity: 1000, end_equity: 1100 },
    { year: 2026, month: 2, return_pct: -5, start_equity: 1100, end_equity: 1045 },
  ],
  drawdown: {
    current_drawdown_pct: 5,
    max_drawdown_pct: 20,
    max_drawdown_start: "2026-01-20",
    max_drawdown_trough: "2026-02-10",
    recovery_days: 0,
    recovered: false,
  },
  hints: [
    { code: "single_position_concentration", level: "warning", message: "单一持仓占比 60.00% 超过阈值 35%" },
    { code: "cash_low", level: "warning", message: "现金占比 0.99% 低于阈值 5%" },
  ],
};

const reconciliation = {
  data_source: "mock",
  cost_basis_method: "weighted_average",
  note: "账本对账说明",
  as_of: "2026-06-30",
  period_start: "2026-01-10",
  period_end: "2026-06-30",
  cash: -383,
  total_market_value: 550,
  total_cost: 502.5,
  realized_pnl: 94.5,
  unrealized_pnl: 47.5,
  dividends: 25,
  fees: 8,
  invested_cost: 1005,
  left_side: 167,
  right_side: 167,
  difference: 0,
  tolerance: 0.01,
  is_balanced: true,
  unvalued_positions: [],
  positions: [
    {
      security_id: 1,
      code: "600000",
      name: "测试银行(MOCK)",
      quantity: 50,
      avg_cost: 10.05,
      total_cost: 502.5,
      latest_close: 11,
      market_value: 550,
      unrealized_pnl: 47.5,
    },
  ],
  transaction_count: 3,
  active_transaction_count: 3,
};

const journalStats = {
  data_source: "mock",
  cost_basis_method: "fifo",
  range: "ALL",
  range_label: "全部",
  note: "交易日志统计说明",
  closed_trade_count: 2,
  winning_trades: 1,
  losing_trades: 1,
  win_rate_pct: 50,
  avg_win: 500,
  avg_loss: -250,
  profit_loss_ratio: 2,
  avg_holding_days: 10,
  max_win: 500,
  max_loss: -250,
  realized_pnl: 250,
  total_fees: 10,
  dividends: 0,
  invested_cost: 3005,
  buy_turnover: 3000,
  sell_turnover: 1500,
  turnover_ratio: 1.5,
  fee_ratio_pct: 0.33,
  open_position_count: 1,
  trades: [
    {
      security_id: 1,
      code: "600000",
      name: "测试银行(MOCK)",
      open_time: "2026-01-10T09:30:00Z",
      close_time: "2026-01-20T09:30:00Z",
      quantity: 100,
      entry_price: 10.05,
      exit_price: 15,
      pnl: 495,
      fees: 5,
      holding_days: 10,
      return_pct: 49.25,
    },
  ],
};

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("PortfolioPage", () => {
  it("renders derived summary, positions, ledger and no delete button", async () => {
    stubFetch(vi.fn());
    render(<PortfolioPage />);
    await waitFor(() => expect(screen.getByTestId("portfolio-summary")).toBeInTheDocument());
    expect(screen.getAllByText("Mock Data 估值").length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText("1,200.00").length).toBeGreaterThanOrEqual(2);
    expect(screen.getAllByText("测试银行(MOCK)").length).toBeGreaterThanOrEqual(1);
    expect(screen.getByTestId("ledger-form")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "删除" })).toBeNull();
    expect(screen.getByRole("button", { name: "冲正" })).toBeInTheDocument();
  });

  it("renders the account switcher with ALL aggregate and per-account summary", async () => {
    stubFetch(vi.fn());
    render(<PortfolioPage />);
    await waitFor(() => expect(screen.getByTestId("account-tab-1")).toBeInTheDocument());
    expect(screen.getByTestId("account-switcher")).toBeInTheDocument();
    expect(screen.getByTestId("account-tab-ALL")).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByTestId("account-tab-1")).toBeInTheDocument();
    expect(screen.getByTestId("portfolio-accounts-overview")).toBeInTheDocument();
    expect(screen.getByTestId("account-row-1")).toHaveTextContent("默认账户");
    expect(screen.getByTestId("account-row-1")).toHaveTextContent("华泰证券");
    expect(screen.getByTestId("portfolio-summary")).toHaveTextContent("总资产 (全部账户·1)");
    expect(screen.getByTestId("portfolio-summary")).toHaveTextContent("195.00");
    expect(screen.getByTestId("portfolio-summary")).toHaveTextContent("+225.00 (+22.39%)");
    fireEvent.click(screen.getByTestId("account-tab-1"));
    await waitFor(() => expect(screen.getByTestId("account-tab-1")).toHaveAttribute("aria-pressed", "true"));
    await waitFor(() => expect(screen.getByTestId("account-active-meta")).toBeInTheDocument());
  });

  it("opens the new account modal and submits a create request", async () => {
    const createSpy = vi.fn();
    stubFetch(vi.fn(), createSpy);
    render(<PortfolioPage />);
    await waitFor(() => expect(screen.getByTestId("account-new")).toBeInTheDocument());
    fireEvent.click(screen.getByTestId("account-new"));
    expect(screen.getByTestId("account-modal")).toBeInTheDocument();
    fireEvent.click(screen.getByTestId("account-modal-submit"));
    expect(screen.getByTestId("account-modal-error")).toHaveTextContent("请填写账户名称");
    fireEvent.change(screen.getByLabelText("账户名称"), { target: { value: "华泰主账户" } });
    fireEvent.change(screen.getByLabelText("券商标签"), { target: { value: "华泰证券" } });
    fireEvent.click(screen.getByTestId("account-modal-submit"));
    await waitFor(() => expect(createSpy).toHaveBeenCalledTimes(1));
    expect(screen.queryByTestId("account-modal")).toBeNull();
  });

  it("requires confirmation before reversal", async () => {
    const reverseSpy = vi.fn();
    stubFetch(reverseSpy);
    const confirmSpy = vi.spyOn(window, "confirm").mockReturnValue(false);
    render(<PortfolioPage />);
    await waitFor(() => expect(screen.getByRole("button", { name: "冲正" })).toBeInTheDocument());
    screen.getByRole("button", { name: "冲正" }).click();
    expect(confirmSpy).toHaveBeenCalled();
    expect(reverseSpy).not.toHaveBeenCalled();
  });

  it("renders attribution card and board weight chart", async () => {
    stubFetch(vi.fn());
    render(<PortfolioPage />);
    await waitFor(() => expect(screen.getByTestId("attribution-card")).toBeInTheDocument());
    expect(screen.getByTestId("board-weight-chart")).toBeInTheDocument();
    expect(screen.getByTestId("industry-weight-chart")).toBeInTheDocument();
    expect(screen.getByTestId("benchmark-compare-card")).toBeInTheDocument();
    expect(screen.getByTestId("bench-excess-return")).toHaveTextContent("+10.90%");
    expect(screen.getByTestId("attr-realized")).toBeInTheDocument();
    expect(screen.getByTestId("attr-unrealized")).toBeInTheDocument();
    expect(screen.getByTestId("attr-fees")).toBeInTheDocument();
    expect(screen.getByText("主板")).toBeInTheDocument();
    expect(screen.getByText("银行")).toBeInTheDocument();
    expect(screen.getByTestId("csv-import-panel")).toBeInTheDocument();
  });

  it("renders journal stats card and switches range", async () => {
    stubFetch(vi.fn());
    const { fireEvent } = await import("@testing-library/react");
    render(<PortfolioPage />);
    await waitFor(() => expect(screen.getByTestId("journal-stats-card")).toBeInTheDocument());
    expect(screen.getByTestId("journal-closed-count")).toHaveTextContent("2");
    expect(screen.getByTestId("journal-win-rate")).toHaveTextContent("+50.00%");
    expect(screen.getByTestId("journal-profit-loss-ratio")).toHaveTextContent("2.00");
    expect(screen.getByTestId("journal-trades-table")).toBeInTheDocument();
    expect(screen.getByTestId("journal-export-csv")).toBeInTheDocument();
    const rangeButton = screen.getByTestId("journal-range-3M");
    fireEvent.click(rangeButton);
    await waitFor(() => expect(rangeButton).toHaveAttribute("aria-pressed", "true"));
  });

  it("renders the portfolio risk card with concentration, drawdown and heatmap", async () => {
    stubFetch(vi.fn());
    render(<PortfolioPage />);
    await waitFor(() => expect(screen.getByTestId("portfolio-risk-card")).toBeInTheDocument());
    expect(screen.getByTestId("risk-cr1")).toHaveTextContent("60.00%");
    expect(screen.getByTestId("risk-hhi")).toHaveTextContent("0.4600");
    expect(screen.getByTestId("risk-max-drawdown")).toHaveTextContent("-20.00%");
    expect(screen.getByTestId("risk-hint-single_position_concentration")).toBeInTheDocument();
    expect(screen.getByTestId("risk-hint-cash_low")).toBeInTheDocument();
    expect(screen.getByTestId("monthly-return-heatmap")).toBeInTheDocument();
    expect(screen.getByTestId("heatmap-cell-2026-1")).toBeInTheDocument();
    expect(screen.getByTestId("heatmap-cell-2026-2")).toBeInTheDocument();
  });

  it("renders the reconciliation card with balance badge and expandable details", async () => {
    stubFetch(vi.fn());
    render(<PortfolioPage />);
    await waitFor(() => expect(screen.getByTestId("reconciliation-card")).toBeInTheDocument());
    expect(screen.getByTestId("recon-badge")).toHaveTextContent("已平账");
    expect(screen.getByTestId("recon-left")).toHaveTextContent("167.00");
    expect(screen.getByTestId("recon-right")).toHaveTextContent("167.00");
    expect(screen.getByTestId("recon-tx-count")).toHaveTextContent("3");
    expect(screen.getByTestId("recon-export-csv")).toBeInTheDocument();
    expect(screen.getByTestId("recon-export-json")).toBeInTheDocument();
    expect(screen.queryByTestId("recon-positions")).toBeNull();
    fireEvent.click(screen.getByTestId("recon-toggle"));
    expect(screen.getByTestId("recon-positions")).toBeInTheDocument();
    expect(screen.getByTestId("recon-pos-1")).toHaveTextContent("600000");
  });

  it("switches to the trade-review tab with monthly bars and buckets", async () => {
    stubFetch(vi.fn());
    render(<PortfolioPage />);
    await waitFor(() => expect(screen.getByTestId("portfolio-tab-review")).toBeInTheDocument());
    fireEvent.click(screen.getByTestId("portfolio-tab-review"));
    await waitFor(() => expect(screen.getByTestId("trade-review-panel")).toBeInTheDocument());
    expect(screen.getByTestId("review-max-win-streak")).toHaveTextContent("1 笔");
    expect(screen.getByTestId("trade-review-bar-2026-01")).toBeInTheDocument();
    expect(screen.getByTestId("review-bucket-1~3天")).toBeInTheDocument();
  });
});
