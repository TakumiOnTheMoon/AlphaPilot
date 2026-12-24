import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import ScreenerPage from "@/app/screener/page";

function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status });
}

const guest = {
  auth_required: true,
  authenticated: false,
  username: null,
  role: null,
  user_id: null,
  expires_at: null,
};

const admin = {
  auth_required: true,
  authenticated: true,
  username: "admin",
  role: "admin",
  user_id: 1,
  expires_at: null,
};

const screenerResponse = {
  items: [
    {
      security_id: 1,
      code: "600000",
      exchange: "SH",
      name: "测试银行(MOCK)",
      board_type: "MAIN",
      is_st: false,
      industry: "银行",
      latest_close: 12,
      latest_trade_date: "2026-06-30",
      change_pct: 3.5,
      momentum_pct: 8.2,
      ma20: 11.1,
      above_ma20: true,
      volume: 1500000,
      score: 66.5,
      quality_status: "ok",
    },
    {
      security_id: 2,
      code: "300001",
      exchange: "SZ",
      name: "*ST测试(MOCK)",
      board_type: "GEM",
      is_st: true,
      industry: "电子",
      latest_close: 5,
      latest_trade_date: "2026-06-30",
      change_pct: -2.1,
      momentum_pct: null,
      ma20: null,
      above_ma20: null,
      volume: 80000,
      score: null,
      quality_status: "ok",
    },
  ],
  total: 2,
  limit: 100,
  offset: 0,
  as_of: "2026-06-30",
  filters: {},
  note: "选股器说明",
};

function stubFetch(me: unknown) {
  const addSpy = vi.fn(async () => jsonResponse({ id: 1 }, 201));
  const calls: string[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init?: RequestInit) => {
      calls.push(url);
      if (url.includes("/api/v1/market/screener")) return jsonResponse(screenerResponse);
      if (url.includes("/api/v1/auth/me")) return jsonResponse(me);
      if (url.includes("/api/v1/watchlists/items") && init?.method === "POST") return addSpy();
      return jsonResponse({});
    }),
  );
  return { addSpy, calls };
}

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("ScreenerPage", () => {
  it("renders screener rows with momentum, MA20 and ST badge", async () => {
    stubFetch(guest);
    render(<ScreenerPage />);
    await waitFor(() => expect(screen.getByTestId("screener-table")).toBeInTheDocument());
    expect(screen.getByTestId("scr-total")).toHaveTextContent("共 2 只符合条件");
    expect(screen.getByTestId("screener-row-1")).toHaveTextContent("测试银行(MOCK)");
    expect(screen.getByTestId("screener-row-1")).toHaveTextContent("+3.50%");
    expect(screen.getByTestId("screener-row-1")).toHaveTextContent("+8.20%");
    expect(screen.getByTestId("screener-row-2")).toHaveTextContent("ST");
    expect(screen.queryByTestId("scr-login-hint")).toBeInTheDocument();
  });

  it("submits filters into the screener query string", async () => {
    const { calls } = stubFetch(admin);
    render(<ScreenerPage />);
    await waitFor(() => expect(screen.getByTestId("screener-table")).toBeInTheDocument());
    fireEvent.change(screen.getByTestId("scr-board"), { target: { value: "GEM" } });
    fireEvent.change(screen.getByTestId("scr-change-min"), { target: { value: "1" } });
    fireEvent.change(screen.getByTestId("scr-above-ma20"), { target: { value: "yes" } });
    fireEvent.click(screen.getByTestId("scr-submit"));
    await waitFor(() =>
      expect(calls.some((u) => u.includes("board=GEM") && u.includes("change_min=1"))).toBe(true),
    );
    expect(calls.some((u) => u.includes("above_ma20=true"))).toBe(true);
  });

  it("multi-selects 2+ symbols and exposes the portfolio backtest link", async () => {
    stubFetch(guest);
    render(<ScreenerPage />);
    await waitFor(() => expect(screen.getByTestId("screener-table")).toBeInTheDocument());
    expect(screen.getByTestId("scr-selected-count")).toHaveTextContent("已选 0/10");
    expect(screen.queryByTestId("scr-to-portfolio-backtest")).toBeNull();
    fireEvent.click(screen.getByTestId("screener-select-1"));
    expect(screen.getByTestId("scr-selected-count")).toHaveTextContent("已选 1/10");
    expect(screen.queryByTestId("scr-to-portfolio-backtest")).toBeNull();
    fireEvent.click(screen.getByTestId("screener-select-2"));
    expect(screen.getByTestId("scr-selected-count")).toHaveTextContent("已选 2/10");
    const link = screen.getByTestId("scr-to-portfolio-backtest");
    expect(link).toHaveAttribute("href", "/backtest?mode=portfolio&symbols=1,2");
    fireEvent.click(screen.getByTestId("scr-clear-selection"));
    expect(screen.getByTestId("scr-selected-count")).toHaveTextContent("已选 0/10");
  });

  it("exposes per-row backtest and alert links with symbol prefill", async () => {
    stubFetch(guest);
    render(<ScreenerPage />);
    await waitFor(() => expect(screen.getByTestId("screener-table")).toBeInTheDocument());
    expect(screen.getByTestId("screener-backtest-1")).toHaveAttribute("href", "/backtest?symbol=1");
    expect(screen.getByTestId("screener-alert-1")).toHaveAttribute("href", "/alerts?symbol=1");
    expect(screen.getByTestId("screener-notes-1")).toHaveAttribute("href", "/securities/1#research-notes");
  });

  it("adds a screener row to the default watchlist when logged in", async () => {
    const { addSpy } = stubFetch(admin);
    render(<ScreenerPage />);
    await waitFor(() => expect(screen.getByTestId("screener-add-1")).toBeInTheDocument());
    fireEvent.click(screen.getByTestId("screener-add-1"));
    await waitFor(() => expect(addSpy).toHaveBeenCalled());
    await waitFor(() => expect(screen.getByTestId("scr-notice")).toHaveTextContent("已加入自选"));
  });
});
