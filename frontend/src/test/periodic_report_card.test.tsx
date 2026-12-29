import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import PeriodicReportCard from "@/components/PeriodicReportCard";

const weekly = {
  period: "weekly",
  title: "AlphaPilot 组合周期复盘周报（2026-12-27）",
  as_of: "2026-12-27",
  sections: { overview: ["- 总收益：12.40%"] },
  markdown_report: "# AlphaPilot 组合周期复盘周报（2026-12-27）\n## 周期概览\n- 总收益：12.40%",
  notice: "研究辅助",
  symbols: [],
  components: {},
  dispatch_results: [],
};

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("U18 periodic review report card", () => {
  it("toggles weekly/monthly, copies, downloads and pushes", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      const body = String(init?.body ?? "");
      if (url.includes("/reports/periodic/preview")) {
        const period = body.includes("monthly") ? "monthly" : "weekly";
        return new Response(JSON.stringify({ ...weekly, period, markdown_report: weekly.markdown_report.replace("周报", period === "monthly" ? "月报" : "周报") }), { status: 200 });
      }
      if (url.includes("/reports/periodic/export.md")) return new Response("# 月报", { status: 200 });
      if (url.includes("/notifications/dispatch")) return new Response(JSON.stringify({ results: [{ channel: "feishu", ok: true, status_code: 200, error_code: null, duration_ms: 5 }], message: { title: "复盘", preview: "" }, notice: "" }), { status: 200 });
      return new Response("{}", { status: 200 });
    });
    vi.stubGlobal("fetch", fetchMock);
    const writeText = vi.fn(async () => undefined);
    vi.stubGlobal("navigator", { ...navigator, clipboard: { writeText } });
    render(<PeriodicReportCard />);

    await waitFor(() => expect(screen.getByTestId("periodic-report-preview")).toHaveTextContent("周报"));
    fireEvent.click(screen.getByTestId("periodic-report-monthly"));
    await waitFor(() => expect(screen.getByTestId("periodic-report-preview")).toHaveTextContent("月报"));

    fireEvent.click(screen.getByTestId("periodic-copy"));
    await waitFor(() => expect(writeText).toHaveBeenCalled());
    expect(screen.getByTestId("periodic-copy")).toHaveAttribute("data-copied", "true");
    expect(screen.getByTestId("periodic-copy-done")).toBeInTheDocument();
    fireEvent.click(screen.getByTestId("periodic-download"));
    await waitFor(() => expect(screen.getByTestId("periodic-notice")).toHaveTextContent("已下载"));
    fireEvent.click(screen.getByTestId("periodic-push"));
    await waitFor(() => expect(screen.getByTestId("periodic-notice")).toHaveTextContent("已推送"));
    expect(fetchMock.mock.calls.some((c) => String(c[0]).includes("/reports/periodic/export.md"))).toBe(true);
  });
});
