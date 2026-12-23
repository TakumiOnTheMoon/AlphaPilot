from datetime import UTC, date, datetime

from app.domain.quality import DataQualityValidator, is_point_in_time_available
from app.providers.contracts import BarDTO


def _bar(**overrides) -> BarDTO:
    base = {
        "code": "600000",
        "exchange": "SH",
        "trade_date": date(2026, 1, 5),
        "open": 10.0,
        "high": 11.0,
        "low": 9.0,
        "close": 10.5,
        "volume": 1000.0,
        "amount": 10500.0,
        "business_time": date(2026, 1, 5),
        "disclosed_at": datetime(2026, 1, 5, 9, tzinfo=UTC),
        "source": "mock",
    }
    base.update(overrides)
    return BarDTO(**base)


def test_valid_bar_ok():
    r = DataQualityValidator().validate_bar(_bar())
    assert r.is_ok
    assert r.status == "ok"


def test_ohlc_invalid():
    r = DataQualityValidator().validate_bar(_bar(high=9.5, low=10.5))
    assert not r.is_ok
    assert any(i.code == "ohlc_invalid" for i in r.issues)


def test_negative_price():
    r = DataQualityValidator().validate_bar(_bar(open=-1.0))
    assert not r.is_ok
    assert any(i.code == "negative_price" for i in r.issues)


def test_disclosed_before_business():
    r = DataQualityValidator().validate_bar(_bar(disclosed_at=datetime(2026, 1, 4, 9, tzinfo=UTC)))
    assert any(i.code == "disclosed_before_business" for i in r.issues)


def test_point_in_time_requires_disclosed():
    as_of = datetime(2026, 1, 6, 0, tzinfo=UTC)
    assert is_point_in_time_available(datetime(2026, 1, 5, 9, tzinfo=UTC), date(2026, 1, 5), as_of)
    assert not is_point_in_time_available(None, date(2026, 1, 5), as_of)
    assert not is_point_in_time_available(
        datetime(2026, 1, 7, 9, tzinfo=UTC), date(2026, 1, 5), as_of
    )
