"""异步重试/退避工具。"""
from __future__ import annotations

from typing import Callable, TypeVar, Optional

T = TypeVar("T")

RETRYABLE_STATUSES = {429, 500, 502, 503, 504}


def is_retryable_error(exception: Exception) -> bool:
    msg = str(exception).lower()
    retryable_keywords = [
        "429", "ratelimit", "rate limit", "too many requests",
        "503", "502", "504", "timeout", "connection",
    ]
    return any(kw in msg for kw in retryable_keywords)


async def async_retry(
    fn: Callable[..., T],
    *args,
    max_retries: int = 3,
    base_delay: float = 2.0,
    backoff_factor: float = 2.0,
    max_delay: float = 30.0,
    retryable_check: Optional[Callable[[Exception], bool]] = None,
    **kwargs,
) -> T:
    """异步重试，指数退避。"""
    import asyncio

    _check = retryable_check or is_retryable_error
    last_exc: Optional[Exception] = None

    for attempt in range(max_retries + 1):
        try:
            return await fn(*args, **kwargs)
        except Exception as exc:
            last_exc = exc
            if attempt == max_retries or not _check(exc):
                raise
            delay = min(base_delay * (backoff_factor**attempt), max_delay)
            await asyncio.sleep(delay)

    assert last_exc is not None
    raise last_exc
