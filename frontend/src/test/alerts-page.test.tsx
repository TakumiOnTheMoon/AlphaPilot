import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import AlertsPage from "@/app/alerts/page";

function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status });
}

const rules = [
  {
    id: 1,
    name: "上破10",
    security_id: 1,
    rule_type: "PRICE_ABOVE",
    params: { threshold: 10 },
    enabled: true,
    cooldown_minutes: 60,
    last_triggered_at: null,
    created_at: "2026-06-01T00:00:00Z",
  },
];
const events = {
  items: [
    {
      id: 11,
      rule_id: 1,
      rule_name: "上破10",
      security_id: 1,
      triggered_at: "2026-06-30T10:00:00Z",
      business_time: "2026-06-30",
      disclosed_at: "2026-06-30T09:00:00Z",
      idempotency_key: "alert:1:2026-06-30:PRICE_ABOVE",
      message: "价格上破：收盘 12.00 > 阈值 10.00",
      evidence_refs: [
        {
          table: "market_bars",
          record_id: 101,
          source: "mock",
          source_version: "mock-v1",
          revision: 0,
          business_time: "2026-06-30",
          disclosed_at: "2026-06-30T09:00:00Z",
          captured_at: "2026-06-30T09:00:00Z",
          quality_status: "ok",
          field: "close",
        },
      ],
      channel: "in_app",
      is_read: false,
      read_at: null,
    },
  ],
  total: 1,
  limit: 100,
  offset: 0,
};

function stubFetch() {
  const readSpy = vi.fn(async () => jsonResponse({ ...events.items[0], is_read: true }));
  const evalSpy = vi.fn(async () =>
    jsonResponse({
      job_status: "success",
      rows_processed: 1,
      rules_scanned: 1,
      triggered: 1,
      skipped_disabled: 0,
      skipped_no_data: 0,
      skipped_cooldown: 0,
      skipped_duplicate: 0,
      skipped_no_hit: 0,
    }),
  );
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init?: RequestInit) => {
      if (url.includes("/api/v1/alerts/rules")) return jsonResponse(rules);
      if (url.includes("/api/v1/alerts/evaluate")) return evalSpy();
      if (url.includes("/read")) return readSpy();
      if (url.includes("/api/v1/alerts/events")) return jsonResponse(events);
      if (url.includes("/api/v1/securities")) return jsonResponse({ items: [], total: 0, limit: 200, offset: 0 });
      return jsonResponse({});
    }),
  );
  return { readSpy, evalSpy };
}

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("AlertsPage", () => {
  it("renders rules, evidence-bound notifications and evaluate action", async () => {
    const { evalSpy, readSpy } = stubFetch();
    render(<AlertsPage />);
    await waitFor(() => expect(screen.getByTestId("alert-event")).toBeInTheDocument());
    expect(screen.getByText("Mock Data · 仅提醒不交易")).toBeInTheDocument();
    expect(screen.getAllByText("上破10").length).toBeGreaterThanOrEqual(2);
    expect(screen.getByText("价格上破：收盘 12.00 > 阈值 10.00")).toBeInTheDocument();
    expect(screen.getByText("mock")).toBeInTheDocument();
    expect(screen.getByTestId("quality-badge")).toHaveTextContent("正常");

    fireEvent.click(screen.getByRole("button", { name: "一键执行扫描" }));
    await waitFor(() => expect(screen.getByTestId("evaluate-result")).toBeInTheDocument());
    expect(evalSpy).toHaveBeenCalled();

    fireEvent.click(screen.getByRole("button", { name: "标为已读" }));
    await waitFor(() => expect(readSpy).toHaveBeenCalled());
  });

  it("prefills security_id from ?symbol= (screener -> 新建告警)", async () => {
    window.history.pushState({}, "", "/alerts?symbol=1");
    try {
      vi.stubGlobal(
        "fetch",
        vi.fn(async (url: string) => {
          if (url.includes("/api/v1/alerts/rules")) return jsonResponse(rules);
          if (url.includes("/api/v1/alerts/events")) return jsonResponse(events);
          if (url.includes("/api/v1/securities")) {
            return jsonResponse({
              items: [
                {
                  security_id: 1,
                  code: "600000",
                  exchange: "SH",
                  name: "测试银行(MOCK)",
                  security_type: "stock",
                  listing_status: "listed",
                  industry: "银行",
                  latest_close: 12,
                  latest_trade_date: "2026-06-30",
                  change_pct: 0,
                  quality_status: "ok",
                  source: "mock",
                },
              ],
              total: 1,
              limit: 200,
              offset: 0,
            });
          }
          return jsonResponse({});
        }),
      );
      render(<AlertsPage />);
      await waitFor(() => expect(screen.getByTestId("alert-rule-form")).toBeInTheDocument());
      const form = screen.getByTestId("alert-rule-form") as HTMLFormElement;
      const selects = form.querySelectorAll("select");
      // selects[0] = rule_type, selects[1] = security
      await waitFor(() => expect((selects[1] as HTMLSelectElement).value).toBe("1"));
    } finally {
      window.history.pushState({}, "", "/");
    }
  });
});
