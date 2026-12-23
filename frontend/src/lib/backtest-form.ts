// Pure form validation & metric formatting for Phase G/H backtest workbench.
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
  // Phase H
  enable_t_plus_one: boolean;
  enable_price_limits: boolean;
  limit_up_pct: string;
  limit_down_pct: string;
  min_commission: string;
  stamp_tax_rate: string;
  transfer_fee_rate: string;
  benchmark_security_id: string;
  split_date: string;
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
    enable_t_plus_one: true,
    enable_price_limits: true,
    limit_up_pct: "10",
    limit_down_pct: "10",
    min_commission: "5",
    stamp_tax_rate: "0.0005",
    transfer_fee_rate: "0.00001",
    benchmark_security_id: "",
    split_date: "",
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
  if (values.enable_price_limits) {
    for (const [key, label] of [["limit_up_pct", "涨停阈值"], ["limit_down_pct", "跌停阈值"]] as const) {
      const v = num(values[key]);
      if (!Number.isFinite(v) || v <= 0 || v > 100) errors[key] = `${label}需在 (0, 100] 之间`;
    }
  }
  const minComm = num(values.min_commission);
  if (!Number.isFinite(minComm) || minComm < 0 || minComm > 1000) errors.min_commission = "最低佣金需在 0–1000 之间";
  const stamp = num(values.stamp_tax_rate);
  if (!Number.isFinite(stamp) || stamp < 0 || stamp > 0.05) errors.stamp_tax_rate = "印花税率需在 0–5% 之间";
  const transfer = num(values.transfer_fee_rate);
  if (!Number.isFinite(transfer) || transfer < 0 || transfer > 0.01) errors.transfer_fee_rate = "过户费率需在 0–1% 之间";
  if (values.split_date && values.start_date && values.split_date < values.start_date) {
    errors.split_date = "切分日期不能早于开始日期";
  }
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
    market_rules: {
      enable_t_plus_one: values.enable_t_plus_one,
      enable_price_limits: values.enable_price_limits,
      limit_up_pct: num(values.limit_up_pct),
      limit_down_pct: num(values.limit_down_pct),
    },
    fee_model: {
      commission_rate: num(values.fee_rate),
      min_commission: num(values.min_commission),
      stamp_tax_rate: num(values.stamp_tax_rate),
      transfer_fee_rate: num(values.transfer_fee_rate),
      slippage_bps: num(values.slippage_bps),
    },
    benchmark_security_id: values.benchmark_security_id ? Number(values.benchmark_security_id) : undefined,
    split_date: values.split_date || undefined,
  };
}

export function formatMetricPct(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "--";
  return `${value > 0 ? "+" : ""}${value.toFixed(2)}%`;
}
