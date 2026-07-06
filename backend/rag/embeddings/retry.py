import time
from collections.abc import Callable
from typing import TypeVar

T = TypeVar("T")


def retry_with_backoff(
    func: Callable[[], T],
    retryable_exceptions: tuple[type[BaseException], ...],
    max_retries: int,
    base_delay_seconds: float,
) -> T:
    attempt = 0
    while True:
        try:
            return func()
        except retryable_exceptions:
            if attempt >= max_retries:
                raise
            time.sleep(base_delay_seconds * (2**attempt))
            attempt += 1
