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
});
