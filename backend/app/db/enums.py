"""Domain enums (ADR-0004/0005)."""

from __future__ import annotations

from enum import StrEnum


class Exchange(StrEnum):
    SH = "SH"
    SZ = "SZ"
    BJ = "BJ"


class SecurityType(StrEnum):
    STOCK = "stock"
    INDEX = "index"
    FUND = "fund"
    BOND = "bond"
    OTHER = "other"


class ListingStatus(StrEnum):
    LISTED = "listed"
    SUSPENDED = "suspended"
    DELISTED = "delisted"
    PRE_LISTING = "pre_listing"


class AdjustType(StrEnum):
    NONE = "none"
    QFQ = "qfq"
    HFQ = "hfq"


class QualityStatus(StrEnum):
    OK = "ok"
    MISSING = "missing"
    PARTIAL = "partial"
    STALE = "stale"
    SUSPICIOUS = "suspicious"
    CONFLICT = "conflict"
    DISCLOSED_AT_MISSING = "disclosed_at_missing"


class SessionType(StrEnum):
    """Trading session type on a calendar day."""

    FULL_DAY = "full_day"
    HALF_DAY = "half_day"
    CLOSED = "closed"


class JobStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCESS = "success"
    FAILED = "failed"
    TIMEOUT = "timeout"
    SKIPPED = "skipped"


class TransactionType(StrEnum):
    """Ledger transaction types (Phase C / ADR-0009; append-only facts)."""

    BUY = "BUY"
    SELL = "SELL"
    DIVIDEND = "DIVIDEND"
    SPLIT = "SPLIT"
    RIGHTS = "RIGHTS"
    FEE = "FEE"
    ADJUSTMENT = "ADJUSTMENT"
    REVERSAL = "REVERSAL"


class AlertRuleType(StrEnum):
    """Read-only observation rule types (Phase E/O; no trading actions)."""

    PRICE_ABOVE = "PRICE_ABOVE"
    PRICE_BELOW = "PRICE_BELOW"
    PCT_CHANGE_ABOVE = "PCT_CHANGE_ABOVE"
    QUALITY_ALERT = "QUALITY_ALERT"
    MA_CROSS = "MA_CROSS"
    VOLUME_SPIKE = "VOLUME_SPIKE"
