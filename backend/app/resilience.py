"""Deadlines, bounded retries and unknown-outcome handling for dependency calls.

Reads may be retried a bounded number of times. Writes are attempted once: if the acknowledgement is
lost, the outcome is unknown and is reported, never silently retried.
"""

import asyncio
from collections.abc import Awaitable, Callable
from typing import TypeVar

T = TypeVar("T")


class DependencyTimeout(Exception):
    """The dependency did not answer within the deadline."""


class UnknownRemoteOutcome(Exception):
    """A write timed out after it may have landed. The caller must reconcile, not assume failure."""


async def with_deadline(make: Callable[[], Awaitable[T]], deadline_s: float) -> T:
    try:
        return await asyncio.wait_for(make(), timeout=deadline_s)
    except TimeoutError as exc:
        raise DependencyTimeout("dependency deadline exceeded") from exc


async def read_with_retries(
    make: Callable[[], Awaitable[T]],
    *,
    deadline_s: float,
    retries: int,
    transient: tuple[type[Exception], ...],
    on_retry: Callable[[], None] | None = None,
    backoff_s: float = 0.01,
) -> tuple[T, int]:
    """Return (value, attempts). Retries only on timeouts and listed transient errors."""
    if retries < 0:
        raise ValueError("retries must be zero or more")
    last: Exception | None = None
    attempts = 0
    for attempt in range(retries + 1):
        attempts += 1
        try:
            return await with_deadline(make, deadline_s), attempts
        except (DependencyTimeout, *transient) as exc:
            last = exc
            if attempt < retries:
                if on_retry is not None:
                    on_retry()
                await asyncio.sleep(backoff_s * (2**attempt))
    assert last is not None
    raise last


async def write_once(make: Callable[[], Awaitable[T]], *, deadline_s: float) -> T:
    """One attempt. A timeout means the outcome is unknown, so it is surfaced rather than retried."""
    try:
        return await with_deadline(make, deadline_s)
    except DependencyTimeout as exc:
        raise UnknownRemoteOutcome("acknowledgement lost; outcome unknown and not retried") from exc
