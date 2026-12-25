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

const scoreResponse = {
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
      score: 82.5,
      quality_status: "ok",
      factor_scores: { momentum: 90, trend: 80, volume: 70, low_volatility: 90 },
      factor_raw: {
        momentum_20_pct: 8.2,
        momentum_60_pct: 20.1,
        trend_ma20_pct: 4.5,
        trend_ma60_pct: 9.1,
        volume_ratio_5_20: 1.4,
        volatility_20_ann_pct: 18.2,
      },
      total_score: 82.5,
      rank: 1,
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
      score: 50.0,
      quality_status: "ok",
      factor_scores: { momentum: 50, trend: 50, volume: 50, low_volatility: 50 },
      factor_raw: {
        momentum_20_pct: null,
        momentum_60_pct: null,
        trend_ma20_pct: null,
        trend_ma60_pct: null,
        volume_ratio_5_20: null,
        volatility_20_ann_pct: null,
      },
      total_score: 50.0,
      rank: 2,
    },
  ],
  total: 2,
  limit: 100,
  offset: 0,
  as_of: "2026-06-30",
  weights: { momentum: 0.25, trend: 0.25, volume: 0.25, low_volatility: 0.25 },
  filters: {},
  note: "多因子横截面评分说明",
};

const presets = [
  {
    id: 5,
    name: "动量主线",
    filters_json: { board: "MAIN", change_min: 2, momentum_days: 30 },
    weights_json: { momentum: 0.5, trend: 0.25, volume: 0.25, low_volatility: 0 },
    created_at: "2026-07-01T00:00:00Z",
    updated_at: "2026-07-01T00:00:00Z",
  },
];

function stubFetch(
  me: unknown,
  options: { presetList?: typeof presets } = {},
) {
  const addSpy = vi.fn(async () => jsonResponse({ id: 1 }, 201));
  const saveSpy = vi.fn(async (_url: string, init?: RequestInit) => {
    const body = init?.body ? (JSON.parse(String(init.body)) as Record<string, unknown>) : {};
    return jsonResponse(
      {
        id: 9,
        name: String(body.name ?? "新方案"),
        filters_json: body.filters_json ?? {},
        weights_json: body.weights_json ?? {},
        created_at: "2026-07-01T00:00:00Z",
        updated_at: "2026-07-01T00:00:00Z",
      },
      201,
    );
  });
  const deleteSpy = vi.fn(async (url: string) => {
    const id = Number(url.split("/").pop());
    return jsonResponse({ deleted: true, id });
  });
  const scoreBodies: Record<string, unknown>[] = [];
  const calls: string[] = [];
  let currentPresets = options.presetList ?? presets;
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init?: RequestInit) => {
      calls.push(url);
      if (url.endsWith("/api/v1/market/screener/score") && init?.method === "POST") {
        if (init.body) scoreBodies.push(JSON.parse(String(init.body)));
        return jsonResponse(scoreResponse);
      }
      if (url.includes("/api/v1/market/screener/presets") && init?.method === "POST") {
        const res = await saveSpy(url, init);
        currentPresets = [...currentPresets, (await res.clone().json()) as (typeof presets)[number]];
        return res;
      }
      if (url.includes("/api/v1/market/screener/presets") && init?.method === "DELETE") {
        const res = await deleteSpy(url);
        currentPresets = [];
        return res;
      }
      if (url.includes("/api/v1/market/screener/presets")) {
        return jsonResponse(currentPresets);
      }
      if (url.includes("/api/v1/auth/me")) return jsonResponse(me);
      if (url.includes("/api/v1/watchlists/items") && init?.method === "POST") return addSpy();
      return jsonResponse({});
    }),
  );
  return { addSpy, saveSpy, deleteSpy, scoreBodies, calls };
}

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("ScreenerPage", () => {
  it("renders scores, factor badges and ST badge", async () => {
    stubFetch(guest);
    render(<ScreenerPage />);
    await waitFor(() => expect(screen.getByTestId("screener-table")).toBeInTheDocument());
    expect(screen.getByTestId("scr-total")).toHaveTextContent("共 2 只符合条件");
    expect(screen.getByTestId("screener-row-1")).toHaveTextContent("测试银行(MOCK)");
    expect(screen.getByTestId("screener-row-1")).toHaveTextContent("+3.50%");
    expect(screen.getByTestId("screener-row-1")).toHaveTextContent("+8.20%");
    expect(screen.getByTestId("screener-row-2")).toHaveTextContent("ST");
    expect(screen.getByTestId("score-badge-1")).toHaveTextContent("82.5");
    expect(screen.getByTestId("score-breakdown-1")).toHaveTextContent("动量 90.0");
    expect(screen.getByTestId("score-breakdown-1")).toHaveTextContent("低波 90.0");
    expect(screen.getByTestId("score-badge-1")).toHaveAttribute(
      "title",
      expect.stringContaining("综合评分 82.50"),
    );
    expect(screen.queryByTestId("scr-login-hint")).toBeInTheDocument();
  });

  it("submits filters and factor weights to the scoring endpoint", async () => {
    const { scoreBodies } = stubFetch(admin);
    render(<ScreenerPage />);
    await waitFor(() => expect(screen.getByTestId("screener-table")).toBeInTheDocument());
    expect(scoreBodies.length).toBe(1);
    fireEvent.change(screen.getByTestId("scr-board"), { target: { value: "GEM" } });
    fireEvent.change(screen.getByTestId("scr-change-min"), { target: { value: "1" } });
    fireEvent.change(screen.getByTestId("scr-above-ma20"), { target: { value: "yes" } });
    fireEvent.change(screen.getByTestId("factor-weight-momentum"), { target: { value: "60" } });
    expect(screen.getByTestId("factor-weight-value-momentum")).toHaveTextContent("60");
    fireEvent.click(screen.getByTestId("scr-submit"));
    await waitFor(() => expect(scoreBodies.length).toBe(2));
    const last = scoreBodies[scoreBodies.length - 1];
    expect(last.board).toBe("GEM");
    expect(last.change_min).toBe(1);
    expect(last.above_ma20).toBe(true);
    expect((last.weights as Record<string, number>).momentum).toBe(60);
  });

  it("rejects zero total weights before calling the API", async () => {
    const { scoreBodies } = stubFetch(admin);
    render(<ScreenerPage />);
    await waitFor(() => expect(screen.getByTestId("screener-table")).toBeInTheDocument());
    fireEvent.change(screen.getByTestId("factor-weight-momentum"), { target: { value: "0" } });
    fireEvent.change(screen.getByTestId("factor-weight-trend"), { target: { value: "0" } });
    fireEvent.change(screen.getByTestId("factor-weight-volume"), { target: { value: "0" } });
    fireEvent.change(screen.getByTestId("factor-weight-low_volatility"), {
      target: { value: "0" },
    });
    fireEvent.click(screen.getByTestId("scr-submit"));
    await waitFor(() =>
      expect(screen.getByTestId("scr-notice")).toHaveTextContent("因子权重总和必须大于 0"),
    );
    expect(scoreBodies.length).toBe(1);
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
    expect(screen.getByTestId("screener-notes-1")).toHaveAttribute(
      "href",
      "/securities/1#research-notes",
    );
  });

  it("adds a screener row to the default watchlist when logged in", async () => {
    const { addSpy } = stubFetch(admin);
    render(<ScreenerPage />);
    await waitFor(() => expect(screen.getByTestId("screener-add-1")).toBeInTheDocument());
    fireEvent.click(screen.getByTestId("screener-add-1"));
    await waitFor(() => expect(addSpy).toHaveBeenCalled());
    await waitFor(() => expect(screen.getByTestId("scr-notice")).toHaveTextContent("已加入自选"));
  });

  it("saves the current filters and factor weights as a screener preset", async () => {
    const { saveSpy } = stubFetch(admin);
    render(<ScreenerPage />);
    await waitFor(() => expect(screen.getByTestId("screener-preset-save")).toBeInTheDocument());
    fireEvent.change(screen.getByTestId("scr-board"), { target: { value: "STAR" } });
    fireEvent.change(screen.getByTestId("factor-weight-momentum"), { target: { value: "50" } });
    fireEvent.change(screen.getByTestId("screener-preset-name"), {
      target: { value: "科创板动量" },
    });
    fireEvent.click(screen.getByTestId("screener-preset-save"));
    await waitFor(() => expect(saveSpy).toHaveBeenCalled());
    const [, init] = saveSpy.mock.calls[0] as [string, RequestInit];
    const body = JSON.parse(String(init.body)) as {
      name: string;
      filters_json: Record<string, unknown>;
      weights_json: Record<string, number>;
    };
    expect(body.name).toBe("科创板动量");
    expect(body.filters_json.board).toBe("STAR");
    expect(body.weights_json.momentum).toBe(50);
    await waitFor(() =>
      expect(screen.getByTestId("screener-preset-notice")).toHaveTextContent("方案已保存"),
    );
  });

  it("loads a preset into filters/weights and reloads scores", async () => {
    const { scoreBodies } = stubFetch(admin);
    render(<ScreenerPage />);
    await waitFor(() =>
      expect(screen.getByTestId("screener-preset-select")).toBeInTheDocument(),
    );
    fireEvent.change(screen.getByTestId("screener-preset-select"), { target: { value: "5" } });
    fireEvent.click(screen.getByTestId("screener-preset-load"));
    await waitFor(() => expect(scoreBodies.length).toBe(2));
    const last = scoreBodies[scoreBodies.length - 1];
    expect(last.board).toBe("MAIN");
    expect(last.change_min).toBe(2);
    expect(last.momentum_days).toBe(30);
    expect((last.weights as Record<string, number>).momentum).toBe(50);
    expect(screen.getByTestId("factor-weight-value-momentum")).toHaveTextContent("50");
    expect(screen.getByTestId("scr-board")).toHaveValue("MAIN");
  });

  it("deletes the selected preset", async () => {
    const { deleteSpy } = stubFetch(admin);
    render(<ScreenerPage />);
    await waitFor(() =>
      expect(screen.getByTestId("screener-preset-select")).toBeInTheDocument(),
    );
    fireEvent.change(screen.getByTestId("screener-preset-select"), { target: { value: "5" } });
    fireEvent.click(screen.getByTestId("screener-preset-delete"));
    await waitFor(() => expect(deleteSpy).toHaveBeenCalled());
    expect(deleteSpy.mock.calls[0][0]).toContain("/api/v1/market/screener/presets/5");
    await waitFor(() =>
      expect(screen.getByTestId("screener-preset-notice")).toHaveTextContent("方案已删除"),
    );
  });

  it("blocks saving presets for guests when auth is required", async () => {
    const { saveSpy } = stubFetch(guest);
    render(<ScreenerPage />);
    await waitFor(() => expect(screen.getByTestId("screener-preset-save")).toBeInTheDocument());
    fireEvent.change(screen.getByTestId("screener-preset-name"), { target: { value: "游客方案" } });
    fireEvent.click(screen.getByTestId("screener-preset-save"));
    await waitFor(() =>
      expect(screen.getByTestId("screener-preset-notice")).toHaveTextContent("请先登录"),
    );
    expect(saveSpy).not.toHaveBeenCalled();
  });

  it("auto-recalculates custom weights with normalized percentages and score delta", async () => {
    const scoreBodies: Record<string, unknown>[] = [];
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string, init?: RequestInit) => {
        if (url.endsWith("/api/v1/market/screener/score") && init?.method === "POST") {
          const body = JSON.parse(String(init.body ?? "{}")) as { weights?: Record<string, number> };
          scoreBodies.push(body);
          const momentum = body.weights?.momentum ?? 25;
          const bonus = momentum >= 80 ? 5 : 0;
          const items = scoreResponse.items.map((item, idx) => ({
            ...item,
            score: item.score + (idx === 0 ? bonus : 0),
            total_score: item.total_score + (idx === 0 ? bonus : 0),
          }));
          return jsonResponse({ ...scoreResponse, items });
        }
        if (url.includes("/api/v1/auth/me")) return jsonResponse(admin);
        if (url.includes("/api/v1/market/screener/presets")) return jsonResponse(presets);
        return jsonResponse({});
      }),
    );
    render(<ScreenerPage />);
    await waitFor(() => expect(screen.getByTestId("screener-table")).toBeInTheDocument());
    expect(scoreBodies.length).toBe(1);
    expect(screen.getByTestId("factor-weight-pct-momentum")).toHaveTextContent("25.0%");

    fireEvent.change(screen.getByTestId("factor-weight-input-momentum"), {
      target: { value: "80" },
    });
    expect(screen.getByTestId("factor-weight-pct-momentum")).toHaveTextContent("51.6%");
    await waitFor(() => expect(scoreBodies.length).toBe(2), { timeout: 1500 });
    expect((scoreBodies[1].weights as Record<string, number>).momentum).toBe(80);
    expect(screen.getByTestId("score-delta-1")).toHaveTextContent("+5.0");

    fireEvent.click(screen.getByTestId("factor-weights-reset"));
    expect(screen.getByTestId("factor-weight-pct-momentum")).toHaveTextContent("25.0%");
    await waitFor(() => expect(scoreBodies.length).toBe(3), { timeout: 1500 });
    expect((scoreBodies[2].weights as Record<string, number>).momentum).toBe(25);
  });
});

