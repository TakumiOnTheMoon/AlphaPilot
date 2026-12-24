// Pure validation & payload mapping for Phase E/O observation rule form.
import type { AlertRuleType } from "@/lib/api";

export const ALERT_RULE_TYPES: AlertRuleType[] = [
  "PRICE_ABOVE",
  "PRICE_BELOW",
  "PCT_CHANGE_ABOVE",
  "QUALITY_ALERT",
  "MA_CROSS",
  "VOLUME_SPIKE",
];

export const ALERT_RULE_LABELS: Record<AlertRuleType, string> = {
  PRICE_ABOVE: "价格高于阈值",
  PRICE_BELOW: "价格低于阈值",
  PCT_CHANGE_ABOVE: "日涨跌幅超阈值",
  QUALITY_ALERT: "数据质量异常/冲突",
  MA_CROSS: "均线金叉/死叉",
  VOLUME_SPIKE: "成交量放大",
};

/** Label for the primary threshold input per rule type. */
export const ALERT_THRESHOLD_LABELS: Record<AlertRuleType, string> = {
  PRICE_ABOVE: "价格阈值",
  PRICE_BELOW: "价格阈值",
  PCT_CHANGE_ABOVE: "涨跌幅阈值 (%)",
  QUALITY_ALERT: "不适用",
  MA_CROSS: "慢线窗口 (slow_window)",
  VOLUME_SPIKE: "量比阈值 (ratio, 倍)",
};

/** Label for the secondary numeric input (only MA_CROSS/VOLUME_SPIKE use it). */
export const ALERT_SECONDARY_LABELS: Partial<Record<AlertRuleType, string>> = {
  MA_CROSS: "快线窗口 (fast_window)",
  VOLUME_SPIKE: "回看天数 (lookback)",
};

export interface AlertRuleFormValues {
  name: string;
  rule_type: AlertRuleType;
  security_id: string;
  threshold: string;
  /** Secondary numeric field: fast_window (MA_CROSS) / lookback (VOLUME_SPIKE). */
  secondary: string;
  cooldown_minutes: string;
}

export type AlertFormErrors = Partial<Record<keyof AlertRuleFormValues, string>>;

const NUMERIC_ONLY_TYPES = new Set<AlertRuleType>([
  "PRICE_ABOVE",
  "PRICE_BELOW",
  "PCT_CHANGE_ABOVE",
  "MA_CROSS",
  "VOLUME_SPIKE",
]);

function isPositiveInt(raw: string): boolean {
  if (raw.trim() === "") return false;
  const n = Number(raw);
  return Number.isInteger(n) && n > 0;
}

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
  if (NUMERIC_ONLY_TYPES.has(values.rule_type)) {
    const threshold = Number(values.threshold);
    if (values.threshold.trim() === "" || !Number.isFinite(threshold) || threshold <= 0) {
      errors.threshold =
        values.rule_type === "PCT_CHANGE_ABOVE"
          ? "涨跌幅阈值必须大于 0"
          : values.rule_type === "MA_CROSS"
            ? "慢线窗口必须为正整数"
            : values.rule_type === "VOLUME_SPIKE"
              ? "量比阈值必须大于 0"
              : "价格阈值必须大于 0";
    }
  }
  if (values.rule_type === "MA_CROSS") {
    if (!isPositiveInt(values.secondary)) {
      errors.secondary = "快线窗口必须为正整数";
    } else if (isPositiveInt(values.threshold) && Number(values.secondary) >= Number(values.threshold)) {
      errors.secondary = "快线窗口必须小于慢线窗口";
    }
  }
  if (values.rule_type === "VOLUME_SPIKE") {
    if (!isPositiveInt(values.secondary)) {
      errors.secondary = "回看天数必须为正整数 (>= 2)";
    } else if (Number(values.secondary) < 2 || Number(values.secondary) > 120) {
      errors.secondary = "回看天数需在 2–120 之间";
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
  let params: Record<string, unknown> = {};
  if (values.rule_type === "PCT_CHANGE_ABOVE") {
    params = { threshold_pct: Number(values.threshold) };
  } else if (values.rule_type === "PRICE_ABOVE" || values.rule_type === "PRICE_BELOW") {
    params = { threshold: Number(values.threshold) };
  } else if (values.rule_type === "MA_CROSS") {
    params = {
      fast_window: Number(values.secondary),
      slow_window: Number(values.threshold),
    };
  } else if (values.rule_type === "VOLUME_SPIKE") {
    params = {
      lookback: Number(values.secondary),
      ratio: Number(values.threshold),
    };
  }
  return {
    name: values.name.trim(),
    rule_type: values.rule_type,
    security_id: values.rule_type === "QUALITY_ALERT" ? null : Number(values.security_id),
    params,
    cooldown_minutes: Number(values.cooldown_minutes),
  };
}

