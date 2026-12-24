"""Phase M/N: broker CSV trade-flow parsing, header mapping and idempotency fingerprinting.

Pure functions only (no I/O, no DB). The parser is a *manual batch entry* helper:
it normalizes a CSV into candidate ledger facts and never talks to any broker.

Canonical columns (all optional except the mandatory ones listed below):
- ``trade_date``   (required)  e.g. 2026-01-10 / 2026/01/10 / 20260110
- ``code``         (required)  6-digit A-share code, e.g. 600000 (``600000.SH`` normalized)
- ``side``         (required)  BUY / SELL / DIVIDEND / SPLIT
  (aliases: 买入/卖出/证券买入/证券卖出, 现金分红/红利入账/股息, 送转股/红股/转增)
- ``quantity``     (required)  > 0 (shares for BUY/SELL/DIVIDEND, bonus ratio for SPLIT)
- ``price``        (required)  > 0 for BUY/SELL/DIVIDEND; must be 0 for SPLIT
- ``commission``   (optional)  >= 0  -> ledger ``fee``
- ``stamp_tax``    (optional)  >= 0  -> ledger ``tax``
- ``transfer_fee`` (optional)  >= 0  -> ledger ``other_fee``
- ``note``         (optional)  free text

Chinese header aliases are auto-mapped (成交日期/证券代码/买卖方向/成交数量/成交均价/佣金/印花税/过户费 ...).
"""

from __future__ import annotations

import csv
import hashlib
import io
from dataclasses import dataclass, field
from datetime import date

from app.domain.market_rules import normalize_code

# Canonical field names.
CANONICAL_FIELDS: tuple[str, ...] = (
    "trade_date",
    "code",
    "side",
    "quantity",
    "price",
    "commission",
    "stamp_tax",
    "transfer_fee",
    "note",
)

REQUIRED_FIELDS: tuple[str, ...] = ("trade_date", "code", "side", "quantity", "price")

SIDE_BUY = "BUY"
SIDE_SELL = "SELL"
SIDE_DIVIDEND = "DIVIDEND"
SIDE_SPLIT = "SPLIT"

ALLOWED_SIDES: tuple[str, ...] = (SIDE_BUY, SIDE_SELL, SIDE_DIVIDEND, SIDE_SPLIT)

# Header alias map (lower-cased / stripped at lookup time).
_HEADER_ALIASES: dict[str, str] = {
    # trade_date
    "trade_date": "trade_date",
    "tradedate": "trade_date",
    "date": "trade_date",
    "交易日期": "trade_date",
    "成交日期": "trade_date",
    "日期": "trade_date",
    "发生日期": "trade_date",
    # code
    "code": "code",
    "security_code": "code",
    "symbol": "code",
    "证券代码": "code",
    "股票代码": "code",
    "代码": "code",
    # side
    "side": "side",
    "direction": "side",
    "买卖方向": "side",
    "方向": "side",
    "操作": "side",
    "业务名称": "side",
    # quantity
    "quantity": "quantity",
    "qty": "quantity",
    "股数": "quantity",
    "成交数量": "quantity",
    "数量": "quantity",
    # price
    "price": "price",
    "成交价": "price",
    "成交均价": "price",
    "成交价格": "price",
    "均价": "price",
    "价格": "price",
    "每股分红": "price",
    "每股红利": "price",
    "每股股息": "price",
    # commission -> fee
    "commission": "commission",
    "fee": "commission",
    "佣金": "commission",
    "手续费": "commission",
    # stamp_tax -> tax
    "stamp_tax": "stamp_tax",
    "tax": "stamp_tax",
    "印花税": "stamp_tax",
    "税": "stamp_tax",
    # transfer_fee -> other_fee
    "transfer_fee": "transfer_fee",
    "other_fee": "transfer_fee",
    "过户费": "transfer_fee",
    "其他费用": "transfer_fee",
    # note
    "note": "note",
    "remark": "note",
    "备注": "note",
    "说明": "note",
}

# Side value aliases (upper-cased / stripped at lookup time).
_SIDE_ALIASES: dict[str, str] = {
    "BUY": SIDE_BUY,
    "B": SIDE_BUY,
    "买入": SIDE_BUY,
    "证券买入": SIDE_BUY,
    "买": SIDE_BUY,
    "SELL": SIDE_SELL,
    "S": SIDE_SELL,
    "卖出": SIDE_SELL,
    "证券卖出": SIDE_SELL,
    "卖": SIDE_SELL,
    # Non-trade ledger events (Phase N): cash dividend + bonus/split shares.
    "DIVIDEND": SIDE_DIVIDEND,
    "DIV": SIDE_DIVIDEND,
    "分红": SIDE_DIVIDEND,
    "现金分红": SIDE_DIVIDEND,
    "红利": SIDE_DIVIDEND,
    "红利入账": SIDE_DIVIDEND,
    "股息": SIDE_DIVIDEND,
    "派息": SIDE_DIVIDEND,
    "SPLIT": SIDE_SPLIT,
    "BONUS_SHARE": SIDE_SPLIT,
    "BONUS": SIDE_SPLIT,
    "送股": SIDE_SPLIT,
    "送转": SIDE_SPLIT,
    "送转股": SIDE_SPLIT,
    "送转股入账": SIDE_SPLIT,
    "转增": SIDE_SPLIT,
    "红股": SIDE_SPLIT,
    "红股入账": SIDE_SPLIT,
}


@dataclass(frozen=True)
class CsvTradeRow:
    """A normalized, validated candidate ledger fact parsed from one CSV line."""

    row_number: int
    trade_date: date
    code: str
    side: str
    quantity: float
    price: float
    commission: float = 0.0
    stamp_tax: float = 0.0
    transfer_fee: float = 0.0
    note: str | None = None

    @property
    def total_charges(self) -> float:
        return self.commission + self.stamp_tax + self.transfer_fee


def _map_headers(raw_headers: list[str]) -> tuple[dict[str, str], list[str]]:
    """Resolve actual CSV headers to canonical fields (returns map + missing required)."""
    header_map: dict[str, str] = {}
    seen_canonical: set[str] = set()
    for raw in raw_headers:
        key = raw.strip().lstrip("\ufeff")
        if not key:
            continue
        lookup = key.lower().replace(" ", "").replace("_", "")
        canonical = _HEADER_ALIASES.get(lookup) or _HEADER_ALIASES.get(key.strip().lower())
        if canonical and canonical not in seen_canonical:
            header_map[key] = canonical
            seen_canonical.add(canonical)
    missing = [f for f in REQUIRED_FIELDS if f not in seen_canonical]
    return header_map, missing


def _parse_date(value: str) -> date | None:
    text = value.strip()
    if not text:
        return None
    # Support 2026-01-10, 2026/01/10, 2026-1-1, 20260110, 2026-01-10 00:00:00.
    text = text.split(" ")[0].split("T")[0]
    for sep in ("-", "/", "."):
        if sep in text:
            parts = text.split(sep)
            if len(parts) == 3:
                try:
                    return date(int(parts[0]), int(parts[1]), int(parts[2]))
                except ValueError:
                    return None
    digits = "".join(ch for ch in text if ch.isdigit())
    if len(digits) == 8:
        try:
            return date(int(digits[0:4]), int(digits[4:6]), int(digits[6:8]))
        except ValueError:
            return None
    return None


def _parse_float(value: str) -> float | None:
    text = value.strip().replace(",", "").replace("¥", "").replace("$", "")
    if not text:
        return None
    try:
        number = float(text)
    except ValueError:
        return None
    if number != number or number in (float("inf"), float("-inf")):
        return None
    return number


def _parse_side(value: str) -> str | None:
    return _SIDE_ALIASES.get(value.strip().upper()) or _SIDE_ALIASES.get(value.strip())


@dataclass(frozen=True)
class CsvRowError:
    """A rejected CSV line with a human-readable reason."""

    row_number: int
    reason: str


@dataclass
class CsvParseResult:
    """Result of parsing a CSV payload: valid rows + per-line errors."""

    rows: list[CsvTradeRow] = field(default_factory=list)
    errors: list[CsvRowError] = field(default_factory=list)
    header_map: dict[str, str] = field(default_factory=dict)
    missing_columns: list[str] = field(default_factory=list)


def parse_csv_text(text: str) -> CsvParseResult:
    """Parse CSV text into validated trade rows and per-line errors (pure)."""
    result = CsvParseResult()
    if text is None or not text.strip():
        result.errors.append(CsvRowError(row_number=0, reason="CSV 内容为空"))
        return result

    cleaned = text.lstrip("\ufeff")
    reader = csv.reader(io.StringIO(cleaned))
    try:
        raw_headers = next(reader)
    except StopIteration:
        result.errors.append(CsvRowError(row_number=0, reason="缺少表头行"))
        return result

    header_map, missing = _map_headers(raw_headers)
    result.header_map = header_map
    result.missing_columns = missing
    if missing:
        result.errors.append(CsvRowError(row_number=1, reason=f"缺少必需列: {', '.join(missing)}"))
        return result

    index_to_field = {
        idx: header_map[raw.strip().lstrip("\ufeff")]
        for idx, raw in enumerate(raw_headers)
        if raw.strip().lstrip("\ufeff") in header_map
    }

    for row_number, raw_row in enumerate(reader, start=2):
        if not any(cell.strip() for cell in raw_row):
            continue  # skip blank lines
        record: dict[str, str] = {}
        for idx, field_name in index_to_field.items():
            record[field_name] = raw_row[idx] if idx < len(raw_row) else ""

        trade_date = _parse_date(record.get("trade_date", ""))
        if trade_date is None:
            result.errors.append(
                CsvRowError(
                    row_number=row_number,
                    reason=f"非法交易日期: {record.get('trade_date', '')!r}",
                )
            )
            continue

        code = normalize_code(record.get("code", ""))
        if len(code) != 6:
            result.errors.append(
                CsvRowError(
                    row_number=row_number,
                    reason=f"非法证券代码: {record.get('code', '')!r}",
                )
            )
            continue

        side = _parse_side(record.get("side", ""))
        if side is None:
            result.errors.append(
                CsvRowError(
                    row_number=row_number,
                    reason=f"非法买卖方向: {record.get('side', '')!r}",
                )
            )
            continue

        quantity = _parse_float(record.get("quantity", ""))
        if quantity is None or quantity <= 0:
            qty_label = {SIDE_DIVIDEND: "分红股数", SIDE_SPLIT: "送转比例"}.get(side, "成交数量")
            result.errors.append(
                CsvRowError(
                    row_number=row_number,
                    reason=f"{qty_label}必须为正数: {record.get('quantity', '')!r}",
                )
            )
            continue

        if side == SIDE_SPLIT:
            # 送转/红股行：单价必须为 0（送转不产生现金对价）。
            price = _parse_float(record.get("price", "") or "0")
            if price is None or abs(price) > 1e-9:
                result.errors.append(
                    CsvRowError(
                        row_number=row_number,
                        reason=f"送转行单价必须为 0: {record.get('price', '')!r}",
                    )
                )
                continue
        else:
            price = _parse_float(record.get("price", ""))
            if price is None or price <= 0:
                price_label = "每股分红" if side == SIDE_DIVIDEND else "成交均价"
                result.errors.append(
                    CsvRowError(
                        row_number=row_number,
                        reason=f"{price_label}必须为正数: {record.get('price', '')!r}",
                    )
                )
                continue

        fees_ok = True
        commission = _parse_float(record.get("commission", "") or "0")
        stamp_tax = _parse_float(record.get("stamp_tax", "") or "0")
        transfer_fee = _parse_float(record.get("transfer_fee", "") or "0")
        for label, value in (
            ("佣金", commission),
            ("印花税", stamp_tax),
            ("过户费", transfer_fee),
        ):
            if value is None or value < 0:
                result.errors.append(
                    CsvRowError(row_number=row_number, reason=f"{label}必须为非负数")
                )
                fees_ok = False
                break
        if not fees_ok:
            continue

        assert commission is not None and stamp_tax is not None and transfer_fee is not None
        note_text = (record.get("note") or "").strip() or None
        result.rows.append(
            CsvTradeRow(
                row_number=row_number,
                trade_date=trade_date,
                code=code,
                side=side,
                quantity=float(quantity),
                price=float(price),
                commission=float(commission),
                stamp_tax=float(stamp_tax),
                transfer_fee=float(transfer_fee),
                note=note_text,
            )
        )

    return result


def compute_import_hash(row: CsvTradeRow, *, account_id: int | None = None) -> str:
    """Deterministic idempotency fingerprint for a parsed CSV trade row.

    Two uploads of the same CSV line (same account, including note) produce the same hash,
    so repeated imports are skipped instead of being double-counted in the append-only
    ledger. ``account_id`` is included so the same broker export can be imported into
    multiple accounts (Phase Q multi-account ledger).
    """
    payload = "|".join(
        [
            row.trade_date.isoformat(),
            row.code,
            row.side,
            f"{row.quantity:.6f}",
            f"{row.price:.6f}",
            f"{row.commission:.6f}",
            f"{row.stamp_tax:.6f}",
            f"{row.transfer_fee:.6f}",
            "" if account_id is None else str(account_id),
            row.note or "",
        ]
    )
    digest = hashlib.sha256(payload.encode("utf-8")).hexdigest()
    return f"csv:{digest}"


def compute_legacy_import_hash(row: CsvTradeRow) -> str:
    """Pre-Phase-Q fingerprint (no account/note); used only for backward dedup checks."""
    payload = "|".join(
        [
            row.trade_date.isoformat(),
            row.code,
            row.side,
            f"{row.quantity:.6f}",
            f"{row.price:.6f}",
            f"{row.commission:.6f}",
            f"{row.stamp_tax:.6f}",
            f"{row.transfer_fee:.6f}",
        ]
    )
    digest = hashlib.sha256(payload.encode("utf-8")).hexdigest()
    return f"csv:{digest}"


def parse_csv_date(value: str) -> date | None:
    """Expose the internal date parser for tests."""
    return _parse_date(value)
