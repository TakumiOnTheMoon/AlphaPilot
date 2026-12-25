// Pure form validation & metric formatting for Phase G/H/J backtest workbench.
import type {
  BacktestRunCreatePayload,
  BacktestStrategy,
  GridSearchPayload,
  GridSortBy,
} from "@/lib/api";

export interface BacktestFormValues {
  security_id: string;
  strategy: BacktestStrategy;
  fast_window: string;
  slow_window: string;
  lookback_window: string;
  threshold_pct: string;
  // Phase W: bollinger_reversion
  bollinger_window: string;
  num_std: string;
  // Phase W: turtle_breakout
  entry_window: string;
  exit_window: string;
  // Phase W: rsi_reversion
  rsi_window: string;
  oversold: string;
  overbought: string;
  start_date: string;
  end_date: string;
  initial_cash: string;
  fee_rate: string;
  slippage_bps: string;
  // Phase H
  enable_t_plus_one: boolean;
  enable_price_limits: boolean;
  auto_board_limits: boolean;
  limit_up_pct: string;
  limit_down_pct: string;
  min_commission: string;
  stamp_tax_rate: string;
  transfer_fee_rate: string;
  benchmark_security_id: string;
  split_date: string;
  // Phase Y: stateless (default) vs strict stateful_event execution model.
  execution_model: "stateless_target_weight" | "stateful_event";
}

export const BACKTEST_STRATEGIES: BacktestStrategy[] = [
  "MA_CROSS",
  "MOMENTUM",
  "bollinger_reversion",
  "turtle_breakout",
  "rsi_reversion",
];

export function isBacktestStrategy(value: string): value is BacktestStrategy {
  return (BACKTEST_STRATEGIES as string[]).includes(value);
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
    bollinger_window: "20",
    num_std: "2",
    entry_window: "20",
    exit_window: "10",
    rsi_window: "14",
    oversold: "30",
    overbought: "70",
    start_date: "",
    end_date: "",
    initial_cash: "100000",
    fee_rate: "0.0003",
    slippage_bps: "5",
    enable_t_plus_one: true,
    enable_price_limits: true,
    auto_board_limits: true,
    limit_up_pct: "10",
    limit_down_pct: "10",
    min_commission: "5",
    stamp_tax_rate: "0.0005",
    transfer_fee_rate: "0.00001",
    benchmark_security_id: "",
    split_date: "",
    execution_model: "stateless_target_weight",
  };
}

function num(raw: string): number {
  return Number(raw);
}

export function validateBacktestForm(values: BacktestFormValues): BacktestFormErrors {
  const errors: BacktestFormErrors = {};
  if (!values.security_id) errors.security_id = "请选择标的";
  if (!isBacktestStrategy(values.strategy)) {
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
  } else if (values.strategy === "MOMENTUM") {
    const lookback = num(values.lookback_window);
    const threshold = num(values.threshold_pct);
    if (!Number.isInteger(lookback) || lookback < 2 || lookback > 120) {
      errors.lookback_window = "回看窗口需为 2–120 的整数";
    }
    if (!Number.isFinite(threshold) || threshold < 0.1 || threshold > 100) {
      errors.threshold_pct = "动量阈值需在 0.1–100 之间";
    }
  } else if (values.strategy === "bollinger_reversion") {
    const win = num(values.bollinger_window);
    const std = num(values.num_std);
    if (!Number.isInteger(win) || win < 5 || win > 120) {
      errors.bollinger_window = "布林窗口需为 5–120 的整数";
    }
    if (!Number.isFinite(std) || std < 0.5 || std > 5) {
      errors.num_std = "标准差倍数需在 0.5–5 之间";
    }
  } else if (values.strategy === "turtle_breakout") {
    const entry = num(values.entry_window);
    const exit = num(values.exit_window);
    if (!Number.isInteger(entry) || entry < 5 || entry > 120) {
      errors.entry_window = "入场窗口需为 5–120 的整数";
    }
    if (!Number.isInteger(exit) || exit < 2 || exit > 120) {
      errors.exit_window = "离场窗口需为 2–120 的整数";
    }
    if (!errors.entry_window && !errors.exit_window && exit >= entry) {
      errors.exit_window = "离场窗口必须小于入场窗口";
    }
  } else if (values.strategy === "rsi_reversion") {
    const period = num(values.rsi_window);
    const os = num(values.oversold);
    const ob = num(values.overbought);
    if (!Number.isInteger(period) || period < 2 || period > 60) {
      errors.rsi_window = "RSI 窗口需为 2–60 的整数";
    }
    if (!Number.isFinite(os) || os < 1 || os > 50) errors.oversold = "超卖阈值需在 1–50 之间";
    if (!Number.isFinite(ob) || ob < 50 || ob > 99) errors.overbought = "超买阈值需在 50–99 之间";
    if (!errors.oversold && !errors.overbought && os >= ob) {
      errors.overbought = "超买阈值必须大于超卖阈值";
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
  if (values.enable_price_limits && !values.auto_board_limits) {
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

export function buildStrategyParams(values: BacktestFormValues): Record<string, number> {
  switch (values.strategy) {
    case "MA_CROSS":
      return { fast_window: num(values.fast_window), slow_window: num(values.slow_window) };
    case "MOMENTUM":
      return { lookback_window: num(values.lookback_window), threshold_pct: num(values.threshold_pct) };
    case "bollinger_reversion":
      return { window: num(values.bollinger_window), num_std: num(values.num_std) };
    case "turtle_breakout":
      return { entry_window: num(values.entry_window), exit_window: num(values.exit_window) };
    case "rsi_reversion":
      return {
        rsi_window: num(values.rsi_window),
        oversold: num(values.oversold),
        overbought: num(values.overbought),
      };
  }
}

export function buildBacktestPayload(values: BacktestFormValues): BacktestRunCreatePayload {
  const marketRules: Record<string, unknown> = {
    enable_t_plus_one: values.enable_t_plus_one,
    enable_price_limits: values.enable_price_limits,
  };
  // When auto board detection is on, omit thresholds so the backend infers them
  // from the security code (MAIN 10% / STAR+CHINEXT 20% / BSE 30%).
  if (!values.auto_board_limits) {
    marketRules.limit_up_pct = num(values.limit_up_pct);
    marketRules.limit_down_pct = num(values.limit_down_pct);
  }
  return {
    security_id: Number(values.security_id),
    strategy: values.strategy,
    params: buildStrategyParams(values),
    start_date: values.start_date || undefined,
    end_date: values.end_date || undefined,
    initial_cash: num(values.initial_cash),
    fee_rate: num(values.fee_rate),
    slippage_bps: num(values.slippage_bps),
    market_rules: marketRules,
    fee_model: {
      commission_rate: num(values.fee_rate),
      min_commission: num(values.min_commission),
      stamp_tax_rate: num(values.stamp_tax_rate),
      transfer_fee_rate: num(values.transfer_fee_rate),
      slippage_bps: num(values.slippage_bps),
    },
    benchmark_security_id: values.benchmark_security_id ? Number(values.benchmark_security_id) : undefined,
    split_date: values.split_date || undefined,
    execution_model: values.execution_model,
  };
}

export function formatMetricPct(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "--";
  return `${value > 0 ? "+" : ""}${value.toFixed(2)}%`;
}


// ---- Phase J: deterministic parameter grid (IS-ranked, anti-overfitting) ----

export const MAX_GRID_COMBINATIONS = 25;

export interface BacktestGridFormValues {
  fast_windows: string;
  slow_windows: string;
  lookback_windows: string;
  threshold_pcts: string;
  sort_by: GridSortBy;
}

export type BacktestGridErrors = Partial<
  Record<keyof BacktestGridFormValues | "split_date", string>
>;

export function initialBacktestGridForm(): BacktestGridFormValues {
  return {
    fast_windows: "3,5,10",
    slow_windows: "15,20,30",
    lookback_windows: "5,10,20",
    threshold_pcts: "1,2,5",
    sort_by: "in_sample_total_return",
  };
}

export function parseNumberList(raw: string): number[] {
  return raw
    .split(/[,，\s]+/)
    .map((s) => s.trim())
    .filter((s) => s.length > 0)
    .map((s) => Number(s));
}

function checkNumberList(
  raw: string,
  label: string,
  min: number,
  max: number,
  integer: boolean,
): string | null {
  const values = parseNumberList(raw);
  if (values.length === 0) return `${label}列表不能为空（逗号分隔）`;
  if (values.length > MAX_GRID_COMBINATIONS) return `${label}取值过多（上限 ${MAX_GRID_COMBINATIONS}）`;
  for (const v of values) {
    if (!Number.isFinite(v) || v < min || v > max || (integer && !Number.isInteger(v))) {
      return `${label}需为 ${min}–${max} 之间的${integer ? "整数" : "数字"}`;
    }
  }
  return null;
}

interface GridAxis {
  field: keyof BacktestGridFormValues;
  param: string;
  label: string;
  min: number;
  max: number;
  integer: boolean;
}

// Phase W: map the 4 generic grid inputs onto each strategy's two main parameters.
// Unmapped parameters are filled by the backend with their schema defaults.
function gridAxes(strategy: BacktestStrategy): [GridAxis, GridAxis] {
  switch (strategy) {
    case "MA_CROSS":
      return [
        { field: "fast_windows", param: "fast_window", label: "快线窗口", min: 2, max: 60, integer: true },
        { field: "slow_windows", param: "slow_window", label: "慢线窗口", min: 3, max: 200, integer: true },
      ];
    case "MOMENTUM":
      return [
        { field: "lookback_windows", param: "lookback_window", label: "回看窗口", min: 2, max: 120, integer: true },
        { field: "threshold_pcts", param: "threshold_pct", label: "动量阈值", min: 0.1, max: 100, integer: false },
      ];
    case "bollinger_reversion":
      return [
        { field: "lookback_windows", param: "window", label: "布林窗口", min: 5, max: 120, integer: true },
        { field: "threshold_pcts", param: "num_std", label: "标准差倍数", min: 0.5, max: 5, integer: false },
      ];
    case "turtle_breakout":
      return [
        { field: "lookback_windows", param: "entry_window", label: "入场窗口", min: 5, max: 120, integer: true },
        { field: "threshold_pcts", param: "exit_window", label: "离场窗口", min: 2, max: 120, integer: true },
      ];
    case "rsi_reversion":
      return [
        { field: "lookback_windows", param: "rsi_window", label: "RSI 窗口", min: 2, max: 60, integer: true },
        { field: "threshold_pcts", param: "oversold", label: "超卖阈值", min: 1, max: 50, integer: false },
      ];
  }
}

export function validateBacktestGridForm(
  grid: BacktestGridFormValues,
  strategy: BacktestStrategy,
  splitDate: string,
): BacktestGridErrors {
  const errors: BacktestGridErrors = {};
  if (!splitDate.trim()) errors.split_date = "网格扫描必须填写样本外切分日期";
  if (!["in_sample_total_return", "in_sample_sharpe", "in_sample_calmar"].includes(grid.sort_by)) {
    errors.sort_by = "排序依据仅允许样本内指标（总收益/夏普/卡玛）";
  }
  const [ax, ay] = gridAxes(strategy);
  const xErr = checkNumberList(grid[ax.field] as string, ax.label, ax.min, ax.max, ax.integer);
  const yErr = checkNumberList(grid[ay.field] as string, ay.label, ay.min, ay.max, ay.integer);
  if (xErr) errors[ax.field] = xErr;
  if (yErr) errors[ay.field] = yErr;
  if (!xErr && !yErr) {
    const total = parseNumberList(grid[ax.field] as string).length * parseNumberList(grid[ay.field] as string).length;
    if (total > MAX_GRID_COMBINATIONS) {
      errors[ay.field] = `参数组合 ${total} 超过上限 ${MAX_GRID_COMBINATIONS}，请缩小候选网格`;
    }
  }
  return errors;
}

export function buildGridSearchPayload(
  grid: BacktestGridFormValues,
  form: BacktestFormValues,
): GridSearchPayload {
  const base = buildBacktestPayload(form);
  const [ax, ay] = gridAxes(form.strategy);
  const param_grid: Record<string, number[]> = {
    [ax.param]: parseNumberList(grid[ax.field] as string),
    [ay.param]: parseNumberList(grid[ay.field] as string),
  };
  return { ...base, param_grid, sort_by: grid.sort_by };
}

