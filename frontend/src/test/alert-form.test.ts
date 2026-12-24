import { describe, expect, it } from "vitest";
import {
  buildAlertRulePayload,
  validateAlertRuleForm,
  type AlertRuleFormValues,
} from "@/lib/alert-form";

function form(overrides: Partial<AlertRuleFormValues> = {}): AlertRuleFormValues {
  return {
    name: "高价提醒",
    rule_type: "PRICE_ABOVE",
    security_id: "1",
    threshold: "10.5",
    secondary: "",
    cooldown_minutes: "60",
    ...overrides,
  };
}

describe("alert rule form validation", () => {
  it("accepts valid price rule and builds structured params", () => {
    expect(validateAlertRuleForm(form())).toEqual({});
    expect(buildAlertRulePayload(form())).toEqual({
      name: "高价提醒",
      rule_type: "PRICE_ABOVE",
      security_id: 1,
      params: { threshold: 10.5 },
      cooldown_minutes: 60,
    });
  });

  it("uses threshold_pct for pct-change rules", () => {
    expect(validateAlertRuleForm(form({ rule_type: "PCT_CHANGE_ABOVE", threshold: "5" }))).toEqual({});
    expect(buildAlertRulePayload(form({ rule_type: "PCT_CHANGE_ABOVE", threshold: "5" })).params).toEqual({
      threshold_pct: 5,
    });
  });

  it("allows global quality alert without security or threshold", () => {
    const values = form({ rule_type: "QUALITY_ALERT", security_id: "", threshold: "" });
    expect(validateAlertRuleForm(values)).toEqual({});
    expect(buildAlertRulePayload(values)).toMatchObject({
      security_id: null,
      params: {},
    });
  });

  it("rejects missing name, security, invalid thresholds and cooldown", () => {
    expect(validateAlertRuleForm(form({ name: "" })).name).toBeTruthy();
    expect(validateAlertRuleForm(form({ security_id: "" })).security_id).toBeTruthy();
    expect(validateAlertRuleForm(form({ threshold: "0" })).threshold).toBeTruthy();
    expect(validateAlertRuleForm(form({ threshold: "abc" })).threshold).toBeTruthy();
    expect(validateAlertRuleForm(form({ cooldown_minutes: "-1" })).cooldown_minutes).toBeTruthy();
    expect(validateAlertRuleForm(form({ cooldown_minutes: "99999" })).cooldown_minutes).toBeTruthy();
  });

  it("builds MA_CROSS params and enforces fast < slow", () => {
    const ok = form({ rule_type: "MA_CROSS", threshold: "20", secondary: "5" });
    expect(validateAlertRuleForm(ok)).toEqual({});
    expect(buildAlertRulePayload(ok).params).toEqual({ fast_window: 5, slow_window: 20 });
    const bad = form({ rule_type: "MA_CROSS", threshold: "5", secondary: "20" });
    expect(validateAlertRuleForm(bad).secondary).toBeTruthy();
  });

  it("builds VOLUME_SPIKE params and validates lookback range", () => {
    const ok = form({ rule_type: "VOLUME_SPIKE", threshold: "2.5", secondary: "5" });
    expect(validateAlertRuleForm(ok)).toEqual({});
    expect(buildAlertRulePayload(ok).params).toEqual({ lookback: 5, ratio: 2.5 });
    expect(validateAlertRuleForm(form({ rule_type: "VOLUME_SPIKE", threshold: "2", secondary: "1" })).secondary).toBeTruthy();
    expect(validateAlertRuleForm(form({ rule_type: "VOLUME_SPIKE", threshold: "2", secondary: "121" })).secondary).toBeTruthy();
  });
});
