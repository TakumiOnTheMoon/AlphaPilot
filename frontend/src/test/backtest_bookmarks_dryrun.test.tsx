import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import BacktestBookmarks from "@/components/BacktestBookmarks";
import AlertDryRunPanel from "@/components/AlertDryRunPanel";

function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status });
}

afterEach(() => {
  vi.restoreAllMocks();
  window.localStorage?.clear();
  vi.unstubAllGlobals();
});

describe("F04 backtest bookmarks", () => {
  it("saves, applies, compares and deletes local bookmarks", async () => {
    const onApply = vi.fn();
    render(
      <BacktestBookmarks
        current={{ strategy: "MA_CROSS", params: { fast_window: 5, slow_window: 20 }, execution_model: "stateful_event" }}
        onApply={onApply}
      />,
    );
    fireEvent.click(screen.getByTestId("bookmarks-toggle"));
    expect(screen.getByTestId("bookmarks-empty")).toBeInTheDocument();

    fireEvent.change(screen.getByTestId("bookmark-name"), { target: { value: "MA状态机" } });
    fireEvent.click(screen.getByTestId("bookmark-save"));
    await waitFor(() => expect(screen.queryByTestId("bookmarks-empty")).toBeNull());

    // Save a second bookmark to enable side-by-side comparison
    fireEvent.change(screen.getByTestId("bookmark-name"), { target: { value: "备用" } });
    fireEvent.click(screen.getByTestId("bookmark-save"));
    const compares = screen.getAllByTestId(/bookmark-compare-/);
    fireEvent.click(compares[0]);
    fireEvent.click(compares[1]);
    await waitFor(() => expect(screen.getByTestId("bookmark-compare-panel")).toBeInTheDocument());

    const applies = screen.getAllByTestId(/bookmark-apply-/);
    fireEvent.click(applies[0]);
    expect(onApply).toHaveBeenCalled();

    const deletes = screen.getAllByTestId(/bookmark-delete-/);
    fireEvent.click(deletes[0]);
    await waitFor(() => expect(screen.getAllByTestId(/bookmark-delete-/)).toHaveLength(1));
  });
});

describe("F04 alert dry-run preview", () => {
  it("previews hits without side effects", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = String(input);
        if (url.includes("/research/alerts/dry-run") && init?.method === "POST") {
          return jsonResponse({
            scanned_symbols: 2,
            rules_scanned: 3,
            would_trigger: 1,
            cooling_down: 1,
            notice: "只读模拟",
            items: [
              {
                rule_id: 1,
                rule_name: "价格上破",
                security_id: 1,
                code: "600000",
                name: "浦发",
                current_price: 12.34,
                in_cooldown: false,
                message: "价格上破：收盘 12.34 > 10.00",
                business_time: "2026-06-30",
              },
            ],
          });
        }
        return jsonResponse({});
      }),
    );
    render(<AlertDryRunPanel />);
    fireEvent.click(screen.getByTestId("dry-run-preview"));
    await waitFor(() => expect(screen.getByTestId("dry-run-table")).toBeInTheDocument());
    expect(screen.getByTestId("dry-run-summary")).toHaveTextContent("预计触发 1 条");
    expect(screen.getByTestId("dry-run-table")).toHaveTextContent("12.34");
  });
});
