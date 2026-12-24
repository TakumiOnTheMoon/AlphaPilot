"""DB-free unit tests for Phase M CSV parsing, fingerprinting and attribution (pure)."""

from __future__ import annotations

from datetime import date

import pytest

from app.domain.csv_import import (
    CsvTradeRow,
    compute_import_hash,
    parse_csv_date,
    parse_csv_text,
)
from app.domain.portfolio import AttributionInput, compute_attribution

HEADER = "trade_date,code,side,quantity,price,commission,stamp_tax,transfer_fee,note"


def test_parse_english_header_and_values():
    text = f"{HEADER}\n2026-01-10,600000.SH,BUY,100,10,5,0,0,建仓\n"
    result = parse_csv_text(text)
    assert result.errors == []
    assert len(result.rows) == 1
    row = result.rows[0]
    assert row.row_number == 2
    assert row.trade_date == date(2026, 1, 10)
    assert row.code == "600000"
    assert row.side == "BUY"
    assert row.quantity == pytest.approx(100)
    assert row.price == pytest.approx(10)
    assert row.commission == pytest.approx(5)
    assert row.total_charges == pytest.approx(5)
    assert row.note == "建仓"


def test_parse_chinese_header_aliases():
    text = (
        "成交日期,证券代码,买卖方向,成交数量,成交均价,佣金,印花税,过户费,备注\n"
        "2026/01/11,600519,卖出,50,1800,2,3,1,减仓\n"
    )
    result = parse_csv_text(text)
    assert result.errors == []
    assert result.missing_columns == []
    row = result.rows[0]
    assert row.code == "600519"
    assert row.side == "SELL"
    assert row.stamp_tax == pytest.approx(3)
    assert row.transfer_fee == pytest.approx(1)
    assert row.total_charges == pytest.approx(6)


def test_parse_invalid_rows_are_rejected_with_row_numbers():
    text = (
        f"{HEADER}\n"
        "2026-13-40,600000,BUY,100,10,0,0,0,bad date\n"  # invalid date
        "2026-01-10,12345,BUY,100,10,0,0,0,bad code\n"  # not 6 digits
        "2026-01-10,600000,HOLD,100,10,0,0,0,bad side\n"  # bad side
        "2026-01-10,600000,BUY,-5,10,0,0,0,neg qty\n"  # negative qty
        "2026-01-10,600000,SELL,100,0,0,0,0,zero price\n"  # zero price
        "2026-01-10,600000,BUY,100,10,-1,0,0,neg fee\n"  # negative fee
        "2026-01-10,600000,BUY,100,10,1,1,1,good\n"  # valid
    )
    result = parse_csv_text(text)
    assert len(result.rows) == 1
    assert result.rows[0].row_number == 8
    reasons = {e.row_number: e.reason for e in result.errors}
    assert set(reasons) == {2, 3, 4, 5, 6, 7}
    assert "日期" in reasons[2]
    assert "代码" in reasons[3]
    assert "方向" in reasons[4]


def test_parse_missing_required_column_reports_error():
    result = parse_csv_text("trade_date,code,side,quantity\n2026-01-10,600000,BUY,100\n")
    assert result.rows == []
    assert result.missing_columns == ["price"]
    assert any("缺少必需列" in e.reason for e in result.errors)


def test_parse_blank_lines_skipped_and_empty_input():
    assert parse_csv_text("   ").errors
    text = f"{HEADER}\n\n2026-01-10,600000,BUY,100,10,0,0,0,\n\n"
    result = parse_csv_text(text)
    assert len(result.rows) == 1


def test_import_hash_is_deterministic_and_sensitive():
    a = CsvTradeRow(
        row_number=2,
        trade_date=date(2026, 1, 10),
        code="600000",
        side="BUY",
        quantity=100,
        price=10,
        commission=5,
        stamp_tax=0,
        transfer_fee=0,
    )
    b = CsvTradeRow(
        row_number=99,
        trade_date=date(2026, 1, 10),
        code="600000",
        side="BUY",
        quantity=100,
        price=10,
        commission=5,
        stamp_tax=0,
        transfer_fee=0,
    )
    assert compute_import_hash(a) == compute_import_hash(b)
    assert compute_import_hash(a).startswith("csv:")
    c = CsvTradeRow(
        row_number=2,
        trade_date=date(2026, 1, 10),
        code="600000",
        side="SELL",
        quantity=100,
        price=10,
        commission=5,
        stamp_tax=0,
        transfer_fee=0,
    )
    assert compute_import_hash(a) != compute_import_hash(c)
    # Phase Q: the same row is a distinct fact per account / note.
    assert compute_import_hash(a, account_id=1) != compute_import_hash(a, account_id=2)
    assert compute_import_hash(a, account_id=1) == compute_import_hash(b, account_id=1)
    with_note = CsvTradeRow(**{**a.__dict__, "note": "建仓"})
    assert compute_import_hash(a, account_id=1) != compute_import_hash(with_note, account_id=1)


def test_parse_csv_date_formats():
    assert parse_csv_date("2026-01-10") == date(2026, 1, 10)
    assert parse_csv_date("2026/01/10") == date(2026, 1, 10)
    assert parse_csv_date("20260110") == date(2026, 1, 10)
    assert parse_csv_date("not-a-date") is None


def test_attribution_board_weights_and_top_rankings():
    inputs = [
        AttributionInput(
            security_id=1,
            code="600000",
            name="主板银行",
            quantity=100,
            total_cost=1000,
            realized_pnl=0,
            fees=5,
            latest_close=12,
        ),
        AttributionInput(
            security_id=2,
            code="688001",
            name="科创芯片",
            quantity=50,
            total_cost=2000,
            realized_pnl=100,
            fees=10,
            latest_close=30,
        ),
        AttributionInput(
            security_id=3,
            code="300001",
            name="创业医药",
            quantity=200,
            total_cost=4000,
            realized_pnl=-50,
            fees=8,
            latest_close=15,
        ),
    ]
    result = compute_attribution(inputs, top_n=2)
    # market values: 1200 / 1500 / 3000 -> total 5700
    assert result.total_market_value == pytest.approx(5700)
    weights = {b.board_type: b for b in result.board_weights}
    assert weights["MAIN"].market_value == pytest.approx(1200)
    assert weights["STAR"].market_value == pytest.approx(1500)
    assert weights["CHINEXT"].market_value == pytest.approx(3000)
    assert weights["CHINEXT"].weight_pct == pytest.approx(3000 / 5700 * 100)
    # contributions: 1) 1200-1000-5=195 ; 2) 100+(1500-2000)-10=-410 ; 3) -50+(3000-4000)-8=-1058
    gainers = result.top_gainers
    losers = result.top_losers
    assert gainers[0].security_id == 1
    assert gainers[0].contribution == pytest.approx(195)
    assert [i.security_id for i in losers] == [3, 2]
    assert losers[0].contribution == pytest.approx(-1058)


def test_parse_dividend_and_split_rows_with_aliases():
    text = (
        "成交日期,证券代码,买卖方向,成交数量,成交均价,佣金,印花税,过户费,备注\n"
        "2026-01-12,600000,现金分红,100,0.5,0,0.05,0,分红到账\n"
        "2026-01-13,600000,送转股,0.3,0,0,0,0,10送3\n"
        "2026-01-14,600000,红利入账,200,1.2,0,0,0,\n"
        "2026-01-15,600000,BONUS_SHARE,0.2,0,0,0,0,\n"
    )
    result = parse_csv_text(text)
    assert result.errors == []
    assert [r.side for r in result.rows] == ["DIVIDEND", "SPLIT", "DIVIDEND", "SPLIT"]
    assert result.rows[0].price == pytest.approx(0.5)
    assert result.rows[1].quantity == pytest.approx(0.3)
    assert result.rows[1].price == 0.0


def test_non_trade_rows_validation_errors():
    text = (
        f"{HEADER}\n"
        "2026-01-12,600000,DIVIDEND,100,0,0,0,0,zero amount\n"
        "2026-01-13,600000,SPLIT,0.3,1.5,0,0,0,non-zero price\n"
        "2026-01-14,600000,SPLIT,0,0,0,0,0,zero ratio\n"
    )
    result = parse_csv_text(text)
    assert result.rows == []
    reasons = {e.row_number: e.reason for e in result.errors}
    assert set(reasons) == {2, 3, 4}
    assert "每股分红" in reasons[2]
    assert "单价必须为 0" in reasons[3]
    assert "送转比例" in reasons[4]


def test_split_row_blank_price_is_accepted_as_zero():
    text = f"{HEADER}\n2026-01-13,600000,SPLIT,0.3,,0,0,0,\n"
    result = parse_csv_text(text)
    assert result.errors == []
    assert result.rows[0].side == "SPLIT"
    assert result.rows[0].price == 0.0


def test_import_hash_distinguishes_dividend_and_split():
    div = CsvTradeRow(
        row_number=2,
        trade_date=date(2026, 1, 12),
        code="600000",
        side="DIVIDEND",
        quantity=100,
        price=0.5,
    )
    split = CsvTradeRow(
        row_number=2,
        trade_date=date(2026, 1, 12),
        code="600000",
        side="SPLIT",
        quantity=100,
        price=0.5,
    )
    assert compute_import_hash(div) != compute_import_hash(split)


def test_attribution_includes_dividends_and_industry_weights():
    inputs = [
        AttributionInput(
            security_id=1,
            code="600000",
            name="主板银行",
            quantity=100,
            total_cost=1000,
            realized_pnl=0,
            fees=5,
            latest_close=10,
            dividends=20,
            industry="银行",
        ),
        AttributionInput(
            security_id=2,
            code="688001",
            name="科创芯片",
            quantity=50,
            total_cost=1000,
            realized_pnl=10,
            fees=5,
            latest_close=30,
            industry="半导体",
        ),
        AttributionInput(
            security_id=3,
            code="300001",
            name="创业医药",
            quantity=100,
            total_cost=500,
            realized_pnl=0,
            fees=5,
            latest_close=5,
            industry=None,
        ),
    ]
    result = compute_attribution(inputs)
    assert result.total_dividends == pytest.approx(20)
    items = {i.security_id: i for i in result.items}
    assert items[1].dividends == pytest.approx(20)
    assert items[1].contribution == pytest.approx(0 + 20 + 0 - 5)
    weights = {w.industry: w for w in result.industry_weights}
    assert weights["银行"].market_value == pytest.approx(1000)
    assert weights["半导体"].market_value == pytest.approx(1500)
    assert weights["未分类"].market_value == pytest.approx(500)
    assert weights["半导体"].weight_pct == pytest.approx(50.0)
    assert result.industry_weights[0].industry == "半导体"


def test_build_equity_series_and_benchmark_comparison():
    from datetime import UTC, datetime

    from app.db.enums import TransactionType
    from app.domain.ledger import LedgerEvent
    from app.domain.portfolio import build_portfolio_equity_series, compute_benchmark_comparison

    def ev(day: int, **kw):
        return LedgerEvent(business_time=datetime(2026, 1, day, 1, 30, tzinfo=UTC), **kw)

    events = [
        ev(10, id=1, tx_type=TransactionType.BUY, security_id=1, quantity=100, price=10, fee=5),
        ev(13, id=2, tx_type=TransactionType.DIVIDEND, security_id=1, quantity=100, price=0.5),
    ]
    closes = {
        1: [
            (date(2026, 1, 10), 10.0),
            (date(2026, 1, 11), 11.0),
            (date(2026, 1, 12), 9.0),
            (date(2026, 1, 13), 12.0),
        ]
    }
    dates = [date(2026, 1, 10), date(2026, 1, 11), date(2026, 1, 12), date(2026, 1, 13)]
    series = build_portfolio_equity_series(events, closes, dates)
    # invested_cost=1005; equity = 1005 - 1005 + 100*close (+dividend cash from day 13)
    assert [round(v, 2) for _, v in series] == [1000.0, 1100.0, 900.0, 1250.0]

    bench = [
        (date(2026, 1, 10), 100.0),
        (date(2026, 1, 11), 110.0),
        (date(2026, 1, 12), 99.0),
        (date(2026, 1, 13), 120.0),
    ]
    comp = compute_benchmark_comparison(series, invested_cost=1005.0, benchmark_closes=bench)
    assert comp.portfolio_total_return_pct == pytest.approx(round((1250 - 1005) / 1005 * 100, 2))
    assert comp.benchmark_total_return_pct == pytest.approx(20.0)
    assert comp.excess_return_pct == pytest.approx(round(comp.portfolio_total_return_pct - 20.0, 2))
    assert comp.portfolio_max_drawdown_pct == pytest.approx(round((1100 - 900) / 1100 * 100, 2))
    assert comp.benchmark_max_drawdown_pct == pytest.approx(10.0)
    assert comp.start_date == date(2026, 1, 10)
    assert comp.end_date == date(2026, 1, 13)


def test_benchmark_comparison_handles_missing_benchmark():
    from app.domain.portfolio import compute_benchmark_comparison

    series = [(date(2026, 1, 10), 1000.0), (date(2026, 1, 11), 1050.0)]
    comp = compute_benchmark_comparison(series, invested_cost=1000.0)
    assert comp.portfolio_total_return_pct == pytest.approx(5.0)
    assert comp.benchmark_total_return_pct is None
    assert comp.excess_return_pct is None
    assert comp.benchmark_max_drawdown_pct is None
