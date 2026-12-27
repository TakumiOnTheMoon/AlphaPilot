"""Phase T: dual-mode realtime quotes API (ingest push, latest snapshot, SSE stream)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, model_validator

from app.api.deps import CurrentUser, require_auth
from app.core.config import get_settings
from app.services.realtime_quotes import (
    evaluate_realtime_quote_alerts_safely,
    get_quote_store,
    quote_event_stream,
    verify_ingest_token,
)

router = APIRouter(tags=["quotes"])

SSE_HEADERS = {
    "Cache-Control": "no-cache",
    "Connection": "keep-alive",
    "X-Accel-Buffering": "no",
}


def _error(status_code: int, code: str, message: str) -> HTTPException:
    return HTTPException(
        status_code=status_code, detail={"error": {"code": code, "message": message}}
    )


def _parse_symbols(raw: str | None) -> list[str] | None:
    if raw is None:
        return None
    items = [part.strip() for part in raw.split(",") if part.strip()]
    return items or None


class QuoteIngestItem(BaseModel):
    symbol: str | None = Field(default=None, max_length=32)
    code: str | None = Field(default=None, max_length=16)
    exchange: str | None = Field(default=None, max_length=8)
    name: str | None = Field(default=None, max_length=64)
    price: float = Field(gt=0, le=1000000)
    change_pct: float = Field(default=0.0, ge=-1000, le=1000)
    volume: float = Field(default=0.0, ge=0)
    timestamp: str | None = Field(default=None, max_length=64)
    source: str | None = Field(default=None, max_length=32)

    @model_validator(mode="after")
    def _symbol_present(self) -> QuoteIngestItem:
        if not self.symbol and not (self.code and self.exchange):
            raise ValueError("必须提供 symbol 或 code + exchange")
        return self


class QuotesIngestRequest(BaseModel):
    quotes: list[QuoteIngestItem] = Field(min_length=1, max_length=200)


class QuotesIngestResponse(BaseModel):
    accepted: int
    symbols: list[str] = Field(default_factory=list)
    mode: str = "ingest"
    as_of: datetime


class QuotesLatestResponse(BaseModel):
    mode: str
    count: int
    items: list[dict[str, Any]] = Field(default_factory=list)
    quotes: list[dict[str, Any]] = Field(default_factory=list)
    as_of: datetime


@router.post("/market/quotes/ingest", response_model=QuotesIngestResponse)
def ingest_quotes(
    payload: QuotesIngestRequest,
    x_ingest_token: str | None = Header(default=None, alias="X-Ingest-Token"),
    _auth: CurrentUser = Depends(require_auth),
) -> QuotesIngestResponse:
    """Push-mode ingest endpoint (only when REALTIME_QUOTES_MODE=ingest)."""
    settings = get_settings()
    if settings.realtime_quotes_mode != "ingest":
        raise _error(403, "realtime_disabled", "当前未启用 ingest 实时报价推送模式")
    if not settings.quotes_ingest_token:
        raise _error(503, "ingest_token_not_configured", "未配置 QUOTES_INGEST_TOKEN，拒绝推送")
    if not verify_ingest_token(x_ingest_token, settings.quotes_ingest_token):
        raise _error(403, "invalid_ingest_token", "X-Ingest-Token 校验失败")
    try:
        saved = get_quote_store().update_many(
            [item.model_dump(exclude_none=True) for item in payload.quotes]
        )
    except ValueError as exc:
        raise _error(422, "validation_error", str(exc)) from exc
    evaluate_realtime_quote_alerts_safely(saved)
    return QuotesIngestResponse(
        accepted=len(saved),
        symbols=[q.symbol for q in saved],
        mode=settings.realtime_quotes_mode,
        as_of=datetime.now(UTC),
    )


@router.get("/market/quotes/latest", response_model=QuotesLatestResponse)
def latest_quotes(
    symbols: str | None = Query(default=None, description="逗号分隔标的（CODE 或 CODE.EXCHANGE）"),
    _auth: CurrentUser = Depends(require_auth),
) -> QuotesLatestResponse:
    """First-screen snapshot / fallback when SSE is unavailable."""
    settings = get_settings()
    items = [q.to_dict() for q in get_quote_store().snapshot(_parse_symbols(symbols))]
    return QuotesLatestResponse(
        mode=settings.realtime_quotes_mode,
        count=len(items),
        items=items,
        quotes=items,
        as_of=datetime.now(UTC),
    )


@router.get("/market/quotes/stream")
async def stream_quotes(
    symbols: str | None = Query(default=None, description="逗号分隔标的（CODE 或 CODE.EXCHANGE）"),
    _auth: CurrentUser = Depends(require_auth),
) -> StreamingResponse:
    """SSE stream (`text/event-stream`): snapshot then quote events; cleans up on disconnect."""
    settings = get_settings()
    if settings.realtime_quotes_mode == "disabled":
        raise _error(404, "realtime_disabled", "实时报价未启用（REALTIME_QUOTES_MODE=disabled）")
    store = get_quote_store()
    stream = quote_event_stream(store, _parse_symbols(symbols))
    return StreamingResponse(stream, media_type="text/event-stream", headers=SSE_HEADERS)
