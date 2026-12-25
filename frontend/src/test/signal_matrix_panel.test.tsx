import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import SignalMatrixPanel from "@/components/SignalMatrixPanel";
import type { SecuritySummary } from "@/lib/api";

function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status });
}

const securities: SecuritySummary[] = [
  {
    security_id: 1,
    code: "600000",
    exchange: "SSE",
    name: "浦发银行",
    security_type: "stock",
    listing_status: "active",
    industry: null,
    latest_close: 10.0,
    latest_trade_date: "2026-06-30",
    change_pct: 1.0,
    quality_status: "ok",
    source: "mock",
  },
];

const matrix = {
  execution_mode: "stateless",
  items: [
    {
      symbol: "1",
      code: "600000",
      name: "浦发银行",
      as_of_date: "2026-06-30",
      long_count: 3,
      flat_count: 2,
      insufficient_count: 0,
      signals: [
        { strategy: "MA_CROSS", label: "双均线", status: "long", description: "", required_bars: 20, available_bars: 130 },
        { strategy: "MOMENTUM", label: "动量", status: "long", description: "", required_bars: 11, available_bars: 130 },
        { strategy: "bollinger_reversion", label: "布林", status: "flat", description: "", required_bars: 20, available_bars: 130 },
        { strategy: "turtle_breakout", label: "海龟", status: "long", description: "", required_bars: 21, available_bars: 130 },
        { strategy: "rsi_reversion", label: "RSI", status: "flat", description: "", required_bars: 15, available_bars: 130 },
      ],
    },
  ],
  total_symbols: 1,
  total_long: 3,
  total_flat: 2,
  total_insufficient: 0,
  notice: "研究辅助",
};

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("U07 signal matrix panel", () => {
  it("renders resonance matrix, switches mode and exports CSV", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.includes("/signals/matrix/export.csv")) {
        return new Response("\ufeffsymbol,long_count\n1,3\n", { status: 200 });
      }
      if (url.includes("/signals/matrix") && init?.method === "POST") {
        return jsonResponse(matrix);
      }
      return jsonResponse({});
    });
    vi.stubGlobal("fetch", fetchMock);
    render(<SignalMatrixPanel securities={securities} />);

    await waitFor(() => expect(screen.getByTestId("signal-matrix-table")).toBeInTheDocument());
    expect(screen.getByTestId("signal-matrix-resonance-1")).toHaveTextContent("3/5");

    fireEvent.change(screen.getByTestId("signal-matrix-mode"), {
      target: { value: "stateful_event" },
    });
    await waitFor(() =>
      expect(
        fetchMock.mock.calls.some((c) =>
          String(c[1]?.body ?? "").includes('"execution_mode":"stateful_event"'),
        ),
      ).toBe(true),
    );

    fireEvent.click(screen.getByTestId("signal-matrix-export"));
    await waitFor(() =>
      expect(screen.getByTestId("signal-matrix-notice")).toHaveTextContent("矩阵 CSV 已导出"),
    );
    expect(
      fetchMock.mock.calls.some((c) => String(c[0]).includes("/signals/matrix/export.csv")),
    ).toBe(true);
  });
});
