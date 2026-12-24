import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { SystemSyncPanel } from "@/components/SystemSyncPanel";

function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status });
}

const dataSourceBase = {
  provider: "akshare",
  is_mock: false,
  usage_boundary: "Personal Research",
  akshare_installed: true,
  provider_healthy: true,
  provider_message: "ok",
  sync_enabled: true,
  scheduler_enabled: true,
  sync_cron: "30 16 * * 1-5",
  request_interval_sec: 2,
  adjust: "none",
  lookback_days: 30,
  cooldown_sec: 60,
  last_sync: null,
};

const run = {
  id: 7,
  provider: "akshare",
  trigger: "backfill",
  status: "partial",
  started_at: "2026-12-23T23:54:16Z",
  finished_at: "2026-12-23T23:54:20Z",
  duration_ms: 4657,
  targets_count: 2,
  bars_written: 66,
  errors: [{ target: "600519.SH", error: "模拟上游限流" }],
};

function stubFetch(isMock: boolean) {
  const backfillSpy = vi.fn(async (_init?: RequestInit) =>
    jsonResponse({
      message: "部分回填完成（1 个标的失败）",
      sync: run,
    }),
  );
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init?: RequestInit) => {
      if (url.includes("/api/v1/system/data-source")) {
        return jsonResponse({ ...dataSourceBase, is_mock: isMock, provider: isMock ? "mock" : "akshare" });
      }
      if (url.includes("/api/v1/system/backfill") && init?.method === "POST") {
        return backfillSpy(init);
      }
      if (url.includes("/api/v1/system/sync-runs")) {
        return jsonResponse({ items: [run], total: 1, limit: 10, offset: 0 });
      }
      if (url.includes("/api/v1/securities")) {
        return jsonResponse({
          items: [
            {
              security_id: 1,
              code: "600519",
              exchange: "SH",
              name: "贵州茅台",
              security_type: "stock",
              listing_status: "listed",
              industry: "白酒",
              latest_close: 1680,
              latest_trade_date: "2026-06-30",
              change_pct: 0,
              quality_status: "ok",
              source: "akshare",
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
  return backfillSpy;
}

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("SystemSyncPanel", () => {
  it("disables backfill submission in Mock mode and renders audit log", async () => {
    const backfillSpy = stubFetch(true);
    render(<SystemSyncPanel />);
    await waitFor(() => expect(screen.getByTestId("backfill-disabled-hint")).toBeInTheDocument());
    expect(screen.getByTestId("backfill-submit")).toBeDisabled();
    expect(screen.getByLabelText("回填开始日期")).toBeDisabled();
    expect(screen.getByTestId("sync-runs-table")).toHaveTextContent("部分失败");
    expect(screen.getByTestId("sync-run-errors-7")).toHaveTextContent("600519.SH: 模拟上游限流");
    fireEvent.click(screen.getByTestId("backfill-submit"));
    expect(backfillSpy).not.toHaveBeenCalled();
  });

  it("submits AKShare backfill and shows result notice", async () => {
    const backfillSpy = stubFetch(false);
    const onChanged = vi.fn();
    render(<SystemSyncPanel onChanged={onChanged} />);
    await waitFor(() => expect(screen.getByTestId("backfill-submit")).toBeEnabled());
    expect(screen.queryByTestId("backfill-disabled-hint")).not.toBeInTheDocument();
    fireEvent.click(screen.getByTestId("backfill-submit"));
    await waitFor(() => expect(backfillSpy).toHaveBeenCalledTimes(1));
    const init = backfillSpy.mock.calls[0]?.[0];
    const body = JSON.parse(String(init?.body ?? "{}")) as {
      start_date?: string;
      end_date?: string;
      security_codes?: string[];
    };
    expect(init?.method).toBe("POST");
    expect(body.start_date).toBeTruthy();
    expect(body.end_date).toBeTruthy();
    expect(body.security_codes).toBeUndefined();
    await waitFor(() =>
      expect(screen.getByTestId("backfill-notice")).toHaveTextContent("部分回填完成"),
    );
    expect(onChanged).toHaveBeenCalled();
  });
});
