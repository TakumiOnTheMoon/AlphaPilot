import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import CorrelationCard from "@/components/CorrelationCard";
import CorrelationMatrixChart from "@/components/CorrelationMatrixChart";
import WatchlistPage from "@/app/watchlist/page";
import type { CorrelationResponse } from "@/lib/api";

function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status });
}

const symbols = [
  { security_id: 1, code: "600000", name: "测试银行" },
  { security_id: 2, code: "600519", name: "测试白酒" },
];

function correlationResponse(
  window: number,
  overrides: Partial<CorrelationResponse> = {},
): CorrelationResponse {
  return {
    window,
    symbols,
    matrix: [
      [1, 0.85],
      [0.85, 1],
    ],
    common_dates: window + 1,
    returns_used: window,
    start_date: "2026-01-01",
    end_date: "2026-06-30",
    insufficient_data: false,
    high_correlation_pairs: [
      { a_security_id: 1, b_security_id: 2, a_code: "600000", b_code: "600519", correlation: 0.85 },
    ],
    note: "相关性说明",
    ...overrides,
  };
}

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("CorrelationMatrixChart", () => {
  it("renders symmetric values, high-correlation highlight and tooltip", () => {
    render(
      <CorrelationMatrixChart
        symbols={symbols}
        matrix={[
          [1, 0.85],
          [0.85, 1],
        ]}
        highPairs={correlationResponse(60).high_correlation_pairs}
      />,
    );
    expect(screen.getByRole("img", { name: "相关性矩阵热力图" })).toBeInTheDocument();
    expect(screen.getByTestId("corr-cell-0-1")).toHaveTextContent("0.85");
    expect(screen.getByTestId("corr-cell-1-0")).toHaveTextContent("0.85");
    expect(screen.getByTestId("corr-cell-0-1")).toHaveAttribute("data-high-corr", "true");
    expect(screen.getByTestId("corr-cell-1-1")).toHaveTextContent("1.00");
    expect(screen.getByTestId("correlation-high-pairs")).toHaveTextContent("600000 ↔ 600519");
  });

  it("renders empty state when no matrix data", () => {
    render(<CorrelationMatrixChart symbols={[]} matrix={[]} />);
    expect(screen.getByTestId("correlation-empty")).toBeInTheDocument();
  });
});

describe("CorrelationCard", () => {
  it("switches 60/120/250 windows and reloads via fetcher", async () => {
    const fetcher = vi.fn(async (window: number) => correlationResponse(window));
    render(
      <CorrelationCard title="相关性矩阵" symbolCount={2} fetcher={fetcher} depsKey="1,2" />,
    );
    await waitFor(() =>
      expect(screen.getByTestId("correlation-matrix-chart")).toBeInTheDocument(),
    );
    expect(fetcher).toHaveBeenCalledWith(60);
    expect(screen.getByTestId("correlation-meta")).toHaveTextContent("窗口 60 日");

    fireEvent.click(screen.getByTestId("corr-window-120"));
    await waitFor(() => expect(fetcher).toHaveBeenCalledWith(120));
    await waitFor(() =>
      expect(screen.getByTestId("correlation-meta")).toHaveTextContent("窗口 120 日"),
    );

    fireEvent.click(screen.getByTestId("corr-window-250"));
    await waitFor(() => expect(fetcher).toHaveBeenCalledWith(250));
  });

  it("shows hint without fetching when fewer than 2 symbols", () => {
    const fetcher = vi.fn(async (window: number) => correlationResponse(window));
    render(<CorrelationCard title="相关性矩阵" symbolCount={1} fetcher={fetcher} />);
    expect(screen.getByTestId("correlation-hint")).toBeInTheDocument();
    expect(fetcher).not.toHaveBeenCalled();
  });

  it("shows insufficient-data message", async () => {
    const fetcher = vi.fn(async (window: number) =>
      correlationResponse(window, { insufficient_data: true, matrix: [], returns_used: 0 }),
    );
    render(<CorrelationCard title="相关性矩阵" symbolCount={2} fetcher={fetcher} depsKey="a" />);
    await waitFor(() =>
      expect(screen.getByTestId("correlation-insufficient")).toBeInTheDocument(),
    );
  });
});

describe("WatchlistPage correlation integration", () => {
  it("requests market correlation for watchlist symbols and renders matrix", async () => {
    const bodies: unknown[] = [];
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string, init?: RequestInit) => {
        if (url.includes("/api/v1/watchlists")) {
          return jsonResponse([
            {
              id: 1,
              name: "Default",
              is_default: true,
              items: [
                {
                  id: 11,
                  security_id: 1,
                  code: "600000",
                  exchange: "SH",
                  name: "测试银行",
                  industry: "银行",
                  latest_close: 12,
                  change_pct: 0,
                  quality_status: "ok",
                  sort_order: 0,
                  note: null,
                  added_at: "2026-01-01T00:00:00Z",
                },
                {
                  id: 12,
                  security_id: 2,
                  code: "600519",
                  exchange: "SH",
                  name: "测试白酒",
                  industry: "食品饮料",
                  latest_close: 1800,
                  change_pct: 0,
                  quality_status: "ok",
                  sort_order: 1,
                  note: null,
                  added_at: "2026-01-01T00:00:00Z",
                },
              ],
            },
          ]);
        }
        if (url.includes("/api/v1/market/correlation") && init?.method === "POST") {
          if (init.body) bodies.push(JSON.parse(String(init.body)));
          return jsonResponse(correlationResponse(60));
        }
        if (url.includes("/api/v1/securities")) {
          return jsonResponse({ items: [], total: 0, limit: 100, offset: 0 });
        }
        if (url.includes("/api/v1/auth/me")) {
          return jsonResponse({
            auth_required: false,
            authenticated: false,
            username: null,
            role: null,
            user_id: null,
            expires_at: null,
          });
        }
        return jsonResponse({});
      }),
    );
    render(<WatchlistPage />);
    await waitFor(() =>
      expect(screen.getByTestId("correlation-matrix-chart")).toBeInTheDocument(),
    );
    expect(bodies[0]).toEqual({ symbols: [1, 2], window: 60 });
    expect(screen.getByText("自选股相关性矩阵")).toBeInTheDocument();
  });
});

