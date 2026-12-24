import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import AutoSyncStatusCard from "@/components/AutoSyncStatusCard";

function jsonResponse(body: unknown) {
  return new Response(JSON.stringify(body), { status: 200 });
}

const statusBody = {
  enabled: true,
  timezone: "Asia/Shanghai",
  cron: "35 15 * * 1-5",
  retry_max: 2,
  next_run_at: "2026-12-25T07:35:00+00:00",
  scheduler_enabled: true,
  realtime_quotes_mode: "direct",
  last_status: "success",
  total: 1,
  history: [
    {
      id: 9,
      job_name: "daily_sync_pipeline",
      trigger_type: "scheduled",
      status: "success",
      started_at: "2026-12-24T07:35:00+00:00",
      finished_at: "2026-12-24T07:35:02+00:00",
      duration_ms: 2100,
      records_added: 3,
      records_updated: 1,
      error_message: null,
      details_json: { attempts: 1 },
    },
  ],
};

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("Phase T /system auto sync card", () => {
  it("renders status, cron, realtime mode and history; triggers manual run", async () => {
    const calls: string[] = [];
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string) => {
        calls.push(url);
        if (url.includes("/api/v1/system/sync-status")) return jsonResponse(statusBody);
        if (url.includes("/api/v1/system/auto-sync/run")) {
          return jsonResponse({ message: "盘后同步流水线执行成功", status: "success", run: null });
        }
        return jsonResponse({});
      }),
    );
    render(<AutoSyncStatusCard />);
    await waitFor(() =>
      expect(screen.getByTestId("auto-sync-enabled-badge")).toHaveTextContent("已启用"),
    );
    expect(screen.getByTestId("auto-sync-cron")).toHaveTextContent("35 15 * * 1-5");
    expect(screen.getByTestId("auto-sync-next-run")).toHaveTextContent("2026-12-25");
    expect(screen.getByTestId("realtime-mode-badge")).toHaveTextContent("直连（Direct）");
    expect(screen.getByTestId("auto-sync-row-9")).toHaveTextContent("success");
    expect(screen.getByTestId("auto-sync-row-9")).toHaveTextContent("2100");

    fireEvent.click(screen.getByTestId("auto-sync-run-button"));
    await waitFor(() =>
      expect(screen.getByTestId("auto-sync-notice")).toHaveTextContent("执行成功"),
    );
    expect(calls.some((u) => u.includes("/api/v1/system/auto-sync/run"))).toBe(true);
    expect(calls.filter((u) => u.includes("/api/v1/system/sync-status")).length).toBeGreaterThanOrEqual(2);
  });
});
