import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

const pushSpy = vi.hoisted(() => vi.fn());

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: pushSpy }),
  usePathname: () => "/",
}));

import CommandPalette from "@/components/CommandPalette";

function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status });
}

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  pushSpy.mockReset();
});

function stubFetch() {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string) => {
      if (url.includes("/api/v1/backtest/presets")) {
        return jsonResponse([
          {
            id: 3,
            name: "均线默认",
            mode: "single",
            strategy_type: "MA_CROSS",
            params_json: { fast_window: 5, slow_window: 20 },
            symbols_json: [1],
            created_at: "2026-01-01T00:00:00Z",
          },
        ]);
      }
      if (url.includes("/api/v1/digest/list")) {
        return jsonResponse({
          items: [{ id: 1, trade_date: "2026-06-30", title: "日报", summary: "", sections: [], warnings: [], market_snapshot: {}, portfolio_snapshot: {}, alert_snapshot: {}, evidence_refs: [], data_source: "mock", generated_at: "2026-06-30T00:00:00Z" }],
          total: 1,
          limit: 1,
          offset: 0,
        });
      }
      if (url.includes("/api/v1/market/search")) {
        return jsonResponse({
          query: "600",
          total: 1,
          limit: 10,
          items: [
            {
              security_id: 1,
              code: "600000",
              exchange: "SH",
              name: "浦发银行",
              security_type: "stock",
              industry: "银行",
              latest_close: 10,
              latest_trade_date: "2026-06-30",
              change_pct: 1,
              quality_status: "ok",
            },
          ],
        });
      }
      return jsonResponse({});
    }),
  );
}

describe("Phase S command palette", () => {
  it("opens with Cmd/Ctrl+K, searches local stocks and navigates on Enter", async () => {
    stubFetch();
    render(<CommandPalette />);
    expect(screen.queryByTestId("command-palette")).toBeNull();
    act(() => {
      window.dispatchEvent(new KeyboardEvent("keydown", { key: "k", metaKey: true }));
    });
    await waitFor(() => expect(screen.getByTestId("command-palette")).toBeInTheDocument());
    const glassPanel = screen.getByTestId("command-palette").querySelector(".ap-glass") as HTMLElement;
    expect(glassPanel).not.toBeNull();
    expect(screen.getByTestId("command-input").closest(".ap-glow-ring")).not.toBeNull();
    fireEvent.focus(screen.getByTestId("command-input"));
    expect(screen.getByTestId("command-input").closest(".ap-glow-ring")).toHaveAttribute("data-active", "true");
    fireEvent.blur(screen.getByTestId("command-input"));
    expect(screen.getByTestId("command-input").closest(".ap-glow-ring")).not.toHaveAttribute("data-active");
    fireEvent.mouseMove(glassPanel, { clientX: 120, clientY: 40 });
    expect(glassPanel.style.getPropertyValue("--ap-glass-x")).toBe("120px");
    expect(screen.getByTestId("command-item-page-watchlist")).toBeInTheDocument();
    await waitFor(() => expect(screen.getByTestId("command-item-preset-3")).toBeInTheDocument());

    fireEvent.change(screen.getByTestId("command-input"), { target: { value: "600" } });
    await waitFor(() => expect(screen.getByTestId("command-item-stock-1")).toBeInTheDocument());
    fireEvent.keyDown(screen.getByTestId("command-input"), { key: "Enter" });
    expect(pushSpy).toHaveBeenCalledWith("/securities/1");
    expect(screen.queryByTestId("command-palette")).toBeNull();
  });

  it("opens from the topbar event and closes with ESC", async () => {
    stubFetch();
    render(<CommandPalette />);
    act(() => {
      window.dispatchEvent(new Event("alphapilot:command"));
    });
    await waitFor(() => expect(screen.getByTestId("command-palette")).toBeInTheDocument());
    fireEvent.change(screen.getByTestId("command-input"), { target: { value: "zzzz-no-match" } });
    expect(screen.getByTestId("command-empty")).toBeInTheDocument();
    fireEvent.keyDown(window, { key: "Escape" });
    await waitFor(() => expect(screen.queryByTestId("command-palette")).toBeNull());
  });

  it("shows quick navigation group and jumps to /diagnostics via keyboard", async () => {
    stubFetch();
    render(<CommandPalette />);
    act(() => {
      window.dispatchEvent(new KeyboardEvent("keydown", { key: "k", metaKey: true }));
    });
    await waitFor(() => expect(screen.getByTestId("command-quick-group")).toBeInTheDocument());
    expect(screen.getByTestId("command-item-page-backtest")).toBeInTheDocument();
    expect(screen.getByTestId("command-item-page-diagnostics")).toBeInTheDocument();

    fireEvent.change(screen.getByTestId("command-input"), { target: { value: "运维诊断" } });
    await waitFor(() =>
      expect(screen.getByTestId("command-item-page-diagnostics")).toBeInTheDocument(),
    );
    fireEvent.keyDown(screen.getByTestId("command-input"), { key: "ArrowDown" });
    fireEvent.keyDown(screen.getByTestId("command-input"), { key: "ArrowUp" });
    fireEvent.keyDown(screen.getByTestId("command-input"), { key: "Enter" });
    expect(pushSpy).toHaveBeenCalledWith("/diagnostics");
    expect(screen.queryByTestId("command-palette")).toBeNull();

    act(() => {
      window.dispatchEvent(new KeyboardEvent("keydown", { key: "k", metaKey: true }));
    });
    await waitFor(() => expect(screen.getByTestId("command-palette")).toBeInTheDocument());
    fireEvent.keyDown(window, { key: "Escape" });
    await waitFor(() => expect(screen.queryByTestId("command-palette")).toBeNull());
  });
});
