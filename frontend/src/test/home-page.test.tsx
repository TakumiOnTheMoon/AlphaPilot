import { render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import MarketOverviewPage from "@/app/page";
import { PriceChart } from "@/components/PriceChart";
import { QualityBadge } from "@/components/StateViews";
import type { BarPoint } from "@/lib/api";

function jsonResponse(body: unknown) {
  return new Response(JSON.stringify(body), { status: 200 });
}

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("MarketOverviewPage", () => {
  it("renders overview cards when backend reachable", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string) => {
        if (url.endsWith("/health")) return jsonResponse({ status: "ok", app: "AlphaPilot" });
        if (url.includes("/market/overview")) {
          return jsonResponse({
            mock_data: true,
            universe_size: 18,
            index_count: 3,
            latest_disclosed_at: "2026-06-30T09:00:00Z",
            latest_trade_date: "2026-06-30",
            quality_alert_count: 2,
            conflict_count: 1,
            last_job_status: "success",
            indices: [
              {
                security_id: 16,
                code: "000001",
                exchange: "SH",
                name: "上证指数(MOCK)",
                security_type: "index",
                listing_status: "listed",
                industry: "指数",
                latest_close: 3200,
                latest_trade_date: "2026-06-30",
                change_pct: 0.5,
                quality_status: "ok",
                source: "mock",
              },
            ],
            top_movers: [],
          });
        }
        return jsonResponse({});
      }),
    );
    render(<MarketOverviewPage />);
    await waitFor(() => expect(screen.getByText("市场总览")).toBeInTheDocument());
    await waitFor(() => expect(screen.getByText("18")).toBeInTheDocument());
    expect(screen.getByText("上证指数(MOCK)")).toBeInTheDocument();
  });

  it("shows error state when backend unreachable", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => Promise.reject(new Error("down"))));
    render(<MarketOverviewPage />);
    await waitFor(() => expect(screen.getByTestId("error-state")).toBeInTheDocument());
  });
});

describe("PriceChart / QualityBadge", () => {
  const bars: BarPoint[] = [
    {
      trade_date: "2026-01-02",
      open: 10,
      high: 11,
      low: 9,
      close: 10.5,
      volume: 1000,
      amount: 10500,
      adjust_type: "none",
      business_time: "2026-01-02",
      disclosed_at: "2026-01-02T09:00:00Z",
      captured_at: "2026-01-02T09:00:00Z",
      source: "mock",
      source_version: "mock-v1",
      revision: 0,
      quality_status: "ok",
      is_conflict: false,
    },
  ];

  it("renders svg chart", () => {
    const { container } = render(<PriceChart bars={bars} />);
    expect(container.querySelector("svg")).not.toBeNull();
  });

  it("renders quality badge label", () => {
    render(<QualityBadge status="suspicious" />);
    expect(screen.getByTestId("quality-badge")).toHaveTextContent("可疑");
  });
});
