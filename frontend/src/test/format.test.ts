import { describe, expect, it } from "vitest";
import {
  changeColorClass,
  formatDateTime,
  formatMoney,
  formatPercent,
  formatPrice,
  formatQuantity,
  pnlColorClass,
  formatVolume,
  qualityStatusMeta,
} from "@/lib/format";

describe("format helpers", () => {
  it("formats price / percent", () => {
    expect(formatPrice(12.345)).toBe("12.35");
    expect(formatPrice(null)).toBe("--");
    expect(formatPercent(1.5)).toBe("+1.50%");
    expect(formatPercent(-2)).toBe("-2.00%");
    expect(formatPercent(null)).toBe("--");
  });

  it("formats volume", () => {
    expect(formatVolume(150000000)).toBe("1.50亿");
    expect(formatVolume(25000)).toBe("2.50万");
    expect(formatVolume(null)).toBe("--");
  });

  it("formats dates", () => {
    expect(formatDateTime("2026-06-30")).toBe("2026-06-30");
    expect(formatDateTime(null)).toBe("--");
  });

  it("change color: red up / green down", () => {
    expect(changeColorClass(1)).toContain("red");
    expect(changeColorClass(-1)).toContain("green");
    expect(changeColorClass(0)).toContain("slate");
  });

  it("quality status meta", () => {
    expect(qualityStatusMeta("ok").label).toBe("正常");
    expect(qualityStatusMeta("suspicious").label).toBe("可疑");
    expect(qualityStatusMeta(undefined).label).toBe("未知");
  });


describe("ledger formatting helpers", () => {
  it("formats money with sign and thousand separators", () => {
    expect(formatMoney(1234.5)).toBe("1,234.50");
    expect(formatMoney(1234.5, true)).toBe("+1,234.50");
    expect(formatMoney(-1234.5, true)).toBe("-1,234.50");
    expect(formatMoney(0, true)).toBe("0.00");
    expect(formatMoney(null)).toBe("--");
  });

  it("formats quantity and pnl color", () => {
    expect(formatQuantity(1234.5678)).toBe("1,234.5678");
    expect(formatQuantity(undefined)).toBe("--");
    expect(pnlColorClass(10)).toContain("red");
    expect(pnlColorClass(-10)).toContain("green");
  });
});

});
