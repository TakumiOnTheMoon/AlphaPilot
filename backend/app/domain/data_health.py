"""Phase V Stage 3: pure-function local database health assessment."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import date

HEALTH_NOTE = (
    "数据健康体检仅统计本地 PostgreSQL 已入库数据：近期 10 个交易日检查可信未复权日 K 覆盖，"
    "近 7 天 sync_job_runs 成功率按成功/(成功+失败)计算（锁跳过不计入失败），"
    "告警命中为近 7 天 alert_events 数量。仅研究辅助，不构成投资建议。"
)


@dataclass(frozen=True)
class DataHealthInput:
    stock_count: int = 0
    bar_count: int = 0
    earliest_trade_date: date | None = None
    latest_trade_date: date | None = None
    expected_trading_days: Sequence[date] = ()
    covered_trading_days: Iterable[date] = ()
    sync_statuses_7d: Sequence[str] = ()
    alert_hits_7d: int = 0
    quality_ok_pct: float | None = None
    recent_window_days: int = 10


@dataclass
class DataHealthAssessment:
    status: str
    stock_count: int
    bar_count: int
    earliest_trade_date: date | None
    latest_trade_date: date | None
    recent_window_days: int
    missing_trading_days: int
    missing_dates: list[date] = field(default_factory=list)
    sync_success_rate_7d: float | None = None
    sync_success_count_7d: int = 0
    sync_failed_count_7d: int = 0
    sync_skipped_count_7d: int = 0
    alert_hits_7d: int = 0
    reasons: list[str] = field(default_factory=list)
    note: str = HEALTH_NOTE


def assess_data_health(data: DataHealthInput) -> DataHealthAssessment:
    """Derive health status and diagnostics from already-loaded local aggregates."""
    window = max(1, int(data.recent_window_days))
    expected = sorted(set(data.expected_trading_days))[-window:]
    covered = set(data.covered_trading_days)
    missing_dates = [day for day in expected if day not in covered]

    success = sum(1 for s in data.sync_statuses_7d if s == "success")
    failed = sum(1 for s in data.sync_statuses_7d if s == "failed")
    skipped = sum(1 for s in data.sync_statuses_7d if s == "skipped")
    terminal = success + failed
    success_rate = round(success / terminal * 100.0, 2) if terminal > 0 else None

    reasons: list[str] = []
    if data.stock_count == 0:
        reasons.append("本地证券主数据为空，请先执行 seed_mock 或同步")
    if data.bar_count == 0:
        reasons.append("本地日 K 数据为空")
    if missing_dates:
        reasons.append(f"近期 {len(missing_dates)} 个交易日缺少可信日 K")
    if success_rate is not None and success_rate < 80:
        reasons.append("近 7 天同步成功率低于 80%")
    if data.quality_ok_pct is not None and data.quality_ok_pct < 95:
        reasons.append("数据质量通过率低于 95%")
    status = "healthy" if not reasons else "attention"
    return DataHealthAssessment(
        status=status,
        stock_count=int(data.stock_count),
        bar_count=int(data.bar_count),
        earliest_trade_date=data.earliest_trade_date,
        latest_trade_date=data.latest_trade_date,
        recent_window_days=window,
        missing_trading_days=len(missing_dates),
        missing_dates=missing_dates,
        sync_success_rate_7d=success_rate,
        sync_success_count_7d=success,
        sync_failed_count_7d=failed,
        sync_skipped_count_7d=skipped,
        alert_hits_7d=int(data.alert_hits_7d),
        reasons=reasons,
    )
