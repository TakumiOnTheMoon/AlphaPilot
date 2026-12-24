import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { KlineChart, nearestIndexFromClientX } from "@/components/KlineChart";
import type { ChartBarPoint, ChartMarker } from "@/lib/api";

const bars: ChartBarPoint[] = [
  {
    trade_date: "2026-01-02",
    open: 10,
    high: 10.8,
    low: 9.8,
    close: 10.5,
    volume: 1000,
    amount: 10500,
    ma5: 10.2,
    ma10: 10.1,
    ma20: null,
    ma60: null,
    source: "mock",
    quality_status: "ok",
  },
  {
    trade_date: "2026-01-05",
    open: 10.6,
    high: 11.2,
    low: 10.4,
    close: 11.0,
    volume: 1500,
    amount: 16500,
    ma5: 10.5,
    ma10: 10.3,
    ma20: 10.1,
    ma60: null,
    source: "mock",
    quality_status: "ok",
  },
  {
    trade_date: "2026-01-06",
    open: 10.9,
    high: 11.3,
    low: 10.7,
    close: 10.8,
    volume: 1200,
    amount: 12960,
    ma5: 10.7,
    ma10: 10.4,
    ma20: 10.2,
    ma60: 10.0,
    source: "mock",
    quality_status: "ok",
  },
];

const markers: ChartMarker[] = [
  {
    trade_date: "2026-01-02",
    side: "B",
    price: 10.1,
    quantity: 100,
    tx_id: 7,
    account_id: 1,
    note: "建仓",
  },
  {
    trade_date: "2026-01-06",
    side: "S",
    price: 10.9,
    quantity: 50,
    tx_id: 8,
    account_id: 1,
    note: null,
  },
];

describe("KlineChart", () => {
  it("renders candles, MA lines, volume, B/S markers and toggles line mode", () => {
    render(<KlineChart bars={bars} markers={markers} range="6m" />);
    expect(screen.getByTestId("kline-chart")).toBeInTheDocument();
    expect(screen.getByRole("img", { name: "K线图" })).toBeInTheDocument();
    expect(screen.getByTestId("kline-candles")).toBeInTheDocument();
    expect(screen.getByTestId("ma-line-5")).toBeInTheDocument();
    expect(screen.getByTestId("ma-line-10")).toBeInTheDocument();
    expect(screen.getByTestId("ma-line-20")).toBeInTheDocument();
    expect(screen.getByTestId("ma-line-60")).toBeInTheDocument();
    expect(screen.getByTestId("volume-bars")).toBeInTheDocument();
    expect(screen.getByTestId("volume-bar-0")).toBeInTheDocument();
    expect(screen.getByTestId("ma-legend")).toHaveTextContent("MA5");
    expect(screen.getByTestId("ma-legend")).toHaveTextContent("MA60");
    expect(screen.getByTestId("kline-marker-B-7")).toBeInTheDocument();
    expect(screen.getByTestId("kline-marker-S-8")).toBeInTheDocument();

    fireEvent.click(screen.getByTestId("kline-mode-line"));
    expect(screen.getByTestId("kline-line")).toBeInTheDocument();
    expect(screen.queryByTestId("kline-candles")).not.toBeInTheDocument();
    fireEvent.click(screen.getByTestId("kline-mode-candle"));
    expect(screen.getByTestId("kline-candles")).toBeInTheDocument();
  });

  it("switches ranges and shows crosshair on hover", () => {
    const onRangeChange = vi.fn();
    render(
      <KlineChart bars={bars} markers={markers} range="6m" onRangeChange={onRangeChange} />,
    );
    fireEvent.click(screen.getByTestId("kline-range-1m"));
    expect(onRangeChange).toHaveBeenCalledWith("1m");
    expect(screen.getByTestId("kline-range-6m")).toHaveAttribute("aria-pressed", "true");

    const svg = screen.getByRole("img", { name: "K线图" });
    svg.getBoundingClientRect = () =>
      ({ left: 0, top: 0, right: 880, bottom: 460, width: 880, height: 460, x: 0, y: 0, toJSON: () => ({}) }) as DOMRect;
    fireEvent.mouseMove(svg, { clientX: 440 });
    expect(screen.getByTestId("kline-crosshair")).toBeInTheDocument();
    expect(screen.getByTestId("kline-crosshair")).toHaveTextContent("2026-01-05");
    fireEvent.mouseLeave(svg);
    expect(screen.queryByTestId("kline-crosshair")).not.toBeInTheDocument();
  });

  it("shows empty state but keeps controls", () => {
    render(<KlineChart bars={[]} markers={[]} range="3m" onRangeChange={() => undefined} />);
    expect(screen.getByText("暂无 K 线数据")).toBeInTheDocument();
    expect(screen.getByTestId("kline-range-3m")).toHaveAttribute("aria-pressed", "true");
    expect(nearestIndexFromClientX(440, 0, 880, 54, 812, 880, 3)).toBe(1);
    expect(nearestIndexFromClientX(0, 0, 880, 54, 812, 880, 0)).toBeNull();
  });
});
