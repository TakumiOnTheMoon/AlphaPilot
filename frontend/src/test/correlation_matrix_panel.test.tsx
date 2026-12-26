import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import CorrelationMatrixPanel from "@/components/CorrelationMatrixPanel";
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
  {
    security_id: 2,
    code: "000001",
    exchange: "SSE",
    name: "上证指数",
    security_type: "index",
    listing_status: "active",
    industry: null,
    latest_close: 3000.0,
    latest_trade_date: "2026-06-30",
    change_pct: 0.5,
    quality_status: "ok",
    source: "mock",
  },
];

const matrix = {
  symbols: ["600000", "000001"],
  security_ids: [1, 2],
  matrix: [
    [1.0, 0.82],
    [0.82, 1.0],
  ],
  summary: {
    avg_pairwise_corr: 0.82,
    max_pair: { a: "600000", b: "000001", correlation: 0.82 },
    min_pair: { a: "600000", b: "000001", correlation: 0.82 },
    overlap_days: 120,
  },
  overlap_days: 120,
  lookback_days: 120,
  notice: "研究辅助",
};

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("U08 correlation matrix panel", () => {
  it("renders heatmap, summary, lookback toggle and exports CSV", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.includes("/correlation/matrix/export.csv")) {
        return new Response("\ufeffsymbol,600000,000001\n", { status: 200 });
      }
      if (url.includes("/correlation/matrix") && init?.method === "POST") {
        return jsonResponse(matrix);
      }
      return jsonResponse({});
    });
    vi.stubGlobal("fetch", fetchMock);
    render(<CorrelationMatrixPanel securities={securities} />);

    await waitFor(() => expect(screen.getByTestId("correlation-table")).toBeInTheDocument());
    expect(screen.getByTestId("correlation-cell-0-1")).toHaveTextContent("0.82");
    expect(screen.getByTestId("correlation-summary")).toHaveTextContent("平均相关 0.82");

    fireEvent.click(screen.getByTestId("correlation-lookback-250"));
    await waitFor(() =>
      expect(
        fetchMock.mock.calls.some((c) =>
          String(c[1]?.body ?? "").includes('"lookback_days":250'),
        ),
      ).toBe(true),
    );

    fireEvent.click(screen.getByTestId("correlation-export"));
    await waitFor(() =>
      expect(screen.getByTestId("correlation-notice")).toHaveTextContent("CSV 已导出"),
    );
    expect(
      fetchMock.mock.calls.some((c) => String(c[0]).includes("/correlation/matrix/export.csv")),
    ).toBe(true);
  });
});
