import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import DiagnosticsPage from "@/app/diagnostics/page";

function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status });
}

const summary = {
  alembic_revision: "0022_request_metrics_and_alerts",
  db_latency_ms: 0.9,
  db_reachable: true,
  table_counts: [{ table: "system_runtime_events", row_count: 2 }],
  sync_24h: { window: "24h", total_runs: 0, success_runs: 0, success_rate_pct: null, avg_duration_ms: null, last_failure_message: null, last_failure_at: null },
  sync_7d: { window: "7d", total_runs: 0, success_runs: 0, success_rate_pct: null, avg_duration_ms: null, last_failure_message: null, last_failure_at: null },
  cooldown_backend: "memory",
  active_cooldown_keys: 0,
  recent_events: [
    { id: 1, event_type: "slow_request", severity: "warning", source: "http", message: "GET /x 800ms", payload: {}, created_at: "2026-07-01T01:00:00Z" },
  ],
  recent_event_count: 1,
  notice: "诊断",
};

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("U01 diagnostics UX", () => {
  it("shows dry-run preview counts before confirming cleanup and severity micro-badges", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.includes("dry_run=true") && init?.method === "POST") {
        return jsonResponse({
          status: "dry_run",
          expired_cooldowns_removed: 3,
          old_events_removed: 7,
          retention_days: 30,
          notice: "诊断",
        });
      }
      if (url.includes("/api/v1/system/diagnostics/cleanup") && init?.method === "POST") {
        return jsonResponse({
          status: "success",
          expired_cooldowns_removed: 3,
          old_events_removed: 7,
          retention_days: 30,
          notice: "诊断",
        });
      }
      if (url.includes("/api/v1/system/diagnostics/summary")) return jsonResponse(summary);
      if (url.includes("/api/v1/auth/me")) return jsonResponse({ auth_required: false, authenticated: false });
      return jsonResponse({});
    });
    vi.stubGlobal("fetch", fetchMock);

    render(<DiagnosticsPage />);
    await waitFor(() => expect(screen.getByTestId("diagnostics-events-table")).toBeInTheDocument());
    // severity micro-badge rendered
    expect(screen.getByTestId("diagnostics-events-table")).toHaveTextContent("warning");
    // preview dry-run
    fireEvent.click(screen.getByTestId("diagnostics-cleanup-preview"));
    await waitFor(() =>
      expect(screen.getByTestId("diagnostics-cleanup-confirm")).toHaveTextContent("过期冷却键 3 条"),
    );
    expect(screen.getByTestId("diagnostics-cleanup-confirm")).toHaveTextContent("超 30 天运行事件 7 条");
    // cancel resets preview
    fireEvent.click(screen.getByTestId("diagnostics-cleanup-confirm-no"));
    expect(screen.queryByTestId("diagnostics-cleanup-confirm")).not.toBeInTheDocument();
  });
});
