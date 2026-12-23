// Pure validation & payload mapping for Phase E observation rule form.
import type { AlertRuleType } from "@/lib/api";

export const ALERT_RULE_TYPES: AlertRuleType[] = [
  "PRICE_ABOVE",
  "PRICE_BELOW",
  "PCT_CHANGE_ABOVE",
  "QUALITY_ALERT",
];

export const ALERT_RULE_LABELS: Record<AlertRuleType, string> = {
  PRICE_ABOVE: "价格高于阈值",
  PRICE_BELOW: "价格低于阈值",
  PCT_CHANGE_ABOVE: "日涨跌幅超阈值",
  QUALITY_ALERT: "数据质量异常/冲突",
};

export interface AlertRuleFormValues {
  name: string;
  rule_type: AlertRuleType;
  security_id: string;
  threshold: string;
  cooldown_minutes: string;
}

export type AlertFormErrors = Partial<Record<keyof AlertRuleFormValues, string>>;

export function validateAlertRuleForm(values: AlertRuleFormValues): AlertFormErrors {
  const errors: AlertFormErrors = {};
  if (!values.name.trim()) errors.name = "请填写规则名称";
  if (!ALERT_RULE_TYPES.includes(values.rule_type)) errors.rule_type = "不支持的规则类型";
  if (values.rule_type !== "QUALITY_ALERT" && !values.security_id) {
    errors.security_id = "请选择标的";
  }
  const cooldown = Number(values.cooldown_minutes);
  if (!Number.isInteger(cooldown) || cooldown < 0 || cooldown > 10080) {
    errors.cooldown_minutes = "冷却期需为 0–10080 分钟的整数";
  }
  if (values.rule_type !== "QUALITY_ALERT") {
    const threshold = Number(values.threshold);
    if (values.threshold.trim() === "" || !Number.isFinite(threshold) || threshold <= 0) {
      errors.threshold =
        values.rule_type === "PCT_CHANGE_ABOVE" ? "涨跌幅阈值必须大于 0" : "价格阈值必须大于 0";
    }
  }
  return errors;
}

export function buildAlertRulePayload(values: AlertRuleFormValues): {
  name: string;
  rule_type: AlertRuleType;
  security_id: number | null;
  params: Record<string, unknown>;
  cooldown_minutes: number;
} {
  return {
    name: values.name.trim(),
    rule_type: values.rule_type,
    security_id: values.rule_type === "QUALITY_ALERT" ? null : Number(values.security_id),
    params:
      values.rule_type === "QUALITY_ALERT"
        ? {}
        : values.rule_type === "PCT_CHANGE_ABOVE"
          ? { threshold_pct: Number(values.threshold) }
          : { threshold: Number(values.threshold) },
    cooldown_minutes: Number(values.cooldown_minutes),
  };
}
