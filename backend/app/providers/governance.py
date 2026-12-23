"""Provider call governance: timeout, retry, rate-limit, error classification (ADR-0006)."""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import TypeVar

from app.core.errors import (
    ProviderAccessDeniedError,
    ProviderError,
    ProviderRateLimitedError,
    ProviderTimeoutError,
)

T = TypeVar("T")


@dataclass
class RetryPolicy:
    max_retries: int = 3
    backoff_base: float = 0.5


@dataclass
class RateLimiter:
    """Simple token/sleep rate limiter (per provider)."""

    permits_per_second: float = 5.0
    _last_call: float = field(default=0.0, init=False)

    def acquire(self) -> None:
        if self.permits_per_second <= 0:
            raise ProviderRateLimitedError("rate limit configured to zero")
        min_interval = 1.0 / self.permits_per_second
        now = time.monotonic()
        wait = min_interval - (now - self._last_call)
        if wait > 0:
            time.sleep(wait)
        self._last_call = time.monotonic()


@dataclass
class ProviderInvoker:
    """Executes provider calls with timeout, retry and rate limiting."""

    timeout_seconds: float = 10.0
    retry: RetryPolicy = field(default_factory=RetryPolicy)
    rate_limiter: RateLimiter = field(default_factory=RateLimiter)

    def invoke(self, operation: Callable[[], T], *, deadline_seconds: float | None = None) -> T:
        budget = deadline_seconds if deadline_seconds is not None else self.timeout_seconds
        deadline = time.monotonic() + budget
        attempts = 0
        last_exc: Exception | None = None
        while attempts <= self.retry.max_retries:
            attempts += 1
            if time.monotonic() > deadline:
                raise ProviderTimeoutError("provider call exceeded time budget")
            self.rate_limiter.acquire()
            started = time.monotonic()
            try:
                result = operation()
            except (ProviderAccessDeniedError, ProviderRateLimitedError):
                raise
            except ProviderTimeoutError as exc:
                last_exc = exc
            except ProviderError as exc:
                last_exc = exc
            except Exception as exc:  # noqa: BLE001
                last_exc = ProviderError(f"provider call failed: {exc}")
            else:
                if time.monotonic() - started > budget:
                    raise ProviderTimeoutError("provider call exceeded time budget")
                return result
            if attempts > self.retry.max_retries:
                break
            sleep_for = self.retry.backoff_base * (2 ** (attempts - 1))
            if time.monotonic() + sleep_for > deadline:
                raise ProviderTimeoutError("retry would exceed time budget")
            time.sleep(sleep_for)
        assert last_exc is not None
        if isinstance(last_exc, ProviderError):
            raise last_exc
        raise ProviderError(str(last_exc))
