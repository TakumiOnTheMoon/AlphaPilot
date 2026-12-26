"""F13: pure-function zero-side-effect watchlist daily digest preview."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

RESONANCE_THRESHOLD = 3
SNAPSHOT_CHANGE_LIMIT = 3

DIGEST_PREVIEW_NOTICE = (
    "自选股每日巡检摘要预览：只读汇总，不写数据库、不发通知、不接入券商；"
    "仅研究辅助，不构成投资建议。"
)


@dataclass(frozen=True)
class DigestPreviewResult:
    symbols: list[str]
    resonance: list[dict[str, Any]]
    snapshot_changes: list[dict[str, Any]]
    quality_audit: dict[str, Any]
    markdown_summary: str
    notice: str = DIGEST_PREVIEW_NOTICE


def _fmt(value: Any, digits: int = 2) -> str:
    if value is None or not isinstance(value, (int, float)):
        return "—"
    return f"{float(value):.{digits}f}"


def build_watchlist_digest_preview(
    symbols: list[str],
    resonance_rows: list[dict[str, Any]],
    snapshot_diffs: list[dict[str, Any]],
    quality_audit: dict[str, Any] | None = None,
) -> DigestPreviewResult:
    """Assemble structured JSON + a concise Telegram-ready Markdown summary."""
    resonance = [
        row for row in resonance_rows if int(row.get("long_count", 0)) >= RESONANCE_THRESHOLD
    ]
    resonance.sort(key=lambda r: (-int(r.get("long_count", 0)), str(r.get("symbol", ""))))
    changes = sorted(
        snapshot_diffs,
        key=lambda d: (-float(d.get("score", 0.0)), str(d.get("symbol", ""))),
    )[:SNAPSHOT_CHANGE_LIMIT]
    audit = quality_audit or {
        "has_audit": False,
        "total_issues": 0,
        "by_severity": {},
        "top_issues": [],
    }

    lines = ["AlphaPilot 自选股每日巡检摘要"]
    if resonance:
        lines.append(
            "多头共振（≥3 策略）："
            + "、".join(f"{r.get('symbol')} {r['long_count']}/5" for r in resonance)
        )
    else:
        lines.append("多头共振（≥3 策略）：暂无")
    if changes:
        lines.append(
            "快照变化 Top 3："
            + "、".join(f"{c.get('symbol')} Δ={_fmt(c.get('score'))}" for c in changes)
        )
    else:
        lines.append("快照变化 Top 3：暂无可对比快照")
    if audit.get("has_audit"):
        lines.append(
            f"数据质量巡检：{int(audit.get('total_issues', 0))} 项异常"
            + (f"（{audit.get('by_severity')}）" if audit.get("by_severity") else "")
        )
    else:
        lines.append("数据质量巡检：暂无巡检记录")
    lines.append("仅研究辅助，不构成投资建议。")

    return DigestPreviewResult(
        symbols=symbols,
        resonance=resonance,
        snapshot_changes=[{k: v for k, v in item.items() if k != "score"} for item in changes],
        quality_audit=audit,
        markdown_summary="\n".join(lines),
    )
