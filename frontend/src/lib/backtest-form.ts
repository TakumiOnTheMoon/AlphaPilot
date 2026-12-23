// Pure form validation & metric formatting for Phase G backtest workbench.
import type { BacktestRunCreatePayload, BacktestStrategy } from "@/lib/api";

export interface BacktestFormValues {
  security_id: string;
  strategy: BacktestStrategy;
  fast_window: string;
  slow_window: string;
  lookback_window: string;
  threshold_pct: string;
  start_date: string;
  end_date: string;
  initial_cash: string;
  fee_rate: string;
  slippage_bps: string;
}

export type BacktestFormErrors = Partial<Record<keyof BacktestFormValues, string>>;

export function initialBacktestForm(securityId = ""): BacktestFormValues {
  return {
    security_id: securityId,
    strategy: "MA_CROSS",
    fast_window: "5",
    slow_window: "20",
    lookback_window: "10",
    threshold_pct: "2",
    start_date: "",
    end_date: "",
    initial_cash: "100000",
    fee_rate: "0.0003",
    slippage_bps: "5",
  };
}

function num(raw: string): number {
  return Number(raw);
}

export function validateBacktestForm(values: BacktestFormValues): BacktestFormErrors {
  const errors: BacktestFormErrors = {};
  if (!values.security_id) errors.security_id = "请选择标的";
  if (values.strategy !== "MA_CROSS" && values.strategy !== "MOMENTUM") {
    errors.strategy = "不支持的策略";
  }
  if (values.strategy === "MA_CROSS") {
    const fast = num(values.fast_window);
    const slow = num(values.slow_window);
    if (!Number.isInteger(fast) || fast < 2 || fast > 60) errors.fast_window = "快线需为 2–60 的整数";
    if (!Number.isInteger(slow) || slow < 3 || slow > 200) errors.slow_window = "慢线需为 3–200 的整数";
    if (!errors.fast_window && !errors.slow_window && fast >= slow) {
      errors.slow_window = "慢线窗口必须大于快线窗口";
    }
  } else {
    const lookback = num(values.lookback_window);
    const threshold = num(values.threshold_pct);
    if (!Number.isInteger(lookback) || lookback < 2 || lookback > 120) {
      errors.lookback_window = "回看窗口需为 2–120 的整数";
    }
    if (!Number.isFinite(threshold) || threshold < 0.1 || threshold > 100) {
      errors.threshold_pct = "动量阈值需在 0.1–100 之间";
    }
  }
  if (values.start_date && values.end_date && values.start_date > values.end_date) {
    errors.end_date = "结束日期不能早于开始日期";
  }
  const cash = num(values.initial_cash);
  if (!Number.isFinite(cash) || cash <= 0 || cash > 1e8) errors.initial_cash = "初始资金需在 0–1亿之间";
  const fee = num(values.fee_rate);
  if (!Number.isFinite(fee) || fee < 0 || fee > 0.05) errors.fee_rate = "手续费率需在 0–5% 之间";
  const slip = num(values.slippage_bps);
  if (!Number.isFinite(slip) || slip < 0 || slip > 500) errors.slippage_bps = "滑点需在 0–500 bps 之间";
  return errors;
}

export function buildBacktestPayload(values: BacktestFormValues): BacktestRunCreatePayload {
  return {
    security_id: Number(values.security_id),
    strategy: values.strategy,
    params:
      values.strategy === "MA_CROSS"
        ? { fast_window: num(values.fast_window), slow_window: num(values.slow_window) }
        : { lookback_window: num(values.lookback_window), threshold_pct: num(values.threshold_pct) },
    start_date: values.start_date || undefined,
    end_date: values.end_date || undefined,
    initial_cash: num(values.initial_cash),
    fee_rate: num(values.fee_rate),
    slippage_bps: num(values.slippage_bps),
  };
}

export function formatMetricPct(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "--";
  return `${value > 0 ? "+" : ""}${value.toFixed(2)}%`;
}
