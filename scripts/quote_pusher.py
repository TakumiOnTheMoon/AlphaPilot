#!/usr/bin/env python3
"""Phase T: standalone zero-dependency quote pusher for overseas (ingest) deployments.

Run on a CN-connected device; pushes Tencent (primary) / Sina (fallback) quotes to
`POST /api/v1/market/quotes/ingest` with X-Ingest-Token. Standard library only.
"""

from __future__ import annotations

import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, time
from zoneinfo import ZoneInfo

SHANGHAI = ZoneInfo("Asia/Shanghai")
TENCENT_URL = "https://qt.gtimg.cn/q="
SINA_URL = "https://hq.sinajs.cn/list="
WINDOWS = ((time(9, 15), time(11, 30)), (time(13, 0), time(15, 5)))
TENCENT_RE = re.compile(r'v_([a-z]{2})(\d{6})="([^"]*)"', re.I)
SINA_RE = re.compile(r'var\s+hq_str_([a-z]{2})(\d{6})="([^"]*)"', re.I)


def normalize_symbol(raw: str) -> tuple[str, str]:
    token = raw.strip().upper()
    if "." in token:
        code, _, ex = token.partition(".")
        if len(code) == 6 and code.isdigit() and ex in {"SH", "SZ", "BJ"}:
            return code, ex
    if len(token) == 8 and token[:2] in {"SH", "SZ", "BJ"} and token[2:].isdigit():
        return token[2:], token[:2]
    if len(token) == 6 and token.isdigit():
        return token, ("SH" if token[0] == "6" else "SZ" if token[0] in "03" else "BJ")
    raise ValueError(f"invalid symbol: {raw}")


def to_source_symbol(code: str, exchange: str) -> str:
    return {"SH": "sh", "SZ": "sz", "BJ": "bj"}[exchange] + code


def is_trading_session(now: datetime | None = None) -> bool:
    local = (now or datetime.now(SHANGHAI)).astimezone(SHANGHAI)
    if local.weekday() >= 5:
        return False
    return any(start <= local.time() <= end for start, end in WINDOWS)


def http_get(url: str, headers: dict[str, str], timeout: float = 5.0) -> str:
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310
        return resp.read().decode("gbk", errors="replace")


def _iso_compact(raw: str) -> str:
    try:
        return datetime.strptime(raw[:14], "%Y%m%d%H%M%S").replace(tzinfo=SHANGHAI).isoformat()
    except ValueError:
        return ""


def parse_tencent(text: str) -> list[dict]:
    out: list[dict] = []
    for prefix, code, payload in TENCENT_RE.findall(text or ""):
        fields = payload.split("~")
        if len(fields) < 6:
            continue
        try:
            price = float(fields[3])
        except ValueError:
            continue
        if price <= 0:
            continue
        try:
            pct = float(fields[32]) if len(fields) > 32 and fields[32] else 0.0
        except ValueError:
            pct = 0.0
        try:
            volume = float(fields[36]) if len(fields) > 36 and fields[36] else 0.0
        except ValueError:
            volume = 0.0
        ts = ""
        if len(fields) > 30 and len(fields[30]) >= 14 and fields[30][:14].isdigit():
            ts = _iso_compact(fields[30])
        out.append(
            {
                "symbol": f"{code}.{prefix.upper()}",
                "code": code,
                "exchange": prefix.upper(),
                "name": fields[1].strip() or None,
                "price": price,
                "change_pct": pct,
                "volume": volume,
                "timestamp": ts,
                "source": "tencent",
            }
        )
    return out


def parse_sina(text: str) -> list[dict]:
    out: list[dict] = []
    for prefix, code, payload in SINA_RE.findall(text or ""):
        fields = payload.split(",")
        if len(fields) < 32 or "-" not in fields[30]:
            continue
        try:
            price = float(fields[3])
            prev = float(fields[2])
        except ValueError:
            continue
        if price <= 0:
            continue
        pct = (price - prev) / prev * 100.0 if prev > 0 else 0.0
        try:
            volume = float(fields[8]) if fields[8] else 0.0
        except ValueError:
            volume = 0.0
        try:
            ts = datetime.strptime(f"{fields[30]} {fields[31]}", "%Y-%m-%d %H:%M:%S").replace(
                tzinfo=SHANGHAI
            ).isoformat()
        except ValueError:
            ts = ""
        out.append(
            {
                "symbol": f"{code}.{prefix.upper()}",
                "code": code,
                "exchange": prefix.upper(),
                "name": fields[0].strip() or None,
                "price": price,
                "change_pct": round(pct, 2),
                "volume": volume,
                "timestamp": ts,
                "source": "sina",
            }
        )
    return out


def fetch_quotes(symbols: list[str], source: str) -> list[dict]:
    keys = ",".join(to_source_symbol(*normalize_symbol(s)) for s in symbols)
    headers = {"User-Agent": "AlphaPilot-Pusher/1.0"}
    if source == "tencent":
        return parse_tencent(http_get(TENCENT_URL + keys, headers))
    headers["Referer"] = "https://finance.sina.com.cn"
    return parse_sina(http_get(SINA_URL + keys, headers))


def push(target_url: str, token: str, quotes: list[dict], timeout: float = 8.0) -> str:
    body = json.dumps({"quotes": quotes}).encode("utf-8")
    req = urllib.request.Request(
        target_url,
        data=body,
        method="POST",
        headers={
            "Content-Type": "application/json",
            "X-Ingest-Token": token,
            "User-Agent": "AlphaPilot-Pusher/1.0",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310
        return resp.read().decode("utf-8", errors="replace")


def main() -> int:
    target_url = os.environ.get("TARGET_URL", "").strip()
    token = os.environ.get("INGEST_TOKEN", "").strip()
    symbols = [s.strip() for s in os.environ.get("SYMBOLS", "").split(",") if s.strip()]
    try:
        interval = max(1, int(os.environ.get("INTERVAL_SECONDS", "15")))
    except ValueError:
        interval = 15
    if not target_url or not token or not symbols:
        print("TARGET_URL, INGEST_TOKEN and SYMBOLS are required", file=sys.stderr)
        return 2
    if not target_url.rstrip("/").endswith("/ingest"):
        target_url = target_url.rstrip("/") + "/api/v1/market/quotes/ingest"
    failures = 0
    active = "tencent"
    while True:
        if not is_trading_session():
            time.sleep(min(60, interval))
            continue
        quotes: list[dict] = []
        try:
            quotes = fetch_quotes(symbols, active)
        except Exception as exc:  # noqa: BLE001
            print(f"{active} quote fetch failed: {exc}", file=sys.stderr)
        if quotes:
            failures = 0
            try:
                print(push(target_url, token, quotes))
            except urllib.error.HTTPError as exc:
                print(
                    f"push HTTP {exc.code}: {exc.read().decode(errors='replace')}",
                    file=sys.stderr,
                )
            except Exception as exc:  # noqa: BLE001
                print(f"push failed: {exc}", file=sys.stderr)
        else:
            failures += 1
            if active == "tencent" and failures >= 3:
                active = "sina"
                failures = 0
                print("tencent failed 3 times -> fallback to sina", file=sys.stderr)
        time.sleep(interval)


if __name__ == "__main__":
    raise SystemExit(main())

