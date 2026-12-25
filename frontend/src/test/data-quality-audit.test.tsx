import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import DataQualityAuditPanel from "@/components/DataQualityAuditPanel";

function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status });
}

const auditResponse = {
  audited_symbols: 1,
  total_issues: 2,
  by_severity: { warning: 1, critical: 1 },
  by_code: { abnormal_jump: 1, ohlc_violation: 1 },
  generated_at: "2026-07-01T00:00:00Z",
  notice: "数据质量巡检",
  reports: [
    {
      symbol: "1",
      security_id: 1,
      code: "600000",
      name: "浦发银行",
      bar_count: 130,
      issue_count: 2,
      by_severity: { warning: 1, critical: 1 },
      by_code: { abnormal_jump: 1, ohlc_violation: 1 },
      issues: [
        {
          code: "abnormal_jump",
          severity: "warning",
          trade_date: "2026-03-02",
          message: "涨跌幅 15.00% 超过阈值 11%",
          fix_code: "MANUAL_REVIEW",
          detail: {},
        },
        {
          code: "ohlc_violation",
          severity: "critical",
          trade_date: "2026-03-03",
          message: "OHLC 逻辑违背",
          fix_code: "MANUAL_REVIEW",
          detail: {},
        },
      ],
    },
  ],
};

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("Phase Y DataQualityAuditPanel", () => {
  it("runs audit, shows issue distribution and filters by severity", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = String(input);
        if (url.includes("/research/data-quality/audit") && init?.method === "POST") {
          return jsonResponse(auditResponse);
        }
        return jsonResponse({});
      }),
    );
    render(<DataQualityAuditPanel />);
    fireEvent.click(screen.getByTestId("run-data-quality-audit"));
    await waitFor(() => expect(screen.getByTestId("dq-issues-table")).toBeInTheDocument());
    expect(screen.getByTestId("dq-summary")).toHaveTextContent("abnormal_jump: 1");
    expect(screen.getByTestId("dq-issues-table")).toHaveTextContent("MANUAL_REVIEW");

    // Filter to critical -> only the ohlc_violation row remains.
    fireEvent.change(screen.getByTestId("dq-severity-filter"), {
      target: { value: "critical" },
    });
    await waitFor(() =>
      expect(screen.getByTestId("dq-issues-table")).toHaveTextContent("ohlc_violation"),
    );
    expect(screen.getByTestId("dq-issues-table")).not.toHaveTextContent("abnormal_jump");
  });

  it("shows an actionable first-audit CTA before any report exists", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      if (String(input).includes("/research/data-quality/audit") && init?.method === "POST") {
        return jsonResponse({ ...auditResponse, total_issues: 0, by_code: {}, reports: [] });
      }
      return jsonResponse({});
    });
    vi.stubGlobal("fetch", fetchMock);
    render(<DataQualityAuditPanel />);
    const cta = screen.getByTestId("dq-empty-cta");
    expect(cta).toHaveTextContent("立即执行首次巡检");
    fireEvent.click(cta);
    await waitFor(() => expect(screen.getByTestId("dq-empty")).toBeInTheDocument());
    expect(screen.getByTestId("dq-empty-rerun")).toBeInTheDocument();
    expect(fetchMock.mock.calls.some((c) => String(c[0]).includes("/research/data-quality/audit"))).toBe(true);
  });
});
