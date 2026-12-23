// Pure form validation & payload mapping for the Phase C ledger entry form.
import type { TransactionCreatePayload, TransactionType } from "@/lib/api";

export const ENTRY_TYPES: Exclude<TransactionType, "REVERSAL">[] = [
  "BUY",
  "SELL",
  "DIVIDEND",
  "SPLIT",
  "RIGHTS",
  "FEE",
  "ADJUSTMENT",
];

export const TX_TYPE_LABELS: Record<TransactionType, string> = {
  BUY: "买入",
  SELL: "卖出",
  DIVIDEND: "分红",
  SPLIT: "送转股",
  RIGHTS: "配股",
  FEE: "费用",
  ADJUSTMENT: "手工调整",
  REVERSAL: "冲正",
};

export interface TransactionFormValues {
  account_id: number;
  tx_type: Exclude<TransactionType, "REVERSAL">;
  security_id: string;
  quantity: string;
  price: string;
  fee: string;
  tax: string;
  other_fee: string;
  business_time: string;
  note: string;
  reason: string;
}

export type FormErrors = Partial<Record<keyof TransactionFormValues, string>>;

function parseOptionalNumber(raw: string): number | null {
  const trimmed = raw.trim();
  if (trimmed === "") return null;
  const n = Number(trimmed);
  return Number.isFinite(n) ? n : Number.NaN;
}

export function validateTransactionForm(values: TransactionFormValues): FormErrors {
  const errors: FormErrors = {};
  if (!ENTRY_TYPES.includes(values.tx_type)) {
    errors.tx_type = "不支持的交易类型";
  }
  if (!Number.isInteger(values.account_id) || values.account_id <= 0) {
    errors.account_id = "请选择账户";
  }

  const qty = parseOptionalNumber(values.quantity);
  const price = parseOptionalNumber(values.price);
  const fee = parseOptionalNumber(values.fee) ?? 0;
  const tax = parseOptionalNumber(values.tax) ?? 0;
  const otherFee = parseOptionalNumber(values.other_fee) ?? 0;

  for (const [key, value] of [
    ["quantity", qty],
    ["price", price],
    ["fee", parseOptionalNumber(values.fee) ?? 0],
    ["tax", parseOptionalNumber(values.tax) ?? 0],
    ["other_fee", parseOptionalNumber(values.other_fee) ?? 0],
  ] as const) {
    if (Number.isNaN(value)) {
      errors[key] = "请输入有效数字";
    }
  }
  if (fee < 0) errors.fee = "不能为负";
  if (tax < 0) errors.tax = "不能为负";
  if (otherFee < 0) errors.other_fee = "不能为负";
  const charges = fee + tax + otherFee;

  if (values.tx_type !== "FEE" && !values.security_id) {
    errors.security_id = "请选择标的";
  }
  if (!values.business_time.trim() && values.tx_type !== "FEE") {
    errors.business_time = "请填写发生时间";
  }

  if (values.tx_type === "BUY" || values.tx_type === "SELL" || values.tx_type === "RIGHTS") {
    if (!errors.quantity && (qty === null || qty <= 0)) errors.quantity = "数量必须大于 0";
    if (!errors.price && (price === null || price <= 0)) errors.price = "价格必须大于 0";
  } else if (values.tx_type === "DIVIDEND") {
    if (!errors.quantity && (qty === null || qty <= 0)) errors.quantity = "分红股数必须大于 0";
    if (!errors.price && (price === null || price < 0)) errors.price = "每股分红不能为负";
  } else if (values.tx_type === "SPLIT") {
    if (!errors.quantity && (qty === null || qty <= 0)) errors.quantity = "送转比例必须大于 0";
    if (!errors.price && price !== null && price !== 0) errors.price = "送转股不使用价格";
  } else if (values.tx_type === "FEE") {
    if (charges <= 0) errors.fee = "费用流水需填写手续费/税费/其他费用";
  } else if (values.tx_type === "ADJUSTMENT") {
    if (!errors.quantity && (qty === null || qty === 0) && charges <= 0) {
      errors.quantity = "请填写非零股数调整或费用调整";
    }
  }
  return errors;
}

export function buildTransactionPayload(
  values: TransactionFormValues,
): TransactionCreatePayload {
  const num = (raw: string) => {
    const n = parseOptionalNumber(raw);
    return n === null || Number.isNaN(n) ? null : n;
  };
  return {
    account_id: values.account_id,
    tx_type: values.tx_type,
    security_id: values.tx_type === "FEE" ? null : Number(values.security_id),
    quantity: num(values.quantity),
    price: num(values.price),
    fee: num(values.fee) ?? 0,
    tax: num(values.tax) ?? 0,
    other_fee: num(values.other_fee) ?? 0,
    business_time: values.business_time
      ? new Date(values.business_time).toISOString()
      : undefined,
    note: values.note.trim() || null,
    reason: values.reason.trim() || null,
  };
}
