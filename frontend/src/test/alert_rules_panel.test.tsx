import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import AlertRulesPanel from "@/components/AlertRulesPanel";

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("U16 sentinel alert rules panel", () => {
  it("renders threshold cards, runs dry-run, shows severity badges and pushes digest", async () => {
    const evalResponse = {
      as_of: "2026-12-27T08:00:00+00:00",
      evaluated_count: 5,
      triggers: [
        { rule_id: "regime_shift", severity: "critical", title: "市场状态切换", summary: "由 bull_low_vol 切换至 bear_high_vol", metric_value: 1, threshold: 1, cooldown_key: "sentinel:regime_shift:bear_high_vol" },
        { rule_id: "portfolio_drift", severity: "warning", title: "持仓偏离预警：A", summary: "偏离 8%", metric_value: 0.08, threshold: 0.05, cooldown_key: "sentinel:portfolio_drift:A" },
      ],
      markdown_summary: "## AlphaPilot 哨兵预警摘要\n- [critical] 市场状态切换",
      cooldown_status: [],
      notice: "只读",
    };
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.includes("/alerts/sentinel/evaluate")) {
        expect(String(init?.body ?? "")).toContain('"drift_threshold":0.08');
        return new Response(JSON.stringify(evalResponse), { status: 200 });
      }
      if (url.includes("/notifications/dispatch")) {
        return new Response(JSON.stringify({ results: [], message: { title: "AlphaPilot 哨兵预警摘要", preview: "" }, notice: "" }), { status: 200 });
      }
      return new Response("{}", { status: 200 });
    });
    vi.stubGlobal("fetch", fetchMock);
    const store = new Map<string, string>();
    vi.stubGlobal("localStorage", {
      getItem: (k: string) => store.get(k) ?? null,
      setItem: (k: string, v: string) => store.set(k, v),
    });
    render(<AlertRulesPanel />);

    expect(screen.getByTestId("sentinel-threshold-drift_threshold")).toBeInTheDocument();
    fireEvent.change(screen.getByTestId("sentinel-threshold-drift_threshold"), { target: { value: "0.08" } });
    expect(store.get("alphapilot.sentinel.thresholds.v1")).toContain("0.08");

    fireEvent.click(screen.getByTestId("sentinel-dry-run"));
    await waitFor(() => expect(screen.getByTestId("sentinel-trigger-list")).toBeInTheDocument());
    expect(screen.getByText("critical")).toBeInTheDocument();
    expect(screen.getByText("warning")).toBeInTheDocument();

    fireEvent.click(screen.getByTestId("sentinel-push-digest"));
    await waitFor(() => expect(screen.getByTestId("sentinel-notice")).toHaveTextContent("已推送"));
    expect(fetchMock.mock.calls.some((c) => String(c[0]).includes("/notifications/dispatch"))).toBe(true);
  });
});
