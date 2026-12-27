"""A18: pure-Python periodic Markdown report builder (zero DB/IO).

Assembles weekly/monthly review reports from optional portfolio, regime, risk contribution,
watchlist digest and rebalance plan summaries. Missing submodules degrade gracefully to
"无数据" without raising. Research aid only; never trades or writes ledger.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import date
from typing import Any

PERIOD_LABELS = {"weekly": "周报", "monthly": "月报"}
REPORT_NOTICE = (
    "本报告由本地可信数据与确定性模拟汇总生成，仅作研究与风险复盘辅助，"
    "不构成投资建议、收益承诺或确定性买卖指令；不接入券商交易，不写入账本。"
)


def _get(obj: Any, key: str, default: Any = None) -> Any:
    if isinstance(obj, Mapping):
        return obj.get(key, default)
    return getattr(obj, key, default)


def _fmt(value: Any, digits: int = 2, suffix: str = "") -> str:
    if value is None or isinstance(value, bool):
        return "无数据"
    try:
        return f"{float(value):.{digits}f}{suffix}"
    except (TypeError, ValueError):
        return "无数据"


def _overview_lines(portfolio_summary: Any) -> list[str]:
    if not portfolio_summary:
        return ["- 组合概览：无数据"]
    return [
        f"- 总收益：{_fmt(_get(portfolio_summary, 'total_return_pct'), 2, '%')}",
        f"- 最大回撤：{_fmt(_get(portfolio_summary, 'max_drawdown_pct'), 2, '%')}",
        f"- 夏普比率：{_fmt(_get(portfolio_summary, 'sharpe_ratio'))}",
        f"- 年化波动率：{_fmt(_get(portfolio_summary, 'annualized_vol_pct'), 2, '%')}",
        f"- 总换手率：{_fmt(_get(portfolio_summary, 'total_turnover'), 4)}",
    ]


def _regime_lines(regime_summary: Any) -> list[str]:
    if not regime_summary:
        return ["- 市场环境：无数据"]
    cur = _get(regime_summary, "current_regime")
    lines = [f"- 当前状态：{cur or '无数据'}"]
    segments = _get(regime_summary, "segments") or []
    if segments:
        lines.append(f"- 状态区间数：{len(segments)}")
    attr = _get(regime_summary, "attribution_by_regime") or {}
    if isinstance(attr, Mapping) and attr:
        parts = [f"{k} {_fmt(_get(v, 'share_pct'), 1, '%')}" for k, v in attr.items()]
        lines.append("- 状态占比：" + "、".join(parts))
    dc = _get(regime_summary, "defensive_comparison") or {}
    if isinstance(dc, Mapping) and dc.get("max_drawdown_improvement_pct") is not None:
        lines.append(f"- 高波降仓回撤改善：{_fmt(dc['max_drawdown_improvement_pct'], 2, '%')}")
    return lines


def _risk_lines(risk_contrib: Any) -> list[str]:
    if not risk_contrib:
        return ["- 风险贡献占比：无数据"]
    rows = _get(risk_contrib, "risk_contributions") or []
    lines = [
        f"- 组合年化波动率：{_fmt(_get(risk_contrib, 'portfolio_volatility'), 2, '%')}",
        f"- 分散化比率：{_fmt(_get(risk_contrib, 'diversification_ratio'), 3)}",
    ]
    if not rows:
        lines.append("- 分项 %RC：无数据")
    else:
        for row in rows[:10]:
            lines.append(
                f"- {_get(row, 'symbol')}：资金 {_fmt(_get(row, 'weight'), 1, '%')} / "
                f"风险 {_fmt(_get(row, 'rc_pct'), 1, '%')}"
            )
    return lines


def _drawdown_lines(portfolio_summary: Any) -> list[str]:
    dds = _get(portfolio_summary, "drawdowns") if portfolio_summary else None
    if not isinstance(dds, Sequence) or not dds:
        return ["- Top 3 回撤：无数据"]
    return [
        f"- {_get(d, 'start', '—')} ~ {_get(d, 'end', '—')}：{_fmt(_get(d, 'drawdown_pct'), 2, '%')}"
        for d in list(dds)[:3]
    ]


def _resonance_lines(digest_summary: Any) -> list[str]:
    if not digest_summary:
        return ["- 自选股多头共振：无数据"]
    rows = _get(digest_summary, "resonance") or []
    if not rows:
        text = _get(digest_summary, "markdown_summary")
        return [f"- 自选股多头共振：{text[:300]}" if text else "- 自选股多头共振：无数据"]
    return [f"- {_get(r, 'symbol')}：{_get(r, 'long_count')}/5 策略看多" for r in list(rows)[:10]]


def _rebalance_lines(rebalance_plan: Any) -> list[str]:
    if not rebalance_plan:
        return ["- 下周期调仓建议：无数据"]
    orders = [o for o in (_get(rebalance_plan, "orders") or []) if _get(o, "side") != "HOLD"]
    summary = _get(rebalance_plan, "summary") or {}
    lines = [f"- 预计调仓笔数：{_get(summary, 'order_count', len(orders))}"]
    if not orders:
        lines.append("- 无超过偏离阈值的调仓指令")
    else:
        for o in orders[:10]:
            lines.append(
                f"- {_get(o, 'side')} {_get(o, 'symbol')} {_get(o, 'trade_shares')} 股"
                f"（偏离 {_fmt(_get(o, 'drift_pct'), 2, '%')}，预估 {_fmt(_get(o, 'estimated_amount'), 2)}）"
            )
    lines.append(f"- 预计费用：{_fmt(_get(summary, 'total_estimated_cost'), 2)}")
    return lines


def build_periodic_report(
    period: str = "weekly",
    *,
    portfolio_summary: Any = None,
    regime_summary: Any = None,
    risk_contrib: Any = None,
    digest_summary: Any = None,
    rebalance_plan: Any = None,
    as_of: str | None = None,
) -> dict[str, Any]:
    """Assemble structured JSON + Markdown periodic review report (never raises on missing inputs)."""
    if period not in PERIOD_LABELS:
        raise ValueError("period 必须是 weekly 或 monthly")
    label = PERIOD_LABELS[period]
    today = as_of or date.today().isoformat()
    sections = {
        "overview": _overview_lines(portfolio_summary),
        "regime": _regime_lines(regime_summary),
        "risk_contributions": _risk_lines(risk_contrib),
        "top_drawdowns": _drawdown_lines(portfolio_summary),
        "resonance": _resonance_lines(digest_summary),
        "rebalance_suggestions": _rebalance_lines(rebalance_plan),
    }
    titles = {
        "overview": "周期概览",
        "regime": "市场环境（Regime）",
        "risk_contributions": "组合风险占比（%RC）",
        "top_drawdowns": "Top 3 回撤",
        "resonance": "自选股多头共振",
        "rebalance_suggestions": "下周期调仓建议",
    }
    lines = [f"# AlphaPilot 组合周期复盘{label}（{today}）", ""]
    for key, title in titles.items():
        lines.extend([f"## {title}", *sections[key], ""])
    lines.extend([f"> {REPORT_NOTICE}", ""])
    return {
        "period": period,
        "title": f"AlphaPilot 组合周期复盘{label}（{today}）",
        "as_of": today,
        "sections": sections,
        "markdown_report": "\n".join(lines),
        "notice": REPORT_NOTICE,
    }
