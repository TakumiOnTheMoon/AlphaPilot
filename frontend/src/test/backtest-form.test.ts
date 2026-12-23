import { describe, expect, it } from "vitest";
import {
  buildBacktestPayload,
  formatMetricPct,
  initialBacktestForm,
  validateBacktestForm,
} from "@/lib/backtest-form";

describe("backtest form validation", () => {
  it("accepts valid MA_CROSS and builds payload", () => {
    const form = initialBacktestForm("1");
    expect(validateBacktestForm(form)).toEqual({});
    expect(buildBacktestPayload(form)).toEqual({
      security_id: 1,
      strategy: "MA_CROSS",
      params: { fast_window: 5, slow_window: 20 },
      start_date: undefined,
      end_date: undefined,
      initial_cash: 100000,
      fee_rate: 0.0003,
      slippage_bps: 5,
    });
  });

  it("validates MOMENTUM params and rejects invalid windows/costs", () => {
    const mom = { ...initialBacktestForm("1"), strategy: "MOMENTUM" as const };
    expect(validateBacktestForm(mom)).toEqual({});
    expect(buildBacktestPayload(mom).params).toEqual({ lookback_window: 10, threshold_pct: 2 });
    expect(validateBacktestForm({ ...mom, lookback_window: "1" }).lookback_window).toBeTruthy();
    expect(validateBacktestForm({ ...mom, threshold_pct: "0" }).threshold_pct).toBeTruthy();
    expect(validateBacktestForm({ ...initialBacktestForm(""), security_id: "" }).security_id).toBeTruthy();
    expect(validateBacktestForm({ ...initialBacktestForm("1"), fast_window: "25", slow_window: "20" }).slow_window).toBeTruthy();
    expect(validateBacktestForm({ ...initialBacktestForm("1"), initial_cash: "-1" }).initial_cash).toBeTruthy();
    expect(validateBacktestForm({ ...initialBacktestForm("1"), fee_rate: "0.9" }).fee_rate).toBeTruthy();
    expect(validateBacktestForm({ ...initialBacktestForm("1"), start_date: "2026-06-01", end_date: "2026-01-01" }).end_date).toBeTruthy();
  });
});

describe("metric formatting", () => {
  it("formats signed percentages", () => {
    expect(formatMetricPct(3.25)).toBe("+3.25%");
    expect(formatMetricPct(-4.5)).toBe("-4.50%");
    expect(formatMetricPct(0)).toBe("0.00%");
    expect(formatMetricPct(null)).toBe("--");
  });
});
