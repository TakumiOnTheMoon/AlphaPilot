"""DB-free unit tests for Phase Q Stage 3 daily digest builder + route registration."""

from __future__ import annotations

from datetime import UTC, date, datetime

from app.domain.daily_digest import (
    DIGEST_NOTE,
    MOCK_WARNING,
    DailyDigestInput,
    DigestAlertItem,
    DigestIndex,
    DigestMover,
    DigestPortfolioSnapshot,
    DigestWatchItem,
    build_daily_digest,
)


def test_digest_builder_full_snapshot():
    now = datetime(2026, 6, 30, 10, 0, tzinfo=UTC)
    data = DailyDigestInput(
        trade_date=date(2026, 6, 30),
        data_source="mock",
        market_trade_date=date(2026, 6, 30),
        indices=(DigestIndex("000001", "上证指数", 3200.0, 0.5),),
        top_movers=(
            DigestMover("600000", "浦发银行", 10.5, 3.2),
            DigestMover("600519", "贵州茅台", 1680.0, -1.1),
        ),
        watchlist=(DigestWatchItem("600000", "浦发银行", 10.5, 3.2, "核心持仓"),),
        advancers=9,
        decliners=5,
        flat=1,
        quality_alert_count=2,
        conflict_count=1,
        portfolio=DigestPortfolioSnapshot(
            has_data=True,
            account_count=2,
            position_count=1,
            net_value=1200.0,
            total_return=195.0,
            total_return_pct=19.4,
            cash=-1000.0,
            valuation_complete=True,
        ),
        alerts=(
            DigestAlertItem(1, "价格上破", "收盘 10.5 > 阈值 10", now, False),
            DigestAlertItem(2, "质量告警", "suspicious#3", now, True),
        ),
        unread_alert_count=1,
        evidence_refs=({"table": "market_bars", "record_id": 1},),
    )
    draft = build_daily_digest(data, generated_at=now)
    assert draft.trade_date == date(2026, 6, 30)
    assert draft.title.startswith("2026-06-30")
    assert draft.generated_at == now
    assert draft.data_source == "mock"
    keys = [s["key"] for s in draft.sections]
    assert keys == ["market", "watchlist", "portfolio", "alerts"]
    section_lines = {s["key"]: "\n".join(s["lines"]) for s in draft.sections}  # type: ignore[arg-type]
    assert "上证指数" in section_lines["market"]
    assert "涨跌家数：上涨 9 / 下跌 5 / 平盘 1" in section_lines["market"]
    assert "数据质量：2 条质量告警，1 条多源冲突" in section_lines["market"]
    assert "核心持仓" in section_lines["watchlist"]
    assert (
        "组合净资产" not in section_lines["portfolio"]
        or "净资产 1200.00" in section_lines["portfolio"]
    )
    assert "未读提醒 1 条" in section_lines["alerts"]
    assert "价格上破" in section_lines["alerts"]
    assert DIGEST_NOTE in draft.warnings
    assert MOCK_WARNING in draft.warnings
    assert any("数据质量提示" in w for w in draft.warnings)
    assert "组合净资产 1200.00" in draft.summary
    assert draft.market_snapshot["breadth"] == {
        "advancers": 9,
        "decliners": 5,
        "flat": 1,
        "total": 15,
    }
    assert draft.market_snapshot["market_trade_date"] == "2026-06-30"
    assert draft.portfolio_snapshot["net_value"] == 1200.0
    assert draft.alert_snapshot["unread_count"] == 1
    assert len(draft.alert_snapshot["recent"]) == 2
    assert draft.evidence_refs == [{"table": "market_bars", "record_id": 1}]


def test_digest_builder_empty_state_never_fabricates():
    draft = build_daily_digest(DailyDigestInput(trade_date=date(2026, 1, 1)))
    sections = {s["key"]: "\n".join(s["lines"]) for s in draft.sections}  # type: ignore[arg-type]
    assert "暂无指数行情数据" in sections["market"]
    assert "暂无个股涨跌广度数据" in sections["market"]
    assert "暂无显著异动股数据" in sections["market"]
    assert "暂无自选股" in sections["watchlist"]
    assert "本地账本暂无交易记录" in sections["portfolio"]
    assert "暂无提醒事件" in sections["alerts"]
    assert any("尚无可用行情数据" in w for w in draft.warnings)
    assert any("本地账本暂无记录" in w for w in draft.warnings)
    assert draft.market_snapshot["market_trade_date"] is None
    assert draft.portfolio_snapshot["has_data"] is False
    assert "暂无可用行情数据" in draft.summary


def test_digest_builder_warns_when_using_previous_trade_date_and_caps_alerts():
    now = datetime(2026, 6, 30, 10, 0, tzinfo=UTC)
    alerts = tuple(DigestAlertItem(i, "规则", f"消息{i}", now, False) for i in range(1, 9))
    draft = build_daily_digest(
        DailyDigestInput(
            trade_date=date(2026, 7, 1),
            market_trade_date=date(2026, 6, 30),
            alerts=alerts,
            unread_alert_count=8,
            portfolio=DigestPortfolioSnapshot(
                has_data=True,
                position_count=1,
                net_value=100.0,
                valuation_complete=False,
            ),
        )
    )
    assert any("最近交易日 2026-06-30" in w for w in draft.warnings)
    assert len(draft.alert_snapshot["recent"]) == 5
    assert "消息5" in "\n".join(draft.sections[3]["lines"])  # type: ignore[arg-type]
    assert "消息6" not in "\n".join(draft.sections[3]["lines"])  # type: ignore[arg-type]
    assert any("未估值持仓" in line for line in draft.sections[2]["lines"])  # type: ignore[union-attr]


def test_digest_routes_registered():
    from app.main import app

    paths = set(app.openapi()["paths"].keys())
    assert "/api/v1/digest/list" in paths
    assert "/api/v1/digest/generate" in paths
    assert "/api/v1/digest/{trade_date}" in paths
