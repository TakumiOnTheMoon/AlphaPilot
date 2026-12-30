import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import DonutSpotlight from "@/components/DonutSpotlight";
import FactorRadarChart from "@/components/FactorRadarChart";
import InlineActionBar from "@/components/InlineActionBar";
import LeaderboardFlip from "@/components/LeaderboardFlip";
import LiquidStepper from "@/components/LiquidStepper";
import SplitFlapValue from "@/components/SplitFlapValue";
import StatusIsland from "@/components/StatusIsland";
import { DURATIONS_MS } from "@/lib/motion";

vi.mock("next/link", () => ({
  default: ({ href, children, ...rest }: { href: string; children: React.ReactNode }) => (
    <a href={href} onClick={(e) => e.preventDefault()} {...rest}>{children}</a>
  ),
}));

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

function stubMatchMedia(reduced: boolean) {
  vi.stubGlobal("matchMedia", (query: string) => ({
    matches: query.includes("reduced-motion") ? reduced : false,
    media: query,
    addEventListener: () => undefined,
    removeEventListener: () => undefined,
    addListener: () => undefined,
    removeListener: () => undefined,
  }));
}

describe("U24 LiquidStepper", () => {
  it("shows fluid running steps and collapses on toggle", () => {
    stubMatchMedia(false);
    render(
      <LiquidStepper
        label="正在计算…"
        steps={[
          { key: "a", label: "加载数据", state: "done" },
          { key: "b", label: "计算评分", state: "active" },
          { key: "c", label: "生成榜单", state: "pending" },
        ]}
      />,
    );
    const pill = screen.getByTestId("liquid-stepper");
    expect(pill).toHaveClass("ap-glass-pill");
    expect(pill).toHaveAttribute("data-status", "running");
    expect(pill).toHaveAttribute("data-expanded", "true");
    expect(Number(pill.getAttribute("data-progress"))).toBeGreaterThan(0);
    expect(screen.getByTestId("liquid-stepper-progress")).toHaveClass("ap-fluid-bar");
    expect(screen.getByTestId("liquid-stepper-step-a")).toHaveAttribute("data-step-state", "done");
    expect(screen.getByTestId("liquid-stepper-step-b")).toHaveAttribute("data-step-state", "active");
    expect(screen.getByTestId("liquid-stepper-toggle")).toHaveAttribute("aria-expanded", "true");
    fireEvent.click(screen.getByTestId("liquid-stepper-toggle"));
    expect(pill).toHaveAttribute("data-expanded", "false");
    expect(screen.getByTestId("liquid-stepper-steps")).toHaveAttribute("data-open", "false");
  });

  it("collapses to a single completed capsule and re-expands on click", () => {
    stubMatchMedia(false);
    const { rerender } = render(
      <LiquidStepper label="正在分析…" steps={[{ key: "a", label: "汇总" }]} />,
    );
    rerender(
      <LiquidStepper status="done" elapsedMs={2800} steps={[{ key: "a", label: "汇总" }]} />,
    );
    const pill = screen.getByTestId("liquid-stepper");
    expect(pill).toHaveAttribute("data-status", "done");
    expect(pill).toHaveAttribute("data-expanded", "false");
    expect(pill).toHaveAttribute("data-progress", "100");
    expect(screen.getByTestId("liquid-stepper-status")).toHaveTextContent("已完成 · 2.8s");
    fireEvent.click(screen.getByTestId("liquid-stepper-toggle"));
    expect(pill).toHaveAttribute("data-expanded", "true");
    expect(screen.getByText("汇总")).toBeInTheDocument();
  });

  it("disables fluid animations under reduced motion", () => {
    stubMatchMedia(true);
    render(
      <LiquidStepper label="正在分析…" steps={[{ key: "a", label: "汇总", state: "active" }]} />,
    );
    expect(screen.getByTestId("liquid-stepper")).toHaveAttribute("data-reduced-motion", "true");
    expect(screen.getByTestId("liquid-stepper-progress")).not.toHaveClass("ap-fluid-bar");
    expect(document.querySelectorAll(".ap-thinking-dot")).toHaveLength(0);
  });
});

describe("U24 InlineActionBar", () => {
  it("shows emerald completion glow after an action succeeds", async () => {
    vi.useFakeTimers();
    stubMatchMedia(false);
    const onCopy = vi.fn(async () => undefined);
    render(
      <InlineActionBar
        actions={[
          { key: "copy", label: "复制", doneLabel: "已复制", onRun: onCopy, testId: "bar-copy" },
          { key: "more", label: "精简", onRun: () => undefined, testId: "bar-more" },
        ]}
      />,
    );
    await act(async () => {
      fireEvent.click(screen.getByTestId("bar-copy"));
      await Promise.resolve();
    });
    expect(onCopy).toHaveBeenCalledTimes(1);
    expect(screen.getByTestId("bar-copy")).toHaveTextContent("已复制");
    expect(screen.getByTestId("inline-action-bar")).toHaveAttribute("data-completed", "true");
    expect(screen.getByTestId("inline-action-bar")).toHaveAttribute("data-active", "true");
    act(() => vi.advanceTimersByTime(DURATIONS_MS.success + 50));
    expect(screen.getByTestId("inline-action-bar")).toHaveAttribute("data-completed", "false");
  });

  it("supports wrapper children mode and reduced-motion", () => {
    stubMatchMedia(true);
    render(<InlineActionBar completed><button type="button">快捷</button></InlineActionBar>);
    expect(screen.getByTestId("inline-action-bar")).toHaveAttribute("data-completed", "true");
    expect(screen.getByTestId("inline-action-bar")).toHaveAttribute("data-reduced-motion", "true");
    expect(screen.getByText("快捷")).toBeInTheDocument();
  });
});

describe("U24 StatusIsland", () => {
  it("expands on alert and links to /alerts, silent links to /system", () => {
    stubMatchMedia(false);
    const { rerender } = render(
      <StatusIsland state={{ mode: "silent", summary: "离线研究模式", href: "/system" }} />,
    );
    expect(screen.getByTestId("status-island")).toHaveAttribute("data-expanded", "false");
    expect(screen.getByTestId("status-island-link")).toHaveAttribute("href", "/system");
    expect(screen.getByTestId("status-island-details")).toHaveAttribute("data-open", "false");

    rerender(
      <StatusIsland state={{ mode: "alert", summary: "3 条未读告警", href: "/alerts" }} />,
    );
    expect(screen.getByTestId("status-island")).toHaveAttribute("data-expanded", "true");
    expect(screen.getByTestId("status-island-summary")).toHaveTextContent("3 条未读告警");
    expect(screen.getByTestId("status-island-link")).toHaveAttribute("href", "/alerts");
    expect(screen.getByTestId("status-island-details")).toHaveAttribute("data-open", "true");
    fireEvent.click(screen.getByTestId("status-island-link"));
  });

  it("auto-detects unread alerts from API and respects reduced motion", async () => {
    stubMatchMedia(true);
    vi.stubGlobal("fetch", vi.fn(async (url: string) => {
      const body = String(url).includes("/auth/me")
        ? { auth_required: false, authenticated: false }
        : String(url).includes("/alerts/events")
          ? { items: [], total: 2, limit: 1, offset: 0 }
          : {};
      return new Response(JSON.stringify(body), { status: 200 });
    }));
    render(<StatusIsland />);
    await waitFor(() => expect(screen.getByTestId("status-island")).toHaveAttribute("data-mode", "alert"));
    expect(screen.getByTestId("status-island")).toHaveAttribute("data-reduced-motion", "true");
    expect(screen.getByTestId("status-island-link")).toHaveAttribute("href", "/alerts");
  });
});

describe("U24 LeaderboardFlip / FactorRadarChart / DonutSpotlight / SplitFlapValue", () => {
  const axes5 = [
    { key: "momentum", label: "动量", value: 80 },
    { key: "trend", label: "趋势", value: 60 },
    { key: "volume", label: "量能", value: 40 },
    { key: "low_volatility", label: "低波", value: 90 },
    { key: "composite", label: "综合", value: 70 },
  ];

  it("FLIP wrapper preserves row order and orderKey updates", () => {
    stubMatchMedia(false);
    vi.spyOn(HTMLElement.prototype, "getBoundingClientRect").mockImplementation(function (this: HTMLElement) {
      return { top: this.dataset.flipKey === "2" ? 20 : 60, bottom: 0, left: 0, right: 0, width: 0, height: 0, x: 0, y: 0, toJSON: () => ({}) } as DOMRect;
    });
    const { rerender } = render(
      <table>
        <LeaderboardFlip as="tbody" orderKey="1,2" data-testid="flip-body">
          <tr data-flip-key="1"><td>甲</td></tr>
          <tr data-flip-key="2"><td>乙</td></tr>
        </LeaderboardFlip>
      </table>,
    );
    expect(screen.getByTestId("flip-body")).toHaveAttribute("data-flip-order", "1,2");
    rerender(
      <table>
        <LeaderboardFlip as="tbody" orderKey="2,1" data-testid="flip-body">
          <tr data-flip-key="2"><td>乙</td></tr>
          <tr data-flip-key="1"><td>甲</td></tr>
        </LeaderboardFlip>
      </table>,
    );
    expect(screen.getByTestId("flip-body")).toHaveAttribute("data-flip-order", "2,1");
  });

  it("morphs 5-axis radar polygon and highlights hovered vertex", async () => {
    stubMatchMedia(false);
    const { rerender } = render(<FactorRadarChart axes={axes5} score={70} />);
    const polygon = screen.getByTestId("factor-radar-chart-polygon");
    const initial = polygon.getAttribute("points");
    expect(initial?.split(" ")).toHaveLength(5);
    expect(screen.getByRole("img", { name: "五维因子雷达" })).toBeInTheDocument();
    fireEvent.mouseEnter(screen.getByTestId("factor-radar-chart-vertex-momentum"));
    expect(screen.getByRole("img").getAttribute("aria-label")).toContain("动量");
    rerender(
      <FactorRadarChart
        axes={axes5.map((a) => (a.key === "momentum" ? { ...a, value: 20 } : a))}
        score={55}
      />,
    );
    await waitFor(() => expect(polygon.getAttribute("points")).not.toBe(initial));
  });


  it("spotlights donut slice on hover and renders empty state", () => {
    stubMatchMedia(false);
    render(
      <DonutSpotlight
        segments={[
          { key: "1", label: "浦发银行", value: 75, amount: 7500 },
          { key: "2", label: "平安银行", value: 25, amount: 2500 },
        ]}
        data-testid="portfolio-donut"
      />,
    );
    expect(screen.getByTestId("portfolio-donut-center-pct")).toHaveTextContent("100.00");
    fireEvent.mouseEnter(screen.getByTestId("portfolio-donut-slice-1"));
    expect(screen.getByTestId("portfolio-donut-slice-1")).toHaveAttribute("data-active", "true");
    expect(screen.getByTestId("portfolio-donut-slice-2")).toHaveAttribute("opacity", "0.28");
    expect(screen.getByTestId("portfolio-donut-center-pct")).toHaveTextContent("75.0%");
    expect(screen.getByTestId("portfolio-donut-center-amount")).toHaveTextContent("7500.00");
    fireEvent.mouseLeave(screen.getByTestId("portfolio-donut-slice-1"));
    render(<DonutSpotlight segments={[]} data-testid="donut-empty" />);
    expect(screen.getByTestId("donut-empty")).toHaveTextContent("暂无持仓分布数据");
  });

  it("flaps only changed digits and skips animation under reduced motion", () => {
    stubMatchMedia(false);
    const { rerender } = render(<SplitFlapValue value="42" data-testid="flap" />);
    expect(screen.getByTestId("flap")).toHaveTextContent("42");
    rerender(<SplitFlapValue value="48" data-testid="flap" />);
    expect(screen.getByTestId("flap")).toHaveAttribute("data-flipping", "true");
    expect(document.querySelectorAll(".ap-flap-in")).toHaveLength(1);

    stubMatchMedia(true);
    const { rerender: rerenderReduced } = render(<SplitFlapValue value="10" data-testid="flap-r" />);
    rerenderReduced(<SplitFlapValue value="18" data-testid="flap-r" />);
    expect(screen.getByTestId("flap-r")).toHaveAttribute("data-reduced-motion", "true");
    expect(screen.getByTestId("flap-r")).toHaveAttribute("data-flipping", "false");
    expect(screen.getByTestId("flap-r").querySelectorAll(".ap-flap-in")).toHaveLength(0);
  });

  it("renders reduced-motion radar without animation", () => {
    stubMatchMedia(true);
    render(<FactorRadarChart axes={axes5} score={70} data-testid="radar-r" />);
    expect(screen.getByTestId("radar-r")).toHaveAttribute("data-reduced-motion", "true");
    expect(screen.getByTestId("radar-r-polygon").getAttribute("points")?.split(" ")).toHaveLength(5);
  });
});

