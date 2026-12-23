"""Pure-function evidence-chain aggregator for deterministic research briefs (Phase D / ADR-0008).

No external LLM / API keys: every conclusion is bound to one or more `EvidenceRef` records
traceable to underlying `market_bars` / `ledger_transactions` rows. `as_of` filtering strictly
uses `is_point_in_time_available` (ADR-0004) to prevent look-ahead bias.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, date, datetime

from pydantic import BaseModel, Field

from app.domain.quality import is_point_in_time_available

PROVIDER = "deterministic_mock"
MODEL = "deterministic-rules-v1"
PROMPT_VERSION = "evidence-brief-v1"
DATA_SOURCE = "mock"
NO_ADVICE_NOTICE = (
    "本简报仅基于系统实际提供的 Mock 行情与本地手工账本确定性汇总，"
    "不含财报/公告/新闻，不承诺收益，不构成确定性买卖指令或投资建议。"
)


class EvidenceRef(BaseModel):
    """Traceable pointer to a concrete record used to support a conclusion."""

    table: str
    record_id: int
    source: str
    source_version: str | None = None
    revision: int | None = None
    business_time: date | None = None
    disclosed_at: datetime | None = None
    captured_at: datetime | None = None
    quality_status: str | None = None
    field: str | None = None


class BriefStatement(BaseModel):
    """A single conclusion (fact / calculation / warning / position) with bound evidence."""

    kind: str
    label: str
    text: str
    evidence_refs: list[EvidenceRef] = Field(min_length=1)


class ResearchBrief(BaseModel):
    security_id: int
    code: str
    name: str
    as_of: datetime | None = None
    generated_at: datetime
    generation_mode: str = PROVIDER
    provider: str = PROVIDER
    model: str = MODEL
    prompt_version: str = PROMPT_VERSION
    data_source: str = DATA_SOURCE
    input_snapshot: str
    data_snapshot: str
    summary: str
    statements: list[BriefStatement] = Field(default_factory=list)
    evidence_refs: list[EvidenceRef] = Field(default_factory=list)
    uncertainties: list[str] = Field(default_factory=list)
    notice: str = NO_ADVICE_NOTICE


@dataclass(frozen=True)
class SecuritySnapshot:
    security_id: int
    code: str
    name: str
    exchange: str = ""
    industry: str | None = None


@dataclass(frozen=True)
class BarSnapshot:
    id: int
    business_time: date
    disclosed_at: datetime | None
    captured_at: datetime | None
    open: float
    high: float
    low: float
    close: float
    source: str
    source_version: str | None = None
    revision: int = 0
    quality_status: str = "ok"
    is_conflict: bool = False


@dataclass(frozen=True)
class PositionSnapshot:
    security_id: int
    quantity: float
    avg_cost: float
    total_cost: float
    unrealized_pnl: float | None = None
    evidence_tx_ids: list[int] = field(default_factory=list)


def ref_from_bar(bar: BarSnapshot, field_name: str | None = None) -> EvidenceRef:
    return EvidenceRef(
        table="market_bars",
        record_id=bar.id,
        source=bar.source,
        source_version=bar.source_version,
        revision=bar.revision,
        business_time=bar.business_time,
        disclosed_at=bar.disclosed_at,
        captured_at=bar.captured_at,
        quality_status=bar.quality_status,
        field=field_name,
    )


def ref_from_position(tx_id: int, field_name: str = "derived_position") -> EvidenceRef:
    return EvidenceRef(
        table="ledger_transactions",
        record_id=tx_id,
        source="manual_ledger",
        revision=None,
        quality_status="derived",
        field=field_name,
    )


def build_research_brief(
    security: SecuritySnapshot,
    bars: list[BarSnapshot],
    *,
    as_of: datetime | None = None,
    positions: list[PositionSnapshot] | None = None,
    generated_at: datetime | None = None,
) -> ResearchBrief:
    """Deterministically summarize evidence; every statement carries >= 1 EvidenceRef.

    `as_of` is enforced inside this pure function (not just by the caller) so no future
    bar can leak into a brief. When no usable bar exists, return an explicit empty brief
    rather than inventing numbers (R3/R4).
    """
    now = generated_at or datetime.now(UTC)
    available = [
        b
        for b in bars
        if (as_of is None or is_point_in_time_available(b.disclosed_at, b.business_time, as_of))
        and b.disclosed_at is not None
        and b.disclosed_at <= now
        and b.business_time <= now.date()
    ]
    available.sort(key=lambda b: (b.business_time, b.id))

    input_snapshot = f"security:{security.security_id}|as_of:{as_of.isoformat() if as_of else 'latest'}|provider:{PROVIDER}"
    data_snapshot = (
        f"bars:{len(available)}|first:{available[0].business_time if available else 'none'}"
        f"|last:{available[-1].business_time if available else 'none'}|source:{DATA_SOURCE}"
    )
    uncertainties = [
        "仅覆盖 Mock 日线行情与本地手工账本，不含财务报表、公告、新闻或实时行情。",
        "成本口径为含费用加权平均；估值采用最新未复权收盘价。",
    ]
    if not available:
        return ResearchBrief(
            security_id=security.security_id,
            code=security.code,
            name=security.name,
            as_of=as_of,
            generated_at=now,
            input_snapshot=input_snapshot,
            data_snapshot=data_snapshot,
            uncertainties=uncertainties,
            summary="暂无可用数据：在指定 as_of 时间点之前没有已披露的有效行情记录。",
            statements=[],
            evidence_refs=[],
        )

    statements: list[BriefStatement] = []
    first, last = available[0], available[-1]
    low_bar = min(available, key=lambda b: b.low)
    high_bar = max(available, key=lambda b: b.high)
    period_change = (last.close - first.close) / first.close * 100 if first.close > 0 else None

    statements.append(
        BriefStatement(
            kind="fact",
            label="最新可用收盘价",
            text=f"{last.close:.2f}（业务日 {last.business_time}，披露于 {last.disclosed_at}）",
            evidence_refs=[ref_from_bar(last, "close")],
        )
    )
    statements.append(
        BriefStatement(
            kind="calculation",
            label="区间价格与振幅",
            text=(
                f"最低 {low_bar.low:.2f} / 最高 {high_bar.high:.2f}，"
                f"共 {len(available)} 个已披露交易日"
            ),
            evidence_refs=[
                ref_from_bar(low_bar, "low"),
                ref_from_bar(high_bar, "high"),
            ],
        )
    )
    change_text = f"{period_change:+.2f}%" if period_change is not None else "--"
    statements.append(
        BriefStatement(
            kind="calculation",
            label="区间涨跌幅",
            text=f"{first.business_time} 至 {last.business_time} 收盘变动 {change_text}",
            evidence_refs=[ref_from_bar(first, "close"), ref_from_bar(last, "close")],
        )
    )

    quality_flags = [b for b in available if b.quality_status != "ok" or b.is_conflict]
    if quality_flags:
        statuses = sorted({b.quality_status for b in quality_flags})
        statements.append(
            BriefStatement(
                kind="warning",
                label="数据质量提醒",
                text=f"{len(quality_flags)} 条记录存在质量标记（{', '.join(statuses)}），请核验后使用。",
                evidence_refs=[ref_from_bar(b, "quality_status") for b in quality_flags],
            )
        )
        uncertainties.append("部分引用行情存在质量告警，结论可靠性受限。")
    else:
        statements.append(
            BriefStatement(
                kind="fact",
                label="数据质量",
                text="引用行情记录质量状态均为 ok。",
                evidence_refs=[ref_from_bar(last, "quality_status")],
            )
        )

    for pos in positions or []:
        if pos.security_id != security.security_id or pos.quantity <= 0:
            continue
        pnl_text = f"，浮动盈亏 {pos.unrealized_pnl:+.2f}" if pos.unrealized_pnl is not None else ""
        tx_refs = [ref_from_position(tx_id) for tx_id in pos.evidence_tx_ids]
        if not tx_refs:
            tx_refs = [ref_from_position(0, "derived_position_no_tx")]
        statements.append(
            BriefStatement(
                kind="position",
                label="当前持仓敞口（派生）",
                text=(
                    f"持有 {pos.quantity:.4f} 股，加权平均成本 {pos.avg_cost:.4f}，"
                    f"成本合计 {pos.total_cost:.2f}{pnl_text}"
                ),
                evidence_refs=[*tx_refs, ref_from_bar(last, "latest_close")],
            )
        )

    # Flatten unique refs preserving order of first appearance.
    unique_refs: list[EvidenceRef] = []
    seen: set[tuple] = set()
    for st in statements:
        for r in st.evidence_refs:
            key = (r.table, r.record_id, r.field)
            if key not in seen:
                seen.add(key)
                unique_refs.append(r)

    summary = (
        f"{security.name}（{security.code}.{security.exchange}）"
        f"在 {len(available)} 个已披露交易日内的最新收盘 {last.close:.2f}，区间变动 {change_text}；"
        f"质量告警 {len(quality_flags)} 条。结论均附证据来源，仅供研究辅助。"
    )
    return ResearchBrief(
        security_id=security.security_id,
        code=security.code,
        name=security.name,
        as_of=as_of,
        generated_at=now,
        input_snapshot=input_snapshot,
        data_snapshot=data_snapshot,
        uncertainties=uncertainties,
        summary=summary,
        statements=statements,
        evidence_refs=unique_refs,
    )
