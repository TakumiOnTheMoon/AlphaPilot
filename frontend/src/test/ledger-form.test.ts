import { formatMoney, formatPercent, formatQuantity } from "@/lib/format";
import {
  buildTransactionPayload,
  validateTransactionForm,
  type TransactionFormValues,
} from "@/lib/ledger-form";
import { describe, expect, it } from "vitest";

function form(overrides: Partial<TransactionFormValues> = {}): TransactionFormValues {
  return {
    account_id: 1,
    tx_type: "BUY",
    security_id: "1",
    quantity: "100",
    price: "10.5",
    fee: "5",
    tax: "0",
    other_fee: "0",
    business_time: "2026-01-10T09:30",
    note: "",
    reason: "",
    ...overrides,
  };
}

describe("ledger form validation", () => {
  it("accepts a valid BUY and builds payload", () => {
    expect(validateTransactionForm(form())).toEqual({});
    const payload = buildTransactionPayload(form());
    expect(payload).toMatchObject({
      account_id: 1,
      tx_type: "BUY",
      security_id: 1,
      quantity: 100,
      price: 10.5,
      fee: 5,
    });
  });

  it("rejects invalid BUY/Sell quantities and prices", () => {
    expect(validateTransactionForm(form({ quantity: "0" })).quantity).toBeTruthy();
    expect(validateTransactionForm(form({ price: "-1" })).price).toBeTruthy();
    expect(validateTransactionForm(form({ quantity: "abc" })).quantity).toBe("请输入有效数字");
    expect(validateTransactionForm(form({ tx_type: "SELL", price: "" })).price).toBeTruthy();
  });

  it("enforces SPLIT, FEE, ADJUSTMENT and DIVIDEND specific rules", () => {
    expect(validateTransactionForm(form({ tx_type: "SPLIT", quantity: "0.3", price: "0" }))).toEqual({});
    expect(validateTransactionForm(form({ tx_type: "SPLIT", quantity: "0.3", price: "5" })).price).toBeTruthy();
    expect(validateTransactionForm(form({ tx_type: "FEE", security_id: "", fee: "" })).fee).toBeTruthy();
    expect(validateTransactionForm(form({ tx_type: "FEE", security_id: "", fee: "20" }))).toEqual({});
    expect(validateTransactionForm(form({ tx_type: "ADJUSTMENT", quantity: "0", fee: "" })).quantity).toBeTruthy();
    expect(validateTransactionForm(form({ tx_type: "ADJUSTMENT", quantity: "-5", price: "0" }))).toEqual({});
    expect(validateTransactionForm(form({ tx_type: "DIVIDEND", price: "-0.1" })).price).toBeTruthy();
    expect(validateTransactionForm(form({ fee: "-1" })).fee).toBe("不能为负");
  });
});

describe("ledger amount formatting", () => {
  it("formats signed PnL, money and shares consistently", () => {
    expect(formatMoney(-250.5, true)).toBe("-250.50");
    expect(formatMoney(250.5, true)).toBe("+250.50");
    expect(formatPercent(3.25)).toBe("+3.25%");
    expect(formatQuantity(1234.5)).toBe("1,234.5");
  });
});
