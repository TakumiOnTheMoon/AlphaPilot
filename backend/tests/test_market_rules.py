"""DB-free unit tests for A-share board limit auto-detection (Phase J)."""

from __future__ import annotations

from app.domain.backtest import DEFAULT_MARKET_RULES, validate_market_rules
from app.domain.market_rules import (
    BoardType,
    detect_board_type,
    infer_board_limits,
    normalize_code,
)


def test_normalize_code():
    assert normalize_code("600000.SH") == "600000"
    assert normalize_code(" 300750 ") == "300750"
    assert normalize_code(None) == ""


def test_board_detection_by_code():
    assert detect_board_type("600000") == BoardType.MAIN.value
    assert detect_board_type("000001") == BoardType.MAIN.value
    assert detect_board_type("688001") == BoardType.STAR.value
    assert detect_board_type("300750") == BoardType.CHINEXT.value
    assert detect_board_type("830799") == BoardType.BSE.value
    assert detect_board_type("430047") == BoardType.BSE.value
    assert detect_board_type("900901") == BoardType.UNKNOWN.value  # B-share / unrecognized
    assert detect_board_type("12345") == BoardType.UNKNOWN.value  # wrong length
    assert detect_board_type(None) == BoardType.UNKNOWN.value


def test_infer_limits_per_board():
    main = infer_board_limits("600000", exchange="SH")
    assert (main.board_type, main.limit_up_pct, main.limit_down_pct) == ("MAIN", 10.0, 10.0)
    star = infer_board_limits("688001")
    assert (star.board_type, star.limit_up_pct, star.limit_down_pct) == ("STAR", 20.0, 20.0)
    chinext = infer_board_limits("300750")
    assert (chinext.board_type, chinext.limit_up_pct) == ("CHINEXT", 20.0)
    bse = infer_board_limits("830799")
    assert (bse.board_type, bse.limit_up_pct) == ("BSE", 30.0)


def test_index_or_unknown_falls_back_to_default():
    index = infer_board_limits("000001", security_type="index", default_limit_pct=10.0)
    assert index.board_type == "UNKNOWN"
    assert index.limit_up_pct == 10.0 and index.limit_down_pct == 10.0
    custom_default = infer_board_limits("", default_limit_pct=15.0)
    assert custom_default.board_type == "UNKNOWN" and custom_default.limit_up_pct == 15.0


def test_validate_market_rules_auto_board_and_overrides():
    star = validate_market_rules(None, code="688001", exchange="SH", security_type="stock")
    assert star["board_type"] == "STAR"
    assert star["limit_up_pct"] == 20.0 and star["limit_down_pct"] == 20.0

    main = validate_market_rules(None, code="600000", exchange="SH", security_type="stock")
    assert main["board_type"] == "MAIN"
    assert main["limit_up_pct"] == 10.0

    # Explicit request limits override the inferred board defaults.
    explicit = validate_market_rules(
        {"limit_up_pct": 5.0, "limit_down_pct": 7.5},
        code="300750",
        security_type="stock",
    )
    assert explicit["board_type"] == "CHINEXT"
    assert explicit["limit_up_pct"] == 5.0 and explicit["limit_down_pct"] == 7.5

    # Only one explicit side overrides; the other still comes from the board.
    half = validate_market_rules({"limit_up_pct": 12.0}, code="300750", security_type="stock")
    assert half["limit_up_pct"] == 12.0 and half["limit_down_pct"] == 20.0

    unknown = validate_market_rules(None)
    assert unknown["board_type"] == "UNKNOWN"
    assert unknown["limit_up_pct"] == DEFAULT_MARKET_RULES["limit_up_pct"]
