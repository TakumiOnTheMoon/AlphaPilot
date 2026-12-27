"""A16: pure-Python sentinel alert rules engine (zero DB/IO, research aid only).

Deterministic evaluation of 4 rule families: portfolio drift, market regime shift,
5-strategy confluence surge, and drawdown/volatility breach. Never writes DB, never trades,
never sends notifications. Cooldown keys are stable across repeated evaluations.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

EPS = 1e-9
PANIC_REGIME = "bear_high_vol"


@dataclass(frozen=True)
class AlertRuleConfig:
    drift_threshold: float = 0.05
    regime_shift_enabled: bool = True
    confluence_min: int = 4
    confluence_surge_delta: int = 2
    drawdown_threshold: float = 0.15
    volatility_threshold: float | None = None


@dataclass(frozen=True)
class AlertTrigger:
    rule_id: str
    severity: str  # info | warning | critical
    title: str
    summary: str
    metric_value: float
    threshold: float
    cooldown_key: str

    def as_dict(self) -> dict[str, Any]:
        return {
            "rule_id": self.rule_id,
            "severity": self.severity,
            "title": self.title,
            "summary": self.summary,
            "metric_value": round(self.metric_value, 6),
            "threshold": round(self.threshold, 6),
            "cooldown_key": self.cooldown_key,
        }


def _finite(value: Any) -> float:
    if value is None or isinstance(value, bool):
        return 0.0
    try:
        number = float(value)
    except (TypeError, ValueError):
        return 0.0
    return number if math.isfinite(number) else 0.0


def _severity(ratio: float) -> str:
    if ratio >= 2.0:
        return "critical"
    if ratio >= 1.0:
        return "warning"
    return "info"


def check_portfolio_drift(
    current_positions: Sequence[Mapping[str, Any]] | Mapping[str, Any],
    cash_balance: float,
    target_weights: Mapping[str, float],
    prices: Mapping[str, float],
    *,
    drift_threshold: float = 0.05,
) -> list[AlertTrigger]:
    """Emit one trigger per asset whose absolute weight drift reaches the threshold."""
    if drift_threshold <= 0:
        raise ValueError("drift_threshold 必须 > 0")
    shares: dict[str, float] = {}
    if isinstance(current_positions, Mapping):
        shares = {str(k): _finite(v) for k, v in current_positions.items()}
    else:
        for item in current_positions:
            sym = str(item.get("symbol", ""))
            shares[sym] = shares.get(sym, 0.0) + _finite(item.get("shares"))
    price_map = {str(k): max(0.0, _finite(v)) for k, v in prices.items()}
    weights = {str(k): max(0.0, _finite(v)) for k, v in target_weights.items()}
    w_sum = sum(weights.values())
    norm = {k: v / w_sum for k, v in weights.items()} if w_sum > EPS else {}
    cash = max(0.0, _finite(cash_balance))
    values = {
        s: shares.get(s, 0.0) * price_map.get(s, 0.0)
        for s in set(shares) | set(price_map) | set(norm)
    }
    total = sum(values.values()) + cash
    if total <= EPS:
        return []
    triggers: list[AlertTrigger] = []
    for sym in sorted(values):
        cur_w = values[sym] / total
        tgt_w = norm.get(sym, 0.0)
        drift = abs(tgt_w - cur_w)
        if drift + EPS < drift_threshold:
            continue
        triggers.append(
            AlertTrigger(
                rule_id="portfolio_drift",
                severity=_severity(drift / drift_threshold),
                title=f"持仓偏离预警：{sym}",
                summary=f"当前权重 {cur_w * 100:.2f}% vs 目标 {tgt_w * 100:.2f}%，偏离 {drift * 100:.2f}%",
                metric_value=drift,
                threshold=drift_threshold,
                cooldown_key=f"sentinel:portfolio_drift:{sym}",
            )
        )
    return triggers


def check_regime_shift(
    prev_regime: str | None,
    current_regime: str | None,
    *,
    panic_regime: str = PANIC_REGIME,
) -> list[AlertTrigger]:
    """Trigger on regime change, with critical severity when entering high-vol panic."""
    if not prev_regime or not current_regime or prev_regime == current_regime:
        return []
    entering_panic = current_regime == panic_regime and prev_regime != panic_regime
    return [
        AlertTrigger(
            rule_id="regime_shift",
            severity="critical" if entering_panic else "warning",
            title="市场状态切换",
            summary=f"由 {prev_regime} 切换至 {current_regime}"
            + ("（高波恐慌）" if entering_panic else ""),
            metric_value=1.0 if entering_panic else 0.5,
            threshold=1.0,
            cooldown_key=f"sentinel:regime_shift:{current_regime}",
        )
    ]


def check_confluence_surge(
    confluence_count: int | None,
    prev_confluence_count: int | None,
    *,
    min_confluence: int = 4,
    surge_delta: int = 2,
) -> list[AlertTrigger]:
    """Trigger when 5-strategy bullish confluence is high or jumps versus last period."""
    if confluence_count is None or confluence_count < 0:
        return []
    jump = confluence_count - (prev_confluence_count or 0)
    reached = confluence_count >= min_confluence
    surged = prev_confluence_count is not None and jump >= surge_delta
    if not (reached and (prev_confluence_count is None or surged)):
        return []
    return [
        AlertTrigger(
            rule_id="confluence_surge",
            severity="critical" if confluence_count >= min_confluence + 1 else "warning",
            title="5 策略多头共振跃升",
            summary=f"当前共振 {confluence_count} 只（较上期 {jump:+d}，阈值 {min_confluence}）",
            metric_value=float(confluence_count),
            threshold=float(min_confluence),
            cooldown_key="sentinel:confluence_surge:all",
        )
    ]


def check_drawdown_breach(
    drawdown: float | None,
    volatility: float | None = None,
    *,
    drawdown_threshold: float = 0.15,
    volatility_threshold: float | None = None,
) -> list[AlertTrigger]:
    """Trigger when portfolio/benchmark drawdown or volatility breaches a threshold."""
    if drawdown_threshold <= 0:
        raise ValueError("drawdown_threshold 必须 > 0")
    triggers: list[AlertTrigger] = []
    if drawdown is not None and _finite(drawdown) + EPS >= drawdown_threshold:
        dd = max(0.0, _finite(drawdown))
        triggers.append(
            AlertTrigger(
                rule_id="drawdown_breach",
                severity=_severity(dd / drawdown_threshold),
                title="组合回撤突破阈值",
                summary=f"最新回撤 {dd * 100:.2f}% >= 阈值 {drawdown_threshold * 100:.2f}%",
                metric_value=dd,
                threshold=drawdown_threshold,
                cooldown_key="sentinel:drawdown_breach:drawdown",
            )
        )
    if volatility_threshold is not None and volatility_threshold > 0 and volatility is not None:
        vol = max(0.0, _finite(volatility))
        if vol + EPS >= volatility_threshold:
            triggers.append(
                AlertTrigger(
                    rule_id="drawdown_breach",
                    severity=_severity(vol / volatility_threshold),
                    title="组合波动率突破阈值",
                    summary=f"年化波动率 {vol * 100:.2f}% >= 阈值 {volatility_threshold * 100:.2f}%",
                    metric_value=vol,
                    threshold=volatility_threshold,
                    cooldown_key="sentinel:drawdown_breach:volatility",
                )
            )
    return triggers


def evaluate_alert_rules(
    config: AlertRuleConfig | None = None,
    *,
    current_positions: Sequence[Mapping[str, Any]] | Mapping[str, Any] | None = None,
    cash_balance: float = 0.0,
    target_weights: Mapping[str, float] | None = None,
    prices: Mapping[str, float] | None = None,
    prev_regime: str | None = None,
    current_regime: str | None = None,
    confluence_count: int | None = None,
    prev_confluence_count: int | None = None,
    drawdown: float | None = None,
    volatility: float | None = None,
    enabled_rules: frozenset[str] | set[str] | None = None,
) -> list[AlertTrigger]:
    """Evaluate all 4 rule families and return deterministic triggers."""
    cfg = config or AlertRuleConfig()
    triggers: list[AlertTrigger] = []
    if current_positions is not None and target_weights is not None and prices is not None:
        triggers.extend(
            check_portfolio_drift(
                current_positions,
                cash_balance,
                target_weights,
                prices,
                drift_threshold=cfg.drift_threshold,
            )
        )
    if cfg.regime_shift_enabled:
        triggers.extend(check_regime_shift(prev_regime, current_regime))
    triggers.extend(
        check_confluence_surge(
            confluence_count,
            prev_confluence_count,
            min_confluence=cfg.confluence_min,
            surge_delta=cfg.confluence_surge_delta,
        )
    )
    triggers.extend(
        check_drawdown_breach(
            drawdown,
            volatility,
            drawdown_threshold=cfg.drawdown_threshold,
            volatility_threshold=cfg.volatility_threshold,
        )
    )
    return sorted(
        (t for t in triggers if enabled_rules is None or t.rule_id in enabled_rules),
        key=lambda t: (t.cooldown_key, t.rule_id),
    )


def build_alert_rule_config(
    user_rules: Mapping[str, Any] | None,
) -> tuple[AlertRuleConfig, frozenset[str]]:
    """Translate a user's `alert_rules` preference into (AlertRuleConfig, enabled rule ids)."""
    src = user_rules or {}
    cfg = AlertRuleConfig(
        drift_threshold=float(src.get("drift_threshold", 0.05)),
        regime_shift_enabled=bool(src.get("regime_shift_enabled", True)),
        confluence_min=int(src.get("confluence_min", 4)),
        drawdown_threshold=float(src.get("drawdown_threshold", 0.15)),
    )
    enabled = {
        "portfolio_drift" if src.get("portfolio_drift_enabled", True) else "",
        "regime_shift" if src.get("regime_shift_enabled", True) else "",
        "confluence_surge" if src.get("confluence_surge_enabled", True) else "",
        "drawdown_breach" if src.get("drawdown_breach_enabled", True) else "",
    }
    enabled.discard("")
    return cfg, frozenset(enabled)


def format_alert_digest(triggers: Sequence[AlertTrigger], *, as_of: str | None = None) -> str:
    """Compact Markdown digest suitable for A15::dispatch_notification."""
    lines = [f"## AlphaPilot 哨兵预警摘要（{as_of or '最近评估'}）"]
    if not triggers:
        lines.append("- 当前无规则命中。")
    else:
        for t in triggers:
            lines.append(f"- [{t.severity}] **{t.title}**：{t.summary}（`{t.rule_id}`）")
    lines.append("> 仅研究辅助与风险提示，不构成投资建议或确定性买卖指令；不接入券商交易。")
    return "\n".join(lines)
