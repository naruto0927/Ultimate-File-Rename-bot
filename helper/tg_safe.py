# ----------------------------------------
# Centralized, FloodWait-aware Telegram call wrapper.
#
# Any Telegram/Pyrogram operation that can be rate-limited (download,
# upload, message edits, thumbnail fetches, etc.) should go through
# `safe_call` instead of being awaited directly. This is the single
# place that decides how FloodWait is handled across the whole bot,
# so we never scatter ad-hoc `except FloodWait` / `asyncio.sleep(N)`
# blocks around the codebase.
# ----------------------------------------
import asyncio
import logging

try:
    from pyrogram.errors import FloodWait
except ImportError:  # pragma: no cover - only hit in environments without
    # pyrogram installed (e.g. this project's own unit tests for the
    # retry logic in isolation). Production always has pyrogram; tests
    # monkeypatch this module's FloodWait attribute with a lightweight
    # stand-in instead.
    class FloodWait(Exception):
        def __init__(self, value=0):
            super().__init__(f"FloodWait {value}")
            self.value = value

logger = logging.getLogger(__name__)

# Hard ceiling so a pathological, repeatedly-flood-waited call can't
# stall a worker forever. Bounded retries, not unbounded looping.
DEFAULT_MAX_RETRIES = 5

# If Telegram ever asks for a genuinely huge wait, log it loudly -
# something is probably wrong (e.g. we're hammering the same call).
LONG_WAIT_WARN_THRESHOLD = 60


async def safe_call(func, *args, max_retries: int = DEFAULT_MAX_RETRIES, op_name: str | None = None, **kwargs):
    """
    Call `func(*args, **kwargs)` (an async Pyrogram bound method, e.g.
    `client.download_media`) and transparently retry on FloodWait.

    IMPORTANT: pass the callable itself (client.download_media), not an
    already-created coroutine, since a coroutine object can only be
    awaited once and FloodWait retries need a *fresh* call each time.

    On success: returns whatever `func` returns.
    On FloodWait: waits exactly as long as Telegram asked, then retries
    the SAME operation (with the same args/kwargs) - it does not restart
    the surrounding job, re-download a file from scratch, or duplicate
    an upload; it only redoes the one rate-limited API call.
    On non-FloodWait errors: the exception propagates immediately and
    is never swallowed here - callers remain responsible for job-level
    error handling/logging.
    On exhausted retries: the original FloodWait is re-raised so the
    caller sees the real error instead of a silent failure.
    """
    name = op_name or getattr(func, "__qualname__", getattr(func, "__name__", "telegram_call"))
    attempt = 0
    while True:
        try:
            return await func(*args, **kwargs)
        except FloodWait as e:
            attempt += 1
            wait_for = int(getattr(e, "value", None) or getattr(e, "x", 0) or 0) + 1

            if wait_for >= LONG_WAIT_WARN_THRESHOLD:
                logger.warning(
                    "FloodWait on %s: Telegram asked for a long wait (%ss, attempt %s/%s)",
                    name, wait_for, attempt, max_retries,
                )
            else:
                logger.info(
                    "FloodWait on %s: sleeping %ss (attempt %s/%s)",
                    name, wait_for, attempt, max_retries,
                )

            if attempt > max_retries:
                logger.error(
                    "FloodWait on %s: exceeded %s retries, giving up (last wait=%ss)",
                    name, max_retries, wait_for,
                )
                raise

            await asyncio.sleep(wait_for)
            # loop and retry the same operation


class Throttle:
    """
    Simple wall-clock throttle for anything that would otherwise fire on
    every progress callback (message edits, log lines, etc.). Keeps its
    own last-fired timestamp so multiple independent progress bars don't
    interfere with each other.
    """

    __slots__ = ("interval", "_last")

    def __init__(self, interval: float = 3.0):
        self.interval = interval
        self._last = 0.0

    def ready(self, now: float | None = None) -> bool:
        import time
        now = now if now is not None else time.time()
        if now - self._last >= self.interval:
            self._last = now
            return True
        return False
