"""A-share board auto-detection for price-limit rules (Phase J/N; pure functions).

Mapping (defaults, all overridable by explicit request params):
- Main board (`60xxxx` / `00xxxx`): +/-10%
- STAR Market (`688xxx`) / ChiNext (`30xxxx`): +/-20%
- Beijing Stock Exchange (`8xxxxx` / `4xxxxx`): +/-30%
- ST / *ST names on the main board (`name` starts with ST / *ST / SST / S*ST): +/-5%
  (ChiNext/STAR/BSE keep their board limits; explicit request limits always win)
- Anything else (indices, unknown, empty code): fallback to the configured default
  (`board_type="UNKNOWN"`).
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class BoardType(StrEnum):
    MAIN = "MAIN"
    STAR = "STAR"
    CHINEXT = "CHINEXT"
    BSE = "BSE"
    UNKNOWN = "UNKNOWN"


MAIN_BOARD_LIMIT_PCT = 10.0
STAR_CHINEXT_LIMIT_PCT = 20.0
BSE_LIMIT_PCT = 30.0
ST_LIMIT_PCT = 5.0
_ST_NAME_PREFIXES: tuple[str, ...] = ("ST", "*ST", "SST", "S*ST")


@dataclass(frozen=True)
class BoardLimitRule:
    board_type: str
    limit_up_pct: float
    limit_down_pct: float
    normalized_code: str
    is_st: bool = False


def normalize_code(code: str | None) -> str:
    """Return just the digits of a security code (`600000.SH` -> `600000`)."""
    if not code:
        return ""
    digits = "".join(ch for ch in str(code).strip() if ch.isdigit())
    return digits


def detect_st(name: str | None) -> bool:
    """True when a security name carries an ST / *ST special-treatment marker."""
    if not name:
        return False
    text = str(name).strip().upper().replace(" ", "").replace("　", "")
    if not text:
        return False
    return text.startswith(_ST_NAME_PREFIXES)


def detect_board_type(code: str | None, *, security_type: str | None = None) -> str:
    """Infer the A-share board type from the numeric code (pure, no I/O)."""
    if security_type is not None and security_type not in ("stock", "equity"):
        return BoardType.UNKNOWN.value
    digits = normalize_code(code)
    if len(digits) != 6:
        return BoardType.UNKNOWN.value
    if digits.startswith("688"):
        return BoardType.STAR.value
    if digits.startswith("30"):
        return BoardType.CHINEXT.value
    if digits.startswith(("8", "4")):
        return BoardType.BSE.value
    if digits.startswith(("60", "00")):
        return BoardType.MAIN.value
    return BoardType.UNKNOWN.value


def infer_board_limits(
    code: str | None,
    *,
    exchange: str | None = None,
    security_type: str | None = None,
    name: str | None = None,
    default_limit_pct: float = MAIN_BOARD_LIMIT_PCT,
) -> BoardLimitRule:
    """Derive default limit-up/limit-down percentages from the security code (+ ST name).

    `exchange` is accepted for future exchange-specific overrides (e.g. BSE vs SH/SZ)
    but the numeric-code prefixes are currently sufficient for the A-share boards.
    ST / *ST names on the main board (or unknown board) use the +/-5% ST limit.
    """
    del exchange  # reserved for future exchange-specific rules
    board = detect_board_type(code, security_type=security_type)
    is_st = detect_st(name)
    limit = {
        BoardType.MAIN.value: MAIN_BOARD_LIMIT_PCT,
        BoardType.STAR.value: STAR_CHINEXT_LIMIT_PCT,
        BoardType.CHINEXT.value: STAR_CHINEXT_LIMIT_PCT,
        BoardType.BSE.value: BSE_LIMIT_PCT,
    }.get(board, default_limit_pct)
    if is_st and board in (BoardType.MAIN.value, BoardType.UNKNOWN.value):
        limit = ST_LIMIT_PCT
    return BoardLimitRule(
        board_type=board,
        limit_up_pct=float(limit),
        limit_down_pct=float(limit),
        normalized_code=normalize_code(code),
        is_st=is_st,
    )
