import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import DigestPage from "@/app/digest/page";

function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status });
}

const digest = {
  id: 1,
  trade_date: "2026-06-30",
  title: "2026-06-30 每日投研简报",
  summary: "2026-06-30 每日简报：上证指数 3200.00（+0.50%）；本地账本暂无记录；未读提醒 0 条。",
  sections: [
    { key: "market", title: "市场概览", lines: ["上证指数（000001）：3200.00（+0.50%）"] },
    { key: "watchlist", title: "自选股动态", lines: ["暂无自选股或自选股尚未入库行情。"] },
    { key: "portfolio", title: "组合快照", lines: ["本地账本暂无交易记录，组合快照为空。"] },
    { key: "alerts", title: "提醒与数据质量", lines: ["未读提醒 0 条。"] },
  ],
  warnings: ["每日简报仅基于系统已入库行情，不构成投资建议。"],
  market_snapshot: {
    trade_date: "2026-06-30",
    market_trade_date: "2026-06-30",
    indices: [],
    breadth: { advancers: 0, decliners: 0, flat: 0, total: 0 },
    top_movers: [],
    quality_alert_count: 0,
    conflict_count: 0,
  },
  portfolio_snapshot: {
    has_data: false,
    account_count: 0,
    position_count: 0,
    net_value: 0,
    total_return: 0,
    total_return_pct: null,
    cash: 0,
    valuation_complete: true,
  },
  alert_snapshot: { unread_count: 0, recent: [] },
  evidence_refs: [{ table: "market_bars", record_id: 1 }],
  data_source: "mock",
  generated_at: "2026-06-30T10:00:00Z",
};

const digest2 = {
  ...digest,
  id: 2,
  trade_date: "2026-07-01",
  title: "2026-07-01 每日投研简报",
  summary: "2026-07-01 每日简报：暂无可用行情数据。",
};

function stubFetch(authRequired = false, authenticated = false) {
  const generateSpy = vi.fn(async (_init?: RequestInit) => jsonResponse(digest2));
  const detailSpy = vi.fn(async () => jsonResponse(digest));
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init?: RequestInit) => {
      if (url.includes("/api/v1/auth/me")) {
        return jsonResponse({
          auth_required: authRequired,
          authenticated,
          username: authenticated ? "admin" : null,
          role: authenticated ? "admin" : null,
          user_id: authenticated ? 1 : null,
        });
      }
      if (url.includes("/api/v1/digest/generate") && init?.method === "POST") {
        return generateSpy(init);
      }
      if (url.includes("/api/v1/digest/list")) {
        return jsonResponse({ items: [digest], total: 1, limit: 30, offset: 0 });
      }
      if (url.includes("/api/v1/digest/2026-06-30")) {
        return detailSpy();
      }
      return jsonResponse({});
    }),
  );
  return { generateSpy, detailSpy };
}

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("DigestPage", () => {
  it("renders digest list, detail sections and warnings", async () => {
    const { detailSpy } = stubFetch();
    render(<DigestPage />);
    await waitFor(() => expect(screen.getByTestId("digest-detail")).toBeInTheDocument());
    expect(screen.getByTestId("digest-list")).toHaveTextContent("2026-06-30");
    expect(screen.getByText("市场概览")).toBeInTheDocument();
    expect(screen.getByTestId("digest-section-market")).toHaveTextContent("上证指数");
    expect(screen.getByTestId("digest-warnings")).toHaveTextContent("不构成投资建议");
    expect(screen.getByText(/证据引用 1 条/)).toBeInTheDocument();
    fireEvent.click(screen.getByTestId("digest-list-item-2026-06-30"));
    await waitFor(() => expect(detailSpy).toHaveBeenCalled());
  });

  it("generates a digest for the selected date and shows notice", async () => {
    const { generateSpy } = stubFetch();
    render(<DigestPage />);
    await waitFor(() => expect(screen.getByTestId("digest-generate-form")).toBeInTheDocument());
    fireEvent.change(screen.getByLabelText("简报日期"), { target: { value: "2026-07-01" } });
    fireEvent.click(screen.getByTestId("digest-generate-button"));
    await waitFor(() => expect(generateSpy).toHaveBeenCalledTimes(1));
    const init = generateSpy.mock.calls[0]?.[0];
    expect(JSON.parse(String(init?.body ?? "{}"))).toEqual({ trade_date: "2026-07-01" });
    await waitFor(() =>
      expect(screen.getByTestId("digest-notice")).toHaveTextContent("已生成 2026-07-01"),
    );
    expect(screen.getByTestId("digest-detail")).toHaveTextContent("2026-07-01 每日投研简报");
  });

  it("shows auth notice and skips digest calls when locked", async () => {
    stubFetch(true, false);
    render(<DigestPage />);
    await waitFor(() => expect(screen.getByTestId("auth-required-notice")).toBeInTheDocument());
    expect(screen.queryByTestId("digest-generate-form")).not.toBeInTheDocument();
  });
});
