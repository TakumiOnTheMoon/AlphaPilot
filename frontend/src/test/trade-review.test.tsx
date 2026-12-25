import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import TradeReviewPanel from "@/components/TradeReviewPanel";

function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status });
}

const review = {
  data_source: "mock",
  cost_basis_method: "fifo",
  account_id: 2,
  closed_trade_count: 3,
  realized_pnl: 170,
  win_rate_pct: 66.67,
  avg_holding_days: 8.0,
  max_consecutive_wins: 2,
  max_consecutive_losses: 1,
  avg_win: 110,
  avg_loss: -50,
  profit_loss_ratio: 2.2,
  max_win: 150,
  max_loss: -50,
  monthly: [
    { month: "2026-01", trade_count: 2, win_count: 2, loss_count: 0, win_rate_pct: 100, net_pnl: 220, avg_pnl: 110, avg_win: 110, avg_loss: 0, profit_loss_ratio: null, max_win: 150, max_loss: 0, avg_holding_days: 5 },
    { month: "2026-02", trade_count: 1, win_count: 0, loss_count: 1, win_rate_pct: 0, net_pnl: -50, avg_pnl: -50, avg_win: 0, avg_loss: -50, profit_loss_ratio: null, max_win: 0, max_loss: -50, avg_holding_days: 14 },
  ],
  holding_buckets: [
    { label: "0天", min_days: 0, max_days: 0, trade_count: 0, win_count: 0, loss_count: 0, win_rate_pct: null, net_pnl: 0, avg_pnl: 0, avg_win: 0, avg_loss: 0, profit_loss_ratio: null, max_win: 0, max_loss: 0, avg_holding_days: null },
    { label: "1~3天", min_days: 1, max_days: 3, trade_count: 1, win_count: 1, loss_count: 0, win_rate_pct: 100, net_pnl: 70, avg_pnl: 70, avg_win: 70, avg_loss: 0, profit_loss_ratio: null, max_win: 70, max_loss: 0, avg_holding_days: 2 },
    { label: "4~10天", min_days: 4, max_days: 10, trade_count: 1, win_count: 1, loss_count: 0, win_rate_pct: 100, net_pnl: 150, avg_pnl: 150, avg_win: 150, avg_loss: 0, profit_loss_ratio: null, max_win: 150, max_loss: 0, avg_holding_days: 7 },
    { label: "11~30天", min_days: 11, max_days: 30, trade_count: 1, win_count: 0, loss_count: 1, win_rate_pct: 0, net_pnl: -50, avg_pnl: -50, avg_win: 0, avg_loss: -50, profit_loss_ratio: null, max_win: 0, max_loss: -50, avg_holding_days: 14 },
    { label: "30天+", min_days: 31, max_days: null, trade_count: 0, win_count: 0, loss_count: 0, win_rate_pct: null, net_pnl: 0, avg_pnl: 0, avg_win: 0, avg_loss: 0, profit_loss_ratio: null, max_win: 0, max_loss: 0, avg_holding_days: null },
  ],
  note: "仅个人复盘统计，不构成投资建议。",
};

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("Phase V Stage 1 trade review panel", () => {
  it("renders KPI, monthly SVG PnL chart and holding buckets", async () => {
    const urls: string[] = [];
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string) => {
        urls.push(url);
        if (url.includes("/api/v1/portfolio/trade-review")) return jsonResponse(review);
        return jsonResponse({});
      }),
    );
    render(<TradeReviewPanel accountId={2} />);
    await waitFor(() => expect(screen.getByTestId("trade-review-monthly-chart")).toBeInTheDocument());
    expect(urls[0]).toContain("/api/v1/portfolio/trade-review?account_id=2");
    expect(screen.getByTestId("review-max-win-streak")).toHaveTextContent("2 笔");
    expect(screen.getByTestId("review-max-loss-streak")).toHaveTextContent("1 笔");
    expect(screen.getByTestId("review-profit-loss-ratio")).toHaveTextContent("2.20");
    expect(screen.getByTestId("review-avg-holding")).toHaveTextContent("8.0");
    expect(screen.getByTestId("trade-review-bar-2026-01")).toBeInTheDocument();
    expect(screen.getByTestId("trade-review-bar-2026-02")).toBeInTheDocument();
    expect(screen.getByTestId("trade-review-buckets")).toBeInTheDocument();
    expect(screen.getByTestId("review-bucket-11~30天")).toHaveTextContent("-50.00");
    fireEvent.click(screen.getByTestId("trade-review-refresh"));
    await waitFor(() => expect(urls.length).toBeGreaterThan(1));
  });

  it("shows error state when the review API rejects", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => jsonResponse({ detail: { error: { code: "unauthorized", message: "请先登录" } } }, 401)),
    );
    render(<TradeReviewPanel />);
    await waitFor(() => expect(screen.getByText("unauthorized: 请先登录")).toBeInTheDocument());
  });
});
