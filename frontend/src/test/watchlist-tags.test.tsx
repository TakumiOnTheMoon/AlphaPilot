import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

vi.mock("next/navigation", () => ({ usePathname: () => "/watchlist" }));

import WatchlistPage from "@/app/watchlist/page";

function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status });
}

const baseItems = [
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
    note: "关注突破",
    tags: ["龙头", "低估值"],
    tags_json: ["龙头", "低估值"],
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
    tags: ["消费"],
    tags_json: ["消费"],
    added_at: "2026-01-01T00:00:00Z",
  },
];

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

function stubWatchlist() {
  const calls: Array<{ url: string; method: string; body: unknown }> = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init?: RequestInit) => {
      const method = init?.method ?? "GET";
      const body = init?.body ? JSON.parse(String(init.body)) : null;
      calls.push({ url, method, body });
      if (url.includes("/api/v1/watchlists/items/11/tags/")) {
        return jsonResponse({ ...baseItems[0], tags: ["龙头"], tags_json: ["龙头"] });
      }
      if (url.includes("/api/v1/watchlists/items/11") && method === "PATCH") {
        return jsonResponse({ ...baseItems[0], note: "新备注", tags: ["核心"], tags_json: ["核心"] });
      }
      if (url.includes("/api/v1/watchlists")) {
        return jsonResponse([{ id: 1, name: "Default", is_default: true, items: baseItems }]);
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
      if (url.includes("/api/v1/market/correlation")) {
        return jsonResponse({
          symbols: [],
          matrix: [],
          window: 60,
          common_dates: 0,
          returns_used: 0,
          insufficient_data: true,
          high_pairs: [],
          note: "数据不足",
        });
      }
      if (url.includes("/api/v1/securities")) {
        return jsonResponse({ items: [], total: 0, limit: 100, offset: 0 });
      }
      return jsonResponse({});
    }),
  );
  return calls;
}

describe("Phase S watchlist tags and notes", () => {
  it("renders tags, filters by tag and saves edited note/tags", async () => {
    const calls = stubWatchlist();
    render(<WatchlistPage />);
    await waitFor(() => expect(screen.getByTestId("watchlist-tags-11")).toHaveTextContent("龙头"));
    expect(screen.getByTestId("tag-filter")).toBeInTheDocument();
    expect(screen.getByTestId("tag-filter-龙头")).toBeInTheDocument();
    expect(screen.getByText("关注突破")).toBeInTheDocument();

    fireEvent.click(screen.getByTestId("tag-filter-消费"));
    expect(screen.queryByTestId("watchlist-tags-11")).toBeNull();
    expect(screen.getByTestId("watchlist-tags-12")).toHaveTextContent("消费");
    fireEvent.click(screen.getByTestId("tag-filter-全部"));

    fireEvent.click(screen.getByTestId("watchlist-edit-11"));
    fireEvent.change(screen.getByTestId("watchlist-tag-input"), { target: { value: "核心" } });
    fireEvent.change(screen.getByTestId("watchlist-note-input"), { target: { value: "新备注" } });
    fireEvent.click(screen.getByTestId("watchlist-save-11"));
    await waitFor(() =>
      expect(
        calls.some(
          (c) =>
            c.method === "PATCH" &&
            c.url.includes("/api/v1/watchlists/items/11") &&
            JSON.stringify(c.body) === JSON.stringify({ note: "新备注", tags: ["核心"] }),
        ),
      ).toBe(true),
    );

    fireEvent.click(screen.getByTestId("watchlist-tag-remove-11-低估值"));
    await waitFor(() =>
      expect(
        calls.some((c) => c.method === "DELETE" && c.url.includes("/api/v1/watchlists/items/11/tags/")),
      ).toBe(true),
    );
  });
});
