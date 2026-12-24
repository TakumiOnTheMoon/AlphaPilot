import { render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { Nav } from "@/components/Nav";
import SystemHealthPage from "@/app/system/page";

vi.mock("next/navigation", () => ({ usePathname: () => "/" }));

function jsonResponse(body: unknown) {
  return new Response(JSON.stringify(body), { status: 200 });
}

function dataSource(mode: string, lastSync: Record<string, unknown> | null = null) {
  return {
    provider: mode,
    is_mock: mode === "mock",
    usage_boundary: mode === "mock" ? null : "Personal research / non-commercial only",
    akshare_installed: mode !== "mock",
    provider_healthy: true,
    provider_message: "ok",
    sync_enabled: mode !== "mock",
    scheduler_enabled: mode !== "mock",
    sync_cron: "30 16 * * 1-5",
    request_interval_sec: 2,
    adjust: "none",
    lookback_days: 30,
    cooldown_sec: 60,
    last_sync: lastSync,
  };
}

function stub(provider: Record<string, unknown>, mode: string) {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string) => {
      if (url.includes("/api/v1/alerts/events")) return jsonResponse({ items: [], total: 0, limit: 1, offset: 0 });
      if (url.includes("/api/v1/mcp/tools")) {
        return jsonResponse({
          read_only: true, no_trading: true, no_shell: true, safety_boundary: "只读白名单",
          forbidden_capabilities: [], tools: [],
        });
      }
      if (url.includes("/api/v1/system/data-source")) {
        return jsonResponse(dataSource(mode));
      }
      if (url.includes("/api/v1/data-health")) {
        return jsonResponse({
          mock_data: mode === "mock",
          active_provider_mode: mode,
          provider,
          job_runs: [],
          quality_alert_count: 0,
          conflict_count: 0,
          latest_disclosed_at: null,
          stock_count: 15,
          trusted_bar_count: 1800,
          quality_ok_pct: 99.5,
          analysis_ready_symbols: 12,
          latest_trade_date: "2026-06-30",
        });
      }
      return jsonResponse({});
    }),
  );
}

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("dynamic data source indicator", () => {
  it("shows Mock offline badge for mock provider", async () => {
    stub({ name: "mock", healthy: true, message: "mock provider", is_mock: true }, "mock");
    render(<Nav />);
    await waitFor(() =>
      expect(screen.getByTestId("provider-badge")).toHaveTextContent("Mock 离线数据"),
    );
  });

  it("shows AKShare real-research badge for opt-in provider", async () => {
    stub(
      {
        name: "akshare",
        healthy: true,
        message: "AKShare (Personal Research / Non-Commercial only)",
        is_mock: false,
        usage_boundary: "Personal research / non-commercial only",
        capabilities: { name: "akshare", daily_bars: true, realtime: false },
        diagnostics: { calls: 0, failures: 0, last_error: null },
      },
      "akshare",
    );
    render(<Nav />);
    await waitFor(() =>
      expect(screen.getByTestId("provider-badge")).toHaveTextContent("AKShare 实盘研究"),
    );
  });

  it("renders capabilities, risk notice and sync controls on /system", async () => {
    stub(
      {
        name: "akshare",
        healthy: true,
        message: "AKShare (Personal Research / Non-Commercial only)",
        is_mock: false,
        usage_boundary: "Personal research / non-commercial only",
        capabilities: { name: "akshare", daily_bars: true, realtime: false },
        diagnostics: { calls: 2, failures: 0, last_error: null },
      },
      "akshare",
    );
    render(<SystemHealthPage />);
    await waitFor(() => expect(screen.getByTestId("provider-capabilities")).toBeInTheDocument());
    expect(screen.getByText("daily_bars=true")).toBeInTheDocument();
    expect(screen.getAllByText(/Personal research \/ non-commercial only/).length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText(/不覆盖已有记录、不伪造数据/)).toBeInTheDocument();
    expect(screen.getByText(/calls=2/)).toBeInTheDocument();
    expect(screen.getByTestId("analysis-readiness")).toHaveTextContent("99.50%");
    expect(screen.getByTestId("analysis-readiness")).toHaveTextContent("可分析标的 (≥61 日)");
    expect(screen.getByTestId("analysis-readiness")).toHaveTextContent("2026-06-30");
    await waitFor(() =>
      expect(screen.getByTestId("data-source-badge")).toHaveTextContent("AKShare 实盘研究"),
    );
    expect(screen.getByTestId("sync-now-button")).toBeInTheDocument();
  });
});
