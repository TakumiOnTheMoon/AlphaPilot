import { describe, expect, it } from "vitest";
import {
  buildBacktestPayload,
  buildGridSearchPayload,
  formatMetricPct,
  initialBacktestForm,
  initialBacktestGridForm,
  parseNumberList,
  validateBacktestForm,
  validateBacktestGridForm,
  type BacktestFormValues,
} from "@/lib/backtest-form";

describe("backtest form validation", () => {
  it("accepts valid MA_CROSS and builds payload with auto board limits", () => {
    const form = initialBacktestForm("1");
    expect(validateBacktestForm(form)).toEqual({});
    const payload = buildBacktestPayload(form);
    expect(payload).toMatchObject({
      security_id: 1,
      strategy: "MA_CROSS",
      params: { fast_window: 5, slow_window: 20 },
      start_date: undefined,
      end_date: undefined,
      initial_cash: 100000,
      fee_rate: 0.0003,
      slippage_bps: 5,
      market_rules: { enable_t_plus_one: true, enable_price_limits: true },
      fee_model: {
        commission_rate: 0.0003,
        min_commission: 5,
        stamp_tax_rate: 0.0005,
        transfer_fee_rate: 0.00001,
        slippage_bps: 5,
      },
    });
    expect(payload.market_rules).not.toHaveProperty("limit_up_pct");
    expect(payload.market_rules).not.toHaveProperty("limit_down_pct");
  });

  it("sends explicit thresholds only when auto board detection is disabled", () => {
    const manual = { ...initialBacktestForm("1"), auto_board_limits: false, limit_up_pct: "15" };
    expect(validateBacktestForm(manual)).toEqual({});
    expect(buildBacktestPayload(manual).market_rules).toMatchObject({
      limit_up_pct: 15,
      limit_down_pct: 10,
    });
    expect(validateBacktestForm({ ...manual, limit_up_pct: "0" }).limit_up_pct).toBeTruthy();
    expect(validateBacktestForm({ ...initialBacktestForm("1"), limit_up_pct: "0" })).toEqual({});
  });

  it("validates MOMENTUM params and rejects invalid inputs", () => {
    const mom: BacktestFormValues = { ...initialBacktestForm("1"), strategy: "MOMENTUM" };
    expect(validateBacktestForm(mom)).toEqual({});
    expect(buildBacktestPayload(mom).params).toEqual({ lookback_window: 10, threshold_pct: 2 });
    expect(validateBacktestForm({ ...mom, lookback_window: "1" }).lookback_window).toBeTruthy();
    expect(validateBacktestForm({ ...mom, threshold_pct: "0" }).threshold_pct).toBeTruthy();
    expect(validateBacktestForm({ ...initialBacktestForm(""), security_id: "" }).security_id).toBeTruthy();
    expect(
      validateBacktestForm({ ...initialBacktestForm("1"), fast_window: "25", slow_window: "20" }).slow_window,
    ).toBeTruthy();
    expect(validateBacktestForm({ ...initialBacktestForm("1"), initial_cash: "-1" }).initial_cash).toBeTruthy();
    expect(validateBacktestForm({ ...initialBacktestForm("1"), fee_rate: "0.9" }).fee_rate).toBeTruthy();
    expect(
      validateBacktestForm({ ...initialBacktestForm("1"), start_date: "2026-06-01", end_date: "2026-01-01" }).end_date,
    ).toBeTruthy();
  });
});

describe("phase H realism validation", () => {
  it("validates min commission, stamp tax, transfer fee and split date", () => {
    const base = initialBacktestForm("1");
    expect(validateBacktestForm({ ...base, min_commission: "-1" }).min_commission).toBeTruthy();
    expect(validateBacktestForm({ ...base, stamp_tax_rate: "0.2" }).stamp_tax_rate).toBeTruthy();
    expect(validateBacktestForm({ ...base, transfer_fee_rate: "0.2" }).transfer_fee_rate).toBeTruthy();
    expect(
      validateBacktestForm({ ...base, start_date: "2026-06-01", split_date: "2026-01-01" }).split_date,
    ).toBeTruthy();
    const withBench = { ...base, benchmark_security_id: "16", split_date: "2026-03-01" };
    expect(validateBacktestForm(withBench)).toEqual({});
    expect(buildBacktestPayload(withBench)).toMatchObject({
      benchmark_security_id: 16,
      split_date: "2026-03-01",
    });
  });
});


describe("phase J grid form validation", () => {
  it("parses comma separated lists and validates grid", () => {
    expect(parseNumberList("3, 5,10")).toEqual([3, 5, 10]);
    expect(parseNumberList("3，5")).toEqual([3, 5]);
    const grid = initialBacktestGridForm();
    expect(validateBacktestGridForm(grid, "MA_CROSS", "2026-03-01")).toEqual({});
    expect(validateBacktestGridForm(grid, "MOMENTUM", "2026-03-01")).toEqual({});
    expect(validateBacktestGridForm(grid, "MA_CROSS", "").split_date).toBeTruthy();
    expect(
      validateBacktestGridForm({ ...grid, fast_windows: "" }, "MA_CROSS", "2026-03-01").fast_windows,
    ).toBeTruthy();
    expect(
      validateBacktestGridForm({ ...grid, fast_windows: "3,abc" }, "MA_CROSS", "2026-03-01").fast_windows,
    ).toBeTruthy();
    expect(
      validateBacktestGridForm(
        { ...grid, fast_windows: "2,3,4,5,6,7", slow_windows: "10,11,12,13,14" },
        "MA_CROSS",
        "2026-03-01",
      ).slow_windows,
    ).toContain("超过上限");
    expect(
      validateBacktestGridForm(
        { ...grid, lookback_windows: "1,2", threshold_pcts: "1,2" },
        "MOMENTUM",
        "2026-03-01",
      ).lookback_windows,
    ).toBeTruthy();
  });

  it("builds grid-search payload with current strategy params", () => {
    const form = { ...initialBacktestForm("1"), split_date: "2026-03-01" };
    const payload = buildGridSearchPayload(initialBacktestGridForm(), form);
    expect(payload).toMatchObject({
      security_id: 1,
      strategy: "MA_CROSS",
      split_date: "2026-03-01",
      param_grid: { fast_window: [3, 5, 10], slow_window: [15, 20, 30] },
      sort_by: "in_sample_total_return",
    });
    const sharpePayload = buildGridSearchPayload(
      { ...initialBacktestGridForm(), sort_by: "in_sample_sharpe" },
      form,
    );
    expect(sharpePayload.sort_by).toBe("in_sample_sharpe");
    expect(
      validateBacktestGridForm(
        { ...initialBacktestGridForm(), sort_by: "oos_return" as never },
        "MA_CROSS",
        "2026-03-01",
      ).sort_by,
    ).toBeTruthy();
    const momPayload = buildGridSearchPayload(initialBacktestGridForm(), {
      ...form,
      strategy: "MOMENTUM",
    });
    expect(momPayload.param_grid).toEqual({
      lookback_window: [5, 10, 20],
      threshold_pct: [1, 2, 5],
    });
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

