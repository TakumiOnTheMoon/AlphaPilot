import { act, fireEvent, render, screen } from "@testing-library/react";
import { useState } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import useReducedMotion from "@/hooks/useReducedMotion";
import { clamp01, cubicBezier, DURATIONS_MS, EASINGS, EASING_CSS } from "@/lib/motion";
import RollingNumber from "@/components/RollingNumber";
import ThinkingPill from "@/components/ThinkingPill";
import { MorphPill, TabGroup } from "@/components/Ui";

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

function stubMatchMedia(reduced: boolean) {
  let listener: ((event: MediaQueryListEvent) => void) | null = null;
  vi.stubGlobal("matchMedia", (query: string) => ({
    matches: query.includes("reduced-motion") ? reduced : false,
    media: query,
    addEventListener: (_: string, fn: (event: MediaQueryListEvent) => void) => {
      listener = fn;
    },
    removeEventListener: () => {
      listener = null;
    },
    addListener: (fn: (event: MediaQueryListEvent) => void) => {
      listener = fn;
    },
    removeListener: () => {
      listener = null;
    },
    dispatch: () => listener?.({ matches: reduced } as MediaQueryListEvent),
  }));
}

describe("U23 Bézier easing kernel", () => {
  it("matches CSS cubic-bezier endpoints and clamping", () => {
    const linear = cubicBezier(0, 0, 1, 1);
    expect(linear(0)).toBe(0);
    expect(linear(0.25)).toBeCloseTo(0.25, 5);
    expect(linear(0.5)).toBeCloseTo(0.5, 5);
    expect(linear(1)).toBe(1);
    expect(linear(-1)).toBe(0);
    expect(linear(2)).toBe(1);
    const symmetric = cubicBezier(0.42, 0, 0.58, 1);
    expect(symmetric(0.5)).toBeCloseTo(0.5, 4);
    expect(clamp01(Number.NaN)).toBe(0);
    expect(() => cubicBezier(1.2, 0, 0.5, 1)).toThrow(RangeError);
  });

  it("uses fast-start / long-settle curves tuned for a financial terminal", () => {
    expect(EASINGS.tick(0.2)).toBeGreaterThan(0.2);
    expect(EASINGS.layout(0.3)).toBeGreaterThan(0.3);
    expect(EASINGS.snap(0.5)).toBeGreaterThan(0.5);
    expect(DURATIONS_MS.micro).toBeLessThan(DURATIONS_MS.layout);
    expect(DURATIONS_MS.layout).toBeLessThan(DURATIONS_MS.tick);
    expect(EASING_CSS.layout).toBe("cubic-bezier(0.22, 1, 0.36, 1)");
  });

  it("tracks prefers-reduced-motion via useReducedMotion", () => {
    stubMatchMedia(true);
    function Probe() {
      const reduced = useReducedMotion();
      return <span data-testid="reduced">{String(reduced)}</span>;
    }
    render(<Probe />);
    expect(screen.getByTestId("reduced")).toHaveTextContent("true");
  });
});

describe("U23 RollingNumber (NumberFlow-inspired)", () => {
  it("keeps exact DOM text and rolls only changed digits on value updates", () => {
    vi.useFakeTimers();
    stubMatchMedia(false);
    const { rerender } = render(<RollingNumber value="12.34" />);
    expect(screen.getByText("12.34")).toBeInTheDocument();
    expect(document.querySelector("[data-rolling-overlay]")).toBeNull();

    rerender(<RollingNumber value="12.35" />);
    expect(screen.getByText("12.35")).toBeInTheDocument();
    const overlay = document.querySelector("[data-rolling-overlay]");
    expect(overlay).not.toBeNull();
    expect(overlay?.querySelector(".rolling-digit-out")?.getAttribute("data-prev")).toBe("4");
    expect(overlay?.querySelectorAll(".rolling-digit")).toHaveLength(1);

    act(() => vi.advanceTimersByTime(DURATIONS_MS.tick + 50));
    expect(document.querySelector("[data-rolling-overlay]")).toBeNull();
    expect(screen.getByText("12.35")).toBeInTheDocument();
  });

  it("skips digit animation under reduced motion", () => {
    stubMatchMedia(true);
    const { rerender } = render(<RollingNumber value={100} />);
    rerender(<RollingNumber value={200} />);
    expect(screen.getByText("200")).toBeInTheDocument();
    expect(document.querySelector("[data-rolling-overlay]")).toBeNull();
  });
});

describe("U23 TabGroup shared-element pill (Motion-inspired)", () => {
  it("slides one active pill and preserves tab semantics", () => {
    vi.spyOn(HTMLElement.prototype, "offsetLeft", "get").mockImplementation(function (this: HTMLElement) {
      return this.dataset.testid === "tab-b" ? 84 : 0;
    });
    vi.spyOn(HTMLElement.prototype, "offsetWidth", "get").mockImplementation(function (this: HTMLElement) {
      return this.dataset.testid === "tab-b" ? 72 : 60;
    });
    vi.spyOn(HTMLElement.prototype, "offsetTop", "get").mockReturnValue(4);
    vi.spyOn(HTMLElement.prototype, "offsetHeight", "get").mockReturnValue(30);

    function Harness() {
      const [tab, setTab] = useState<"a" | "b">("a");
      return <TabGroup tabs={[{ key: "a", label: "甲" }, { key: "b", label: "乙" }]} value={tab} onChange={setTab} ariaLabel="测试" />;
    }
    render(<Harness />);
    expect(screen.getByTestId("tab-a")).toHaveAttribute("aria-selected", "true");
    expect(screen.getByTestId("tab-active-pill")).toHaveStyle({ transform: "translateX(0px)", width: "60px" });

    fireEvent.click(screen.getByTestId("tab-b"));
    expect(screen.getByTestId("tab-b")).toHaveAttribute("aria-selected", "true");
    expect(screen.getByTestId("tab-a")).toHaveAttribute("aria-selected", "false");
    expect(screen.getByTestId("tab-active-pill")).toHaveStyle({ transform: "translateX(84px)", width: "72px" });
  });

  it("supports accentGlow on the soft-glass pill and reduced-motion opt-out", () => {
    stubMatchMedia(true);
    vi.spyOn(HTMLElement.prototype, "offsetLeft", "get").mockReturnValue(0);
    vi.spyOn(HTMLElement.prototype, "offsetWidth", "get").mockReturnValue(60);
    vi.spyOn(HTMLElement.prototype, "offsetTop", "get").mockReturnValue(4);
    vi.spyOn(HTMLElement.prototype, "offsetHeight", "get").mockReturnValue(30);
    render(
      <TabGroup
        tabs={[{ key: "a", label: "甲" }, { key: "b", label: "乙" }]}
        value="a"
        onChange={() => undefined}
        ariaLabel="重点切换"
        accentGlow
      />,
    );
    const pill = screen.getByTestId("tab-active-pill");
    expect(pill).toHaveClass("ap-pill-surface");
    expect(pill).toHaveAttribute("data-accent-glow", "true");
    expect(pill).toHaveAttribute("data-reduced-motion", "true");
  });
});

describe("U24 MorphPill soft-glass segmented toggle", () => {
  it("slides one accent pill and preserves aria-pressed semantics", () => {
    vi.spyOn(HTMLElement.prototype, "offsetLeft", "get").mockImplementation(function (this: HTMLElement) {
      return this.dataset.testid === "level-high" ? 56 : 0;
    });
    vi.spyOn(HTMLElement.prototype, "offsetWidth", "get").mockReturnValue(48);
    vi.spyOn(HTMLElement.prototype, "offsetTop", "get").mockReturnValue(2);
    vi.spyOn(HTMLElement.prototype, "offsetHeight", "get").mockReturnValue(24);

    function Harness() {
      const [level, setLevel] = useState<"low" | "high">("low");
      return (
        <MorphPill
          ariaLabel="风险档位"
          value={level}
          onChange={setLevel}
          options={[
            { key: "low", label: "稳健", testId: "level-low" },
            { key: "high", label: "进取", testId: "level-high" },
          ]}
        />
      );
    }
    render(<Harness />);
    expect(screen.getByTestId("level-low")).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByTestId("morph-pill-indicator")).toHaveClass("ap-pill-surface");
    expect(screen.getByTestId("morph-pill-indicator")).toHaveAttribute("data-accent-glow", "true");
    expect(screen.getByTestId("morph-pill-indicator")).toHaveStyle({ transform: "translateX(0px)" });

    fireEvent.click(screen.getByTestId("level-high"));
    expect(screen.getByTestId("level-high")).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByTestId("level-low")).toHaveAttribute("aria-pressed", "false");
    expect(screen.getByTestId("morph-pill-indicator")).toHaveStyle({ transform: "translateX(56px)" });
  });
});

describe("U24 ThinkingPill soft-glass collapse/expand", () => {
  it("shows expandable step checklist while running with done/active states", () => {
    stubMatchMedia(false);
    render(
      <ThinkingPill
        label="正在汇总证据链…"
        steps={[
          { key: "fetch", label: "请求行情", state: "done" },
          { key: "evidence", label: "汇总证据链", state: "active" },
          { key: "brief", label: "整理结论", state: "pending" },
        ]}
      />,
    );
    const pill = screen.getByTestId("thinking-pill");
    expect(pill).toHaveClass("ap-pill-surface");
    expect(pill).toHaveAttribute("data-status", "running");
    expect(pill).toHaveAttribute("data-expanded", "true");
    expect(screen.getByTestId("thinking-pill-status")).toHaveTextContent("正在汇总证据链…");
    expect(screen.getByTestId("thinking-pill-toggle")).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByTestId("thinking-pill-steps")).toHaveAttribute("data-open", "true");
    expect(screen.getByTestId("thinking-pill-step-fetch")).toHaveAttribute("data-step-state", "done");
    expect(screen.getByTestId("thinking-pill-step-evidence")).toHaveAttribute("data-step-state", "active");
    expect(screen.getByTestId("thinking-pill-step-brief")).toHaveAttribute("data-step-state", "pending");
    expect(pill.querySelectorAll(".ap-thinking-dot").length).toBeGreaterThan(0);

    fireEvent.click(screen.getByTestId("thinking-pill-toggle"));
    expect(pill).toHaveAttribute("data-expanded", "false");
    expect(screen.getByTestId("thinking-pill-steps")).toHaveAttribute("data-open", "false");
    expect(screen.getByTestId("thinking-pill-toggle")).toHaveAttribute("aria-expanded", "false");
  });

  it("collapses to a single-line done pill and re-expands on click", () => {
    stubMatchMedia(false);
    const { rerender } = render(
      <ThinkingPill status="running" label="正在分析…" steps={[{ key: "a", label: "加载数据" }]} />,
    );
    expect(screen.getByTestId("thinking-pill")).toHaveAttribute("data-status", "running");
    rerender(
      <ThinkingPill status="done" elapsedMs={2800} steps={[{ key: "a", label: "加载数据" }]} />,
    );
    expect(screen.getByTestId("thinking-pill")).toHaveAttribute("data-status", "done");
    expect(screen.getByTestId("thinking-pill")).toHaveAttribute("data-expanded", "false");
    expect(screen.getByTestId("thinking-pill-status")).toHaveTextContent("已完成 · 2.8s");
    expect(screen.getByTestId("thinking-pill-steps")).toHaveAttribute("data-open", "false");
    expect(screen.getByTestId("thinking-pill-step-a")).toHaveAttribute("data-step-state", "done");

    fireEvent.click(screen.getByTestId("thinking-pill-toggle"));
    expect(screen.getByTestId("thinking-pill")).toHaveAttribute("data-expanded", "true");
    expect(screen.getByTestId("thinking-pill-steps")).toHaveAttribute("data-open", "true");
    expect(screen.getByText("加载数据")).toBeInTheDocument();
  });

  it("disables flowing/dot animations under prefers-reduced-motion", () => {
    stubMatchMedia(true);
    render(
      <ThinkingPill
        status="running"
        label="正在分析…"
        steps={[{ key: "a", label: "加载数据", state: "active" }]}
      />,
    );
    const pill = screen.getByTestId("thinking-pill");
    expect(pill).toHaveAttribute("data-reduced-motion", "true");
    expect(pill.querySelectorAll(".ap-thinking-dot")).toHaveLength(0);
    fireEvent.click(screen.getByTestId("thinking-pill-toggle"));
    expect(pill).toHaveAttribute("data-expanded", "false");
    expect(screen.getByTestId("thinking-pill-steps")).toHaveAttribute("data-open", "false");
  });

  it("uses slightly overshooting spring curve for elastic pill glide", () => {
    expect(EASINGS.spring(0.35)).toBeGreaterThan(0.35);
    expect(EASING_CSS.spring).toBe("cubic-bezier(0.22, 1.2, 0.36, 1)");
    expect(EASINGS.spring(1)).toBeCloseTo(1, 5);
  });
});

describe("U24 Liquid Glass design tokens", () => {
  it("defines all four reusable glass/motion classes with reduced-motion guards", () => {
    // eslint-disable-next-line @typescript-eslint/no-var-requires
    const css = require("node:fs").readFileSync("src/app/globals.css", "utf8") as string;
    for (const token of [".ap-glass-pill", ".ap-glow-ring", ".ap-collapse-grid", ".ap-island-shadow"]) {
      expect(css).toContain(token);
    }
    expect(css).toContain("prefers-reduced-motion: reduce");
    expect(css).toContain("grid-template-rows: 0fr");
    expect(css).toContain("inset 0 1px 0");
  });
});

