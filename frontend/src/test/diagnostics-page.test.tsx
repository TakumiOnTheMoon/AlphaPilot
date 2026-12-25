import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import DiagnosticsPage from "@/app/diagnostics/page";

function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status });
}

const summary = {
  alembic_revision: "0022_request_metrics_and_alerts",
  db_latency_ms: 1.23,
  db_reachable: true,
  table_counts: [
    { table: "symbol_analytics_snapshots", row_count: 3 },
    { table: "alert_cooldowns", row_count: 2 },
    { table: "sync_job_runs", row_count: 5 },
    { table: "system_runtime_events", row_count: 1 },
  ],
  sync_24h: {
    window: "24h",
    total_runs: 4,
    success_runs: 3,
    success_rate_pct: 75,
    avg_duration_ms: 120.5,
    last_failure_message: "timeout",
    last_failure_at: "2026-07-01T00:00:00Z",
  },
  sync_7d: {
    window: "7d",
    total_runs: 10,
    success_runs: 9,
    success_rate_pct: 90,
    avg_duration_ms: 110,
    last_failure_message: null,
    last_failure_at: null,
  },
  cooldown_backend: "memory",
  active_cooldown_keys: 2,
  recent_events: [
    {
      id: 1,
      event_type: "slow_request",
      severity: "warning",
      source: "http",
      message: "GET /api/v1/x 耗时 800ms",
      payload: {},
      created_at: "2026-07-01T01:00:00Z",
    },
  ],
  recent_event_count: 1,
  notice: "轻量自闭环运维诊断",
};

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("Phase Y diagnostics page", () => {
  it("renders summary cards, events and performs cleanup with confirmation", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.includes("/api/v1/system/diagnostics/cleanup") && init?.method === "POST") {
        return jsonResponse({
          expired_cooldowns_removed: 2,
          old_events_removed: 1,
          retention_days: 30,
          notice: "轻量自闭环运维诊断",
        });
      }
      if (url.includes("/api/v1/research/analytics/leaderboard")) {
        return jsonResponse({
          sort_by: "trend_score",
          order: "desc",
          tag: null,
          limit: 50,
          total: 0,
          items: [],
          notice: "诊断",
        });
      }
      if (url.includes("/api/v1/system/diagnostics/events")) {
        return jsonResponse({
          items: summary.recent_events,
          total: 1,
          limit: 20,
          offset: 0,
          next_offset: null,
          severity: null,
          source: null,
          event_type: null,
          notice: "轻量自闭环运维诊断",
        });
      }
      if (url.includes("/api/v1/system/diagnostics/jobs")) {
        return jsonResponse({
          items: [],
          total: 0,
          limit: 10,
          offset: 0,
          job_name: null,
          status: null,
          notice: "轻量自闭环运维诊断",
        });
      }
      if (url.includes("/api/v1/system/diagnostics/summary")) {
        return jsonResponse(summary);
      }
      if (url.includes("/api/v1/auth/me")) {
        return jsonResponse({ auth_required: false, authenticated: false });
      }
      return jsonResponse({});
    });
    vi.stubGlobal("fetch", fetchMock);

    render(<DiagnosticsPage />);
    await waitFor(() => expect(screen.getByText("运维诊断")).toBeInTheDocument());
    await waitFor(() =>
      expect(screen.getByTestId("diagnostics-events-table")).toBeInTheDocument(),
    );
    expect(screen.getByText("0022_request_metrics_and_alerts")).toBeInTheDocument();
    expect(screen.getByText("memory")).toBeInTheDocument();
    expect(screen.getByTestId("diagnostics-events-table")).toHaveTextContent("slow_request");

    // Click cleanup -> confirmation appears -> confirm -> notice shows counts.
    fireEvent.click(screen.getByTestId("diagnostics-cleanup"));
    expect(screen.getByTestId("diagnostics-cleanup-confirm")).toBeInTheDocument();
    fireEvent.click(screen.getByTestId("diagnostics-cleanup-confirm-yes"));
    await waitFor(() =>
      expect(screen.getByTestId("diagnostics-notice")).toHaveTextContent("2"),
    );
  });
});
