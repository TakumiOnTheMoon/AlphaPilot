import { describe, expect, it } from "vitest";
import {
  buildBacktestPayload,
  buildGridSearchPayload,
  buildStrategyParams,
  initialBacktestForm,
  initialBacktestGridForm,
  validateBacktestForm,
  validateBacktestGridForm,
  type BacktestFormValues,
} from "@/lib/backtest-form";

describe("Phase W new strategies form", () => {
  it("validates and builds payloads for bollinger_reversion", () => {
    const form: BacktestFormValues = { ...initialBacktestForm("1"), strategy: "bollinger_reversion" };
    expect(validateBacktestForm(form)).toEqual({});
    expect(buildStrategyParams(form)).toEqual({ window: 20, num_std: 2 });
    expect(buildBacktestPayload(form).params).toEqual({ window: 20, num_std: 2 });
    expect(validateBacktestForm({ ...form, bollinger_window: "3" }).bollinger_window).toBeTruthy();
    expect(validateBacktestForm({ ...form, num_std: "9" }).num_std).toBeTruthy();
  });

  it("validates and builds payloads for turtle_breakout", () => {
    const form: BacktestFormValues = { ...initialBacktestForm("1"), strategy: "turtle_breakout" };
    expect(validateBacktestForm(form)).toEqual({});
    expect(buildStrategyParams(form)).toEqual({ entry_window: 20, exit_window: 10 });
    // exit must be smaller than entry
    expect(
      validateBacktestForm({ ...form, entry_window: "10", exit_window: "20" }).exit_window,
    ).toBeTruthy();
  });

  it("validates and builds payloads for rsi_reversion", () => {
    const form: BacktestFormValues = { ...initialBacktestForm("1"), strategy: "rsi_reversion" };
    expect(validateBacktestForm(form)).toEqual({});
    expect(buildStrategyParams(form)).toEqual({ rsi_window: 14, oversold: 30, overbought: 70 });
    expect(validateBacktestForm({ ...form, rsi_window: "1" }).rsi_window).toBeTruthy();
    expect(validateBacktestForm({ ...form, oversold: "60" }).oversold).toBeTruthy();
    expect(
      validateBacktestForm({ ...form, oversold: "50", overbought: "50" }).overbought,
    ).toBeTruthy();
  });

  it("maps the grid inputs onto the new strategies' parameters", () => {
    const grid = initialBacktestGridForm();
    const boll: BacktestFormValues = { ...initialBacktestForm("1"), strategy: "bollinger_reversion" };
    expect(validateBacktestGridForm(grid, "bollinger_reversion", "2026-06-01")).toEqual({});
    const bollPayload = buildGridSearchPayload(grid, boll);
    expect(bollPayload.param_grid).toEqual({
      window: [5, 10, 20],
      num_std: [1, 2, 5],
    });

    const turtle: BacktestFormValues = { ...initialBacktestForm("1"), strategy: "turtle_breakout" };
    expect(buildGridSearchPayload(grid, turtle).param_grid).toEqual({
      entry_window: [5, 10, 20],
      exit_window: [1, 2, 5],
    });

    const rsi: BacktestFormValues = { ...initialBacktestForm("1"), strategy: "rsi_reversion" };
    expect(buildGridSearchPayload(grid, rsi).param_grid).toEqual({
      rsi_window: [5, 10, 20],
      oversold: [1, 2, 5],
    });
  });
});
