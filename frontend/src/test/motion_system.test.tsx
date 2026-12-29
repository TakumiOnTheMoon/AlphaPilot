import { act, fireEvent, render, screen } from "@testing-library/react";
import { useState } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import useReducedMotion from "@/hooks/useReducedMotion";
import { clamp01, cubicBezier, DURATIONS_MS, EASINGS, EASING_CSS } from "@/lib/motion";
import RollingNumber from "@/components/RollingNumber";
import { TabGroup } from "@/components/Ui";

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
});
