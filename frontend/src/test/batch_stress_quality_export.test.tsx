import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import BatchStressCompare from "@/components/BatchStressCompare";
import DataQualityAuditPanel from "@/components/DataQualityAuditPanel";

function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status });
}

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("F03 batch stress comparison", () => {
  it("runs batch stress and renders comparison table", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.includes("/api/v1/securities")) {
        return jsonResponse({
          items: [
            { security_id: 1, code: "600000", name: "浦发", security_type: "stock" },
            { security_id: 2, code: "000001", name: "指数", security_type: "index" },
          ],
          total: 2,
          limit: 20,
          offset: 0,
        });
      }
      if (url.includes("/research/risk/stress-test/batch") && init?.method === "POST") {
        return jsonResponse({
          requested: 1,
          succeeded: 1,
          failed: 0,
          errors: [],
          notice: "纯参数冲击",
          rows: [
            {
              security_id: 1,
              code: "600000",
              name: "浦发",
              scenarios: [
                {
                  scenario: "equity_crash_20",
                  label: "急跌 -20%",
                  after: {
                    total_return_pct: -0.12,
                    annualized_return_pct: -0.2,
                    sharpe_ratio: -0.6,
                    max_drawdown_pct: 0.22,
                    var_95: -0.08,
                    cvar_95: -0.12,
                  },
                },
              ],
            },
          ],
        });
      }
      return jsonResponse({});
    });
    vi.stubGlobal("fetch", fetchMock);
    render(<BatchStressCompare />);
    await waitFor(() => expect(screen.getByTestId("batch-stress-run")).toBeInTheDocument());
    fireEvent.click(screen.getByTestId("batch-stress-run"));
    await waitFor(() => expect(screen.getByTestId("batch-stress-table")).toBeInTheDocument());
    expect(screen.getByTestId("batch-stress-table")).toHaveTextContent("equity_crash_20");
    expect(screen.getByTestId("batch-stress-table")).toHaveTextContent("-12.00%");
  });
});

describe("F03 quality audit CSV export", () => {
  it("exports audit CSV", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("/audit/latest/export.csv")) {
        return new Response("section,key,value,detail\n", { status: 200 });
      }
      return jsonResponse({});
    });
    vi.stubGlobal("fetch", fetchMock);
    render(<DataQualityAuditPanel />);
    fireEvent.click(screen.getByTestId("export-data-quality-csv"));
    await waitFor(() =>
      expect(screen.getByTestId("dq-notice")).toHaveTextContent("巡检 CSV 已导出"),
    );
  });
});
