"""Phase M/N portfolio API: broker CSV import (preview/commit) and return attribution.

CSV import is a *manual batch-entry* helper: preview parses read-only, commit writes
the non-duplicate rows into the append-only ``ledger_transactions`` in one transaction
with ``source="csv_import"`` and a deterministic ``external_ref`` fingerprint so the
same CSV cannot be double-counted. No broker integration, no auto-trading (R1/R2).

Phase N: CSV also accepts non-trade ledger events (DIVIDEND / SPLIT bonus shares),
and attribution adds industry weights plus a benchmark buy-and-hold comparison.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, time
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, get_db, require_auth
from app.api.ledger import _default_account, _latest_bar, _money, _to_event
from app.api.portfolio_schemas import (
    AttributionItemOut,
    BenchmarkComparisonOut,
    BoardWeightOut,
    CsvImportCommitRequest,
    CsvImportCommitResponse,
    CsvImportPreviewRequest,
    CsvImportPreviewResponse,
    CsvPreviewErrorOut,
    CsvPreviewRowOut,
    IndustryWeightOut,
    PortfolioAttributionResponse,
)
from app.core.config import get_settings
from app.db.models import Account, LedgerTransaction, MarketBar, SecurityMaster
from app.domain.csv_import import (
    CsvTradeRow,
    compute_import_hash,
    compute_legacy_import_hash,
    parse_csv_text,
)
from app.domain.ledger import LedgerValidationError, replay_transactions
from app.domain.portfolio import (
    AttributionInput,
    build_portfolio_equity_series,
    compute_attribution,
    compute_benchmark_comparison,
)

router = APIRouter(tags=["portfolio"])

MOCK_DATA_SOURCE = "mock"
COST_BASIS_METHOD = "weighted_average"
CSV_IMPORT_SOURCE = "csv_import"
MAX_CSV_CHARS = 2 * 1024 * 1024  # 2 MB text guard
SHANGHAI_TZ = ZoneInfo("Asia/Shanghai")
TRADE_TIME_OF_DAY = (9, 30)  # A-share continuous session open (Asia/Shanghai)

ATTRIBUTION_NOTE = (
    "收益归因基于账本重放派生持仓与最新 Mock 收盘价："
    "贡献 = 已实现盈亏 + 现金分红 + 未实现盈亏 - 累计费用；"
    "送转/红股按账本重放增加股数并摊薄每股成本（不虚增现金）；"
    "板块按证券代码前缀自动识别（主板/科创/创业/北交所），行业取证券主数据（缺失归入 未分类）。"
)
BENCHMARK_NOTE = (
    "基准对比：组合期间总收益 =（期末总权益 - 累计投入成本）/ 累计投入成本，"
    "基准为基准指数同区间买入持有收益；最大回撤基于各自逐日序列计算，仅供参考。"
)
VALUATION_NOTE = (
    "估值基于 MockMarketDataProvider 最新未复权收盘价（Mock Data），非真实行情；"
    "本归因仅作辅助分析，不构成投资建议。"
)


def _error(status: int, code: str, message: str) -> HTTPException:
    return HTTPException(status_code=status, detail={"error": {"code": code, "message": message}})


def _validate_csv_size(csv_text: str) -> None:
    if len(csv_text) > MAX_CSV_CHARS:
        raise _error(413, "csv_too_large", f"CSV 超过大小上限（{MAX_CSV_CHARS} 字符）")


def _business_time(row: CsvTradeRow) -> datetime:
    local = datetime.combine(
        row.trade_date,
        time(TRADE_TIME_OF_DAY[0], TRADE_TIME_OF_DAY[1]),
        tzinfo=SHANGHAI_TZ,
    )
    return local.astimezone(UTC)


def _resolve_account(db: Session, account_id: int | None) -> Account:
    if account_id is None:
        return _default_account(db)
    acc = db.get(Account, account_id)
    if acc is None:
        raise _error(404, "not_found", f"account {account_id} not found")
    return acc


def _existing_hashes(db: Session) -> set[str]:
    rows = (
        db.execute(
            select(LedgerTransaction.external_ref).where(
                LedgerTransaction.external_ref.is_not(None)
            )
        )
        .scalars()
        .all()
    )
    return {str(v) for v in rows if v is not None}


def _preview_row(row: CsvTradeRow, duplicate: bool, account_id: int | None) -> CsvPreviewRowOut:
    return CsvPreviewRowOut(
        row_number=row.row_number,
        trade_date=row.trade_date,
        code=row.code,
        side=row.side,
        quantity=row.quantity,
        price=row.price,
        commission=row.commission,
        stamp_tax=row.stamp_tax,
        transfer_fee=row.transfer_fee,
        note=row.note,
        import_hash=compute_import_hash(row, account_id=account_id),
        duplicate=duplicate,
    )


@router.post("/portfolio/import/preview", response_model=CsvImportPreviewResponse)
def preview_csv_import(
    payload: CsvImportPreviewRequest,
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> CsvImportPreviewResponse:
    """Read-only CSV parse: classify rows as valid / duplicate / error (no DB writes)."""
    _validate_csv_size(payload.csv_text)
    acc = _resolve_account(db, payload.account_id)
    parsed = parse_csv_text(payload.csv_text)
    existing = _existing_hashes(db)

    valid_rows: list[CsvPreviewRowOut] = []
    duplicate_rows: list[CsvPreviewRowOut] = []
    seen_in_batch: set[str] = set()
    for row in parsed.rows:
        h = compute_import_hash(row, account_id=acc.id)
        legacy = compute_legacy_import_hash(row)
        is_dup = (
            h in existing or legacy in existing or h in seen_in_batch or legacy in seen_in_batch
        )
        if is_dup:
            duplicate_rows.append(_preview_row(row, True, acc.id))
        else:
            valid_rows.append(_preview_row(row, False, acc.id))
            seen_in_batch.add(h)

    affected = {r.code for r in parsed.rows}
    return CsvImportPreviewResponse(
        total_rows=len(parsed.rows) + len(parsed.errors),
        valid_count=len(valid_rows),
        duplicate_count=len(duplicate_rows),
        error_count=len(parsed.errors),
        affected_security_count=len(affected),
        header_map=parsed.header_map,
        valid_rows=valid_rows,
        duplicate_rows=duplicate_rows,
        errors=[
            CsvPreviewErrorOut(row_number=e.row_number, reason=e.reason) for e in parsed.errors
        ],
        account_id=acc.id,
    )


def _security_by_code(db: Session, code: str) -> SecurityMaster | None:
    return (
        db.execute(select(SecurityMaster).where(SecurityMaster.code == code).limit(1))
        .scalars()
        .first()
    )


@router.post("/portfolio/import/commit", response_model=CsvImportCommitResponse)
def commit_csv_import(
    payload: CsvImportCommitRequest,
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> CsvImportCommitResponse:
    """Write non-duplicate CSV rows into the append-only ledger in one transaction."""
    _validate_csv_size(payload.csv_text)
    acc = _resolve_account(db, payload.account_id)
    parsed = parse_csv_text(payload.csv_text)
    existing = _existing_hashes(db)

    inserted_ids: list[int] = []
    skipped_dup = 0
    skipped_unknown = 0
    affected_codes: set[str] = set()
    batch_hashes: set[str] = set()
    try:
        for row in parsed.rows:
            h = compute_import_hash(row, account_id=acc.id)
            legacy = compute_legacy_import_hash(row)
            if h in existing or legacy in existing or h in batch_hashes:
                skipped_dup += 1
                continue
            sec = _security_by_code(db, row.code)
            if sec is None:
                # Unknown code: cannot create a ledger fact without a security identity.
                skipped_unknown += 1
                continue
            tx = LedgerTransaction(
                account_id=acc.id,
                security_id=sec.security_id,
                tx_type=row.side,
                quantity=row.quantity,
                price=row.price,
                fee=row.commission,
                tax=row.stamp_tax,
                other_fee=row.transfer_fee,
                business_time=_business_time(row),
                idempotency_key=h,
                source=CSV_IMPORT_SOURCE,
                external_ref=h,
                note=row.note,
            )
            db.add(tx)
            db.flush()
            inserted_ids.append(tx.id)
            batch_hashes.add(h)
            affected_codes.add(row.code)
        db.commit()
    except Exception as exc:  # noqa: BLE001 - single-transaction atomic rollback
        db.rollback()
        raise _error(500, "csv_commit_failed", f"CSV 导入事务失败，已回滚: {exc}") from exc

    return CsvImportCommitResponse(
        inserted_count=len(inserted_ids),
        skipped_duplicate_count=skipped_dup,
        skipped_error_count=len(parsed.errors) + skipped_unknown,
        affected_security_count=len(affected_codes),
        inserted_ids=inserted_ids,
        account_id=acc.id,
    )


def _benchmark_security(db: Session, benchmark_security_id: int | None) -> SecurityMaster | None:
    """Resolve benchmark index: explicit id, else first configured core index that exists."""
    if benchmark_security_id is not None:
        sec = db.get(SecurityMaster, benchmark_security_id)
        if sec is None:
            raise _error(404, "not_found", f"benchmark security {benchmark_security_id} not found")
        return sec
    from app.worker.market_sync import parse_index_targets

    for code, exchange in parse_index_targets(get_settings().akshare_sync_indices):
        sec = (
            db.execute(
                select(SecurityMaster).where(
                    SecurityMaster.code == code, SecurityMaster.exchange == exchange
                )
            )
            .scalars()
            .first()
        )
        if sec is not None:
            return sec
    return None


def _closes_by_security(
    db: Session, security_ids: list[int], start: date | None
) -> dict[int, list[tuple[date, float]]]:
    """Load deterministic (trade_date, close) series for the given securities."""
    if not security_ids:
        return {}
    stmt = (
        select(MarketBar.security_id, MarketBar.trade_date, MarketBar.close)
        .where(
            MarketBar.security_id.in_(security_ids),
            MarketBar.adjust_type == "none",
            MarketBar.is_conflict.is_(False),
            MarketBar.disclosed_at.is_not(None),
            MarketBar.close > 0,
        )
        .order_by(MarketBar.security_id, MarketBar.trade_date, MarketBar.id)
    )
    if start is not None:
        stmt = stmt.where(MarketBar.trade_date >= start)
    out: dict[int, list[tuple[date, float]]] = {}
    for sid, trade_date, close in db.execute(stmt).all():
        out.setdefault(int(sid), []).append((trade_date, float(close)))
    return out


@router.get("/portfolio/attribution", response_model=PortfolioAttributionResponse)
def portfolio_attribution(
    account_id: int | None = Query(default=None),
    top_n: int = Query(default=5, ge=1, le=20),
    benchmark_security_id: int | None = Query(default=None, ge=1),
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> PortfolioAttributionResponse:
    """Derive positions from the ledger and compute weights + attribution + benchmark."""
    if account_id is not None and db.get(Account, account_id) is None:
        raise _error(404, "not_found", f"account {account_id} not found")
    bench_sec = _benchmark_security(db, benchmark_security_id)
    stmt = select(LedgerTransaction)
    if account_id is not None:
        stmt = stmt.where(LedgerTransaction.account_id == account_id)
    txs = (
        db.execute(stmt.order_by(LedgerTransaction.business_time, LedgerTransaction.id))
        .scalars()
        .all()
    )
    try:
        state = replay_transactions(_to_event(tx) for tx in txs)
    except LedgerValidationError as exc:
        raise _error(422, "ledger_invalid", str(exc)) from exc

    inputs: list[AttributionInput] = []
    for pos in state.active_positions():
        sec = db.get(SecurityMaster, pos.security_id)
        if sec is None:
            continue
        bar = _latest_bar(db, pos.security_id)
        inputs.append(
            AttributionInput(
                security_id=sec.security_id,
                code=sec.code,
                name=sec.name,
                quantity=pos.quantity,
                total_cost=pos.total_cost,
                realized_pnl=pos.realized_pnl,
                fees=pos.fees,
                latest_close=bar.close if bar is not None else None,
                dividends=pos.dividends,
                industry=sec.industry,
            )
        )

    result = compute_attribution(inputs, top_n=top_n)

    # ---- benchmark comparison (Phase N): portfolio period return vs benchmark buy&hold ----
    benchmark_out: BenchmarkComparisonOut | None = None
    tx_security_ids = sorted({tx.security_id for tx in txs if tx.security_id is not None})
    if tx_security_ids:
        first_tx_date = min(tx.business_time.date() for tx in txs)
        closes = _closes_by_security(db, tx_security_ids, first_tx_date)
        all_dates = sorted({d for series in closes.values() for d, _ in series})
        equity_series = build_portfolio_equity_series(
            [_to_event(tx) for tx in txs], closes, all_dates
        )
        bench_closes: list[tuple[date, float]] = []
        if bench_sec is not None:
            bench_closes = _closes_by_security(db, [bench_sec.security_id], first_tx_date).get(
                bench_sec.security_id, []
            )
        comparison = compute_benchmark_comparison(
            equity_series,
            invested_cost=state.invested_cost,
            benchmark_closes=bench_closes,
        )
        benchmark_out = BenchmarkComparisonOut(
            benchmark_security_id=bench_sec.security_id if bench_sec is not None else None,
            benchmark_code=bench_sec.code if bench_sec is not None else None,
            benchmark_name=bench_sec.name if bench_sec is not None else None,
            start_date=comparison.start_date,
            end_date=comparison.end_date,
            invested_cost=_money(comparison.invested_cost),
            portfolio_total_return_pct=comparison.portfolio_total_return_pct,
            benchmark_total_return_pct=comparison.benchmark_total_return_pct,
            excess_return_pct=comparison.excess_return_pct,
            portfolio_max_drawdown_pct=comparison.portfolio_max_drawdown_pct,
            benchmark_max_drawdown_pct=comparison.benchmark_max_drawdown_pct,
            note=BENCHMARK_NOTE,
        )

    def _item_out(item: object) -> AttributionItemOut:
        from app.domain.portfolio import AttributionItem

        assert isinstance(item, AttributionItem)
        return AttributionItemOut(
            security_id=item.security_id,
            code=item.code,
            name=item.name,
            board_type=item.board_type,
            quantity=round(item.quantity, 4),
            market_value=_money(item.market_value) if item.market_value is not None else None,
            total_cost=_money(item.total_cost),
            unrealized_pnl=(
                _money(item.unrealized_pnl) if item.unrealized_pnl is not None else None
            ),
            realized_pnl=_money(item.realized_pnl),
            fees=_money(item.fees),
            contribution=_money(item.contribution),
            dividends=_money(item.dividends),
            industry=item.industry,
        )

    return PortfolioAttributionResponse(
        data_source=MOCK_DATA_SOURCE,
        cost_basis_method=COST_BASIS_METHOD,
        attribution_note=ATTRIBUTION_NOTE,
        valuation_note=VALUATION_NOTE,
        realized_pnl=_money(result.realized_pnl),
        unrealized_pnl=(
            _money(result.unrealized_pnl) if result.unrealized_pnl is not None else None
        ),
        total_fees=_money(result.total_fees),
        dividends=_money(state.dividends),
        cash_flow=_money(state.cash_flow),
        total_market_value=_money(result.total_market_value),
        total_cost=_money(result.total_cost),
        board_weights=[
            BoardWeightOut(
                board_type=b.board_type,
                market_value=_money(b.market_value),
                weight_pct=round(b.weight_pct, 2),
                position_count=b.position_count,
            )
            for b in result.board_weights
        ],
        industry_weights=[
            IndustryWeightOut(
                industry=i.industry,
                market_value=_money(i.market_value),
                weight_pct=round(i.weight_pct, 2),
                position_count=i.position_count,
            )
            for i in result.industry_weights
        ],
        benchmark_comparison=benchmark_out,
        top_gainers=[_item_out(i) for i in result.top_gainers],
        top_losers=[_item_out(i) for i in result.top_losers],
        items=[_item_out(i) for i in result.items],
    )
