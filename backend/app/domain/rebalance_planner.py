"""A12: pure-Python rebalance trade planner (zero DB/IO, research aid only).

Generates deterministic BUY/SELL/HOLD orders from current positions, cash, target weights,
prices, drift threshold, minimum trade amount and lot size. Sells are processed before buys
and buy quantities are capped by available cash including fee + slippage so projected cash
never turns negative. No broker integration, no trading, no ledger writes.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from typing import Any

EPS = 1e-9


def _finite(value: Any) -> float:
    if value is None or isinstance(value, bool):
        return 0.0
    try:
        number = float(value)
    except (TypeError, ValueError):
        return 0.0
    return number if math.isfinite(number) else 0.0


def _position_map(positions: Sequence[Mapping[str, Any]] | Mapping[str, Any]) -> dict[str, float]:
    if isinstance(positions, Mapping):
        return {str(k): _finite(v) for k, v in positions.items()}
    out: dict[str, float] = {}
    for item in positions:
        sym = str(item.get("symbol", ""))
        out[sym] = out.get(sym, 0.0) + _finite(item.get("shares"))
    return out


def build_rebalance_plan(
    current_positions: Sequence[Mapping[str, Any]] | Mapping[str, Any],
    cash_balance: float,
    target_weights: Mapping[str, float],
    prices: Mapping[str, float],
    *,
    drift_threshold: float = 0.02,
    min_trade_amount: float = 100.0,
    lot_size: int = 1,
    fee_bps: float = 10.0,
    slippage_bps: float = 5.0,
) -> dict[str, Any]:
    """Build a deterministic, cash-safe rebalance order list."""
    cash = max(0.0, _finite(cash_balance))
    lot = int(lot_size)
    if lot < 1:
        raise ValueError("lot_size 必须 >= 1")
    if drift_threshold < 0 or min_trade_amount < 0 or fee_bps < 0 or slippage_bps < 0:
        raise ValueError("阈值/最小交易额/费率参数不能为负")
    shares = _position_map(current_positions)
    weights = {str(k): _finite(v) for k, v in target_weights.items()}
    if any(v < 0 for v in weights.values()):
        raise ValueError("目标权重不能为负")
    price_map = {str(k): _finite(v) for k, v in prices.items()}
    symbols = sorted(set(shares) | set(weights) | set(price_map))
    price_map = {s: max(0.0, price_map.get(s, 0.0)) for s in symbols}
    current_values = {s: shares.get(s, 0.0) * price_map.get(s, 0.0) for s in symbols}
    total_equity = sum(current_values.values()) + cash
    weight_sum = sum(weights.values())
    if total_equity <= EPS:
        raise ValueError("总资产必须大于 0")
    norm_weights = (
        {s: weights.get(s, 0.0) / weight_sum for s in symbols}
        if weight_sum > EPS
        else dict.fromkeys(symbols, 0.0)
    )
    fee_rate = fee_bps / 10000.0
    slip_rate = slippage_bps / 10000.0
    cost_rate = fee_rate + slip_rate

    rows: list[dict[str, Any]] = []
    for sym in symbols:
        price = price_map[sym]
        cur_val = current_values[sym]
        cur_w = cur_val / total_equity
        tgt_w = norm_weights.get(sym, 0.0)
        tgt_val = tgt_w * total_equity
        drift = tgt_w - cur_w
        rows.append(
            {
                "symbol": sym,
                "price": price,
                "shares": shares.get(sym, 0.0),
                "current_value": round(cur_val, 4),
                "current_weight": round(cur_w, 6),
                "target_value": round(tgt_val, 4),
                "target_weight": round(tgt_w, 6),
                "drift_pct": round(drift, 6),
                "side": "HOLD",
                "trade_shares": 0,
                "estimated_amount": 0.0,
                "fee": 0.0,
                "slippage_cost": 0.0,
                "total_cost": 0.0,
                "reason": "within_threshold" if abs(drift) < drift_threshold else "pending",
            }
        )

    # Deterministic order: SELL first (releases cash), then BUY by largest positive drift.
    sells = [r for r in rows if r["drift_pct"] <= -drift_threshold]
    buys = sorted(
        [r for r in rows if r["drift_pct"] >= drift_threshold],
        key=lambda r: (-r["drift_pct"], r["symbol"]),
    )
    for row in sells:
        price = row["price"]
        if price <= EPS:
            row["reason"] = "missing_price"
            continue
        desired = abs(row["target_value"] - row["current_value"])
        max_shares = math.floor(min(desired / price, row["shares"]) / lot) * lot
        amount = max_shares * price
        if amount < min_trade_amount - EPS:
            row["reason"] = "below_min_trade_amount"
            continue
        fee, slip = amount * fee_rate, amount * slip_rate
        row.update(
            side="SELL",
            trade_shares=float(max_shares),
            estimated_amount=round(amount, 4),
            fee=round(fee, 4),
            slippage_cost=round(slip, 4),
            total_cost=round(fee + slip, 4),
            reason="drift_threshold",
        )
        cash += amount - fee - slip

    for row in buys:
        price = row["price"]
        if price <= EPS:
            row["reason"] = "missing_price"
            continue
        desired = abs(row["target_value"] - row["current_value"])
        desired_shares = math.floor(desired / price / lot) * lot
        affordable_shares = math.floor(cash / (price * (1.0 + cost_rate)) / lot) * lot
        trade_shares = min(desired_shares, affordable_shares)
        amount = trade_shares * price
        if amount < min_trade_amount - EPS:
            row["reason"] = (
                "below_min_trade_amount" if desired >= min_trade_amount else "insufficient_cash"
            )
            continue
        fee, slip = amount * fee_rate, amount * slip_rate
        row.update(
            side="BUY",
            trade_shares=float(trade_shares),
            estimated_amount=round(amount, 4),
            fee=round(fee, 4),
            slippage_cost=round(slip, 4),
            total_cost=round(fee + slip, 4),
            reason="drift_threshold" if trade_shares == desired_shares else "cash_capped",
        )
        cash -= amount + fee + slip

    total_buy = sum(r["estimated_amount"] for r in rows if r["side"] == "BUY")
    total_sell = sum(r["estimated_amount"] for r in rows if r["side"] == "SELL")
    total_cost = sum(r["total_cost"] for r in rows)
    turnover = 0.5 * sum(abs(r["target_value"] - r["current_value"]) for r in rows) / total_equity
    return {
        "orders": rows,
        "summary": {
            "total_buy_amount": round(total_buy, 4),
            "total_sell_amount": round(total_sell, 4),
            "total_estimated_cost": round(total_cost, 4),
            "total_turnover": round(turnover, 6),
            "cash_before": round(max(0.0, _finite(cash_balance)), 4),
            "projected_cash": round(max(0.0, cash), 4),
            "total_equity_before": round(total_equity, 4),
            "total_equity_after": round(total_equity - total_cost, 4),
            "order_count": sum(1 for r in rows if r["side"] != "HOLD"),
        },
        "params": {
            "drift_threshold": drift_threshold,
            "min_trade_amount": min_trade_amount,
            "lot_size": lot,
            "fee_bps": fee_bps,
            "slippage_bps": slippage_bps,
        },
    }
