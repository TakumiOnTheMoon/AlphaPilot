"""Phase Q Stage 3: pure-function daily digest builder (no I/O, no fabricated data).

The digest only reports facts that already exist in AlphaPilot: stored market bars,
watchlist quotes, ledger replay summaries and alert events. Missing data produces explicit
empty-state lines/warnings instead of invented numbers or news (R3/R4).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, date, datetime

DIGEST_NOTE = (
    "每日简报仅基于系统已入库行情、自选股、本地账本与提醒记录确定性汇总，"
    "不含新闻/公告/财务数据，不构成投资建议，不接入券商交易。"
)
MOCK_WARNING = "当前行情为 Mock 离线数据（演示用途），非真实行情。"
MAX_RECENT_ALERTS = 5
MAX_TOP_MOVERS = 5
MAX_WATCHLIST = 12


@dataclass(frozen=True)
class DigestIndex:
    code: str
    name: str
    close: float | None = None
    change_pct: float | None = None


@dataclass(frozen=True)
class DigestMover:
    code: str
    name: str
    close: float | None = None
    change_pct: float | None = None


@dataclass(frozen=True)
class DigestWatchItem:
    code: str
    name: str
    close: float | None = None
    change_pct: float | None = None
    note: str | None = None


@dataclass(frozen=True)
class DigestAlertItem:
    id: int
    rule_name: str
    message: str
    triggered_at: datetime
    is_read: bool = False


@dataclass(frozen=True)
class DigestPortfolioSnapshot:
    has_data: bool = False
    account_count: int = 0
    position_count: int = 0
    net_value: float = 0.0
    total_return: float = 0.0
    total_return_pct: float | None = None
    cash: float = 0.0
    valuation_complete: bool = True


@dataclass(frozen=True)
class DailyDigestInput:
    trade_date: date
    data_source: str = "mock"
    market_trade_date: date | None = None
    indices: tuple[DigestIndex, ...] = ()
    top_movers: tuple[DigestMover, ...] = ()
    watchlist: tuple[DigestWatchItem, ...] = ()
    advancers: int = 0
    decliners: int = 0
    flat: int = 0
    quality_alert_count: int = 0
    conflict_count: int = 0
    portfolio: DigestPortfolioSnapshot = field(default_factory=DigestPortfolioSnapshot)
    alerts: tuple[DigestAlertItem, ...] = ()
    unread_alert_count: int = 0
    evidence_refs: tuple[dict[str, object], ...] = ()


@dataclass(frozen=True)
class DailyDigestDraft:
    trade_date: date
    title: str
    summary: str
    sections: list[dict[str, object]]
    warnings: list[str]
    market_snapshot: dict[str, object]
    portfolio_snapshot: dict[str, object]
    alert_snapshot: dict[str, object]
    evidence_refs: list[dict[str, object]]
    data_source: str
    generated_at: datetime


def _fmt_pct(value: float | None) -> str:
    return "--" if value is None else f"{value:+.2f}%"


def _fmt_price(value: float | None) -> str:
    return "--" if value is None else f"{value:.2f}"


def _fmt_alert_time(value: datetime) -> str:
    if value.tzinfo is None:
        return value.strftime("%Y-%m-%d %H:%M")
    return value.astimezone(UTC).strftime("%Y-%m-%d %H:%M UTC")


def build_daily_digest(
    data: DailyDigestInput, *, generated_at: datetime | None = None
) -> DailyDigestDraft:
    """Deterministically assemble a daily digest from structured snapshots."""
    now = generated_at or datetime.now(UTC)
    sections: list[dict[str, object]] = []

    market_lines: list[str] = []
    if data.indices:
        for idx in data.indices:
            market_lines.append(
                f"{idx.name}（{idx.code}）：{_fmt_price(idx.close)}（{_fmt_pct(idx.change_pct)}）"
            )
    else:
        market_lines.append("暂无指数行情数据（不伪造行情）。")
    breadth_total = data.advancers + data.decliners + data.flat
    if breadth_total > 0:
        market_lines.append(
            f"涨跌家数：上涨 {data.advancers} / 下跌 {data.decliners} / 平盘 {data.flat}"
            f"（共 {breadth_total} 只有效样本）"
        )
    else:
        market_lines.append("暂无个股涨跌广度数据。")
    if data.top_movers:
        movers = "；".join(
            f"{m.name}（{m.code}）{_fmt_price(m.close)}（{_fmt_pct(m.change_pct)}）"
            for m in data.top_movers[:MAX_TOP_MOVERS]
        )
        market_lines.append(
            f"异动股（涨跌幅绝对值前 {len(data.top_movers[:MAX_TOP_MOVERS])}）：{movers}"
        )
    else:
        market_lines.append("暂无显著异动股数据。")
    market_lines.append(
        f"数据质量：{data.quality_alert_count} 条质量告警，{data.conflict_count} 条多源冲突。"
    )
    sections.append({"key": "market", "title": "市场概览", "lines": market_lines})

    watch_lines: list[str] = []
    if data.watchlist:
        for item in data.watchlist[:MAX_WATCHLIST]:
            note = f" · {item.note}" if item.note else ""
            watch_lines.append(
                f"{item.name}（{item.code}）：{_fmt_price(item.close)}"
                f"（{_fmt_pct(item.change_pct)}）{note}"
            )
        if len(data.watchlist) > MAX_WATCHLIST:
            watch_lines.append(
                f"（自选股共 {len(data.watchlist)} 只，仅展示前 {MAX_WATCHLIST} 只）"
            )
    else:
        watch_lines.append("暂无自选股或自选股尚未入库行情。")
    sections.append({"key": "watchlist", "title": "自选股动态", "lines": watch_lines})

    p = data.portfolio
    portfolio_lines: list[str] = []
    if p.has_data:
        portfolio_lines.append(
            f"账户 {p.account_count} 个 · 持仓 {p.position_count} 只 · 净资产 {p.net_value:.2f} · "
            f"现金 {p.cash:.2f} · 总收益 {p.total_return:+.2f}（{_fmt_pct(p.total_return_pct)}）。"
        )
        if not p.valuation_complete:
            portfolio_lines.append("存在未估值持仓：未实现盈亏按缺口处理，净资产以成本回退。")
    else:
        portfolio_lines.append("本地账本暂无交易记录，组合快照为空。")
    sections.append({"key": "portfolio", "title": "组合快照", "lines": portfolio_lines})

    alert_lines: list[str] = [f"未读提醒 {data.unread_alert_count} 条。"]
    recent_alerts = data.alerts[:MAX_RECENT_ALERTS]
    if recent_alerts:
        for alert in recent_alerts:
            state_label = "已读" if alert.is_read else "未读"
            message = alert.message if len(alert.message) <= 120 else f"{alert.message[:117]}..."
            alert_lines.append(
                f"[{state_label}] {alert.rule_name}：{message}"
                f"（{_fmt_alert_time(alert.triggered_at)}）"
            )
    else:
        alert_lines.append("暂无提醒事件。")
    sections.append({"key": "alerts", "title": "提醒与数据质量", "lines": alert_lines})

    warnings: list[str] = [DIGEST_NOTE]
    if data.data_source == "mock":
        warnings.append(MOCK_WARNING)
    if data.market_trade_date is None:
        warnings.append("尚无可用行情数据，市场部分仅作空态说明，不伪造数据。")
    elif data.market_trade_date != data.trade_date:
        warnings.append(
            f"所选日期无行情，市场快照使用最近交易日 {data.market_trade_date.isoformat()} 的已入库数据。"
        )
    if not p.has_data:
        warnings.append("本地账本暂无记录，组合快照为空。")
    if data.quality_alert_count > 0 or data.conflict_count > 0:
        warnings.append(
            f"数据质量提示：{data.quality_alert_count} 条质量告警、"
            f"{data.conflict_count} 条多源冲突，请在使用前核验。"
        )

    indices_payload = [
        {"code": i.code, "name": i.name, "close": i.close, "change_pct": i.change_pct}
        for i in data.indices
    ]
    movers_payload = [
        {"code": m.code, "name": m.name, "close": m.close, "change_pct": m.change_pct}
        for m in data.top_movers[:MAX_TOP_MOVERS]
    ]
    market_snapshot: dict[str, object] = {
        "trade_date": data.trade_date.isoformat(),
        "market_trade_date": data.market_trade_date.isoformat() if data.market_trade_date else None,
        "indices": indices_payload,
        "breadth": {
            "advancers": data.advancers,
            "decliners": data.decliners,
            "flat": data.flat,
            "total": breadth_total,
        },
        "top_movers": movers_payload,
        "quality_alert_count": data.quality_alert_count,
        "conflict_count": data.conflict_count,
    }
    portfolio_snapshot: dict[str, object] = {
        "has_data": p.has_data,
        "account_count": p.account_count,
        "position_count": p.position_count,
        "net_value": round(p.net_value, 2),
        "total_return": round(p.total_return, 2),
        "total_return_pct": p.total_return_pct,
        "cash": round(p.cash, 2),
        "valuation_complete": p.valuation_complete,
    }
    alert_snapshot: dict[str, object] = {
        "unread_count": data.unread_alert_count,
        "recent": [
            {
                "id": a.id,
                "rule_name": a.rule_name,
                "message": a.message,
                "triggered_at": a.triggered_at.isoformat(),
                "is_read": a.is_read,
            }
            for a in recent_alerts
        ],
    }

    if data.indices:
        first = data.indices[0]
        market_brief = f"{first.name} {_fmt_price(first.close)}（{_fmt_pct(first.change_pct)}）"
        if breadth_total > 0:
            market_brief += f"，涨跌家数 {data.advancers}/{data.decliners}/{data.flat}"
    else:
        market_brief = "暂无可用行情数据"
    portfolio_brief = (
        f"组合净资产 {p.net_value:.2f}，总收益 {_fmt_pct(p.total_return_pct)}"
        if p.has_data
        else "本地账本暂无记录"
    )
    summary = (
        f"{data.trade_date.isoformat()} 每日简报：{market_brief}；{portfolio_brief}；"
        f"未读提醒 {data.unread_alert_count} 条。仅基于系统已入库数据，不构成投资建议。"
    )

    return DailyDigestDraft(
        trade_date=data.trade_date,
        title=f"{data.trade_date.isoformat()} 每日投研简报",
        summary=summary,
        sections=sections,
        warnings=warnings,
        market_snapshot=market_snapshot,
        portfolio_snapshot=portfolio_snapshot,
        alert_snapshot=alert_snapshot,
        evidence_refs=list(data.evidence_refs),
        data_source=data.data_source,
        generated_at=now,
    )
