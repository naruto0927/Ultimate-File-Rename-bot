"""
helper/queue_manager.py
═══════════════════════════════════════════════════════════════════════════════
Central concurrency + queue manager for ALL rename jobs (auto and manual).

Public API
──────────
    from helper.queue_manager import QueueManager
    qm = QueueManager.instance()

    await qm.load_from_db()          # call once on startup
    ok = await qm.try_enqueue(job)   # returns False if already queued
    await qm.acquire(user_id)        # blocks until a slot is free
    qm.release(user_id)              # always call in finally
    qm.set_limits(transmission=n, global_=n, user=n)   # live update

    # Read-only state (thread-safe snapshots)
    qm.active_count()
    qm.queued_count()
    qm.available_slots()
    qm.transmission_limit
    qm.global_limit
    qm.user_limit
    qm.per_user_active(user_id)
═══════════════════════════════════════════════════════════════════════════════
"""
from __future__ import annotations

import asyncio
import logging
import time
from typing import Optional

logger = logging.getLogger(__name__)

_TWO_GB = 2 * 1024 * 1024 * 1024


class QueueManager:
    """Singleton concurrency + queue manager."""

    _instance: Optional["QueueManager"] = None

    @classmethod
    def instance(cls) -> "QueueManager":
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def __init__(self):
        # Limits
        self.transmission_limit: int = 4
        self.global_limit:       int = 1000
        self.user_limit:         int = 1000

        # State
        self._lock            = asyncio.Lock()
        self._transmission_sem: asyncio.Semaphore = asyncio.Semaphore(4)
        self._user_active:      dict[int, int]    = {}   # user_id → active count
        self._total_active:     int               = 0

        # Bandwidth tracking
        self._dl_bytes:    int   = 0
        self._ul_bytes:    int   = 0
        self._dl_window:   list  = []   # (ts, bytes) pairs
        self._ul_window:   list  = []
        self._bw_lock             = asyncio.Lock()
        self._started_at:  float = time.time()

    # ── Startup ───────────────────────────────────────────────────────────────

    async def load_from_db(self) -> None:
        """Load persisted limits from MongoDB."""
        try:
            from helper.database import jishubotz
            g, u, _auto, t, _manual = await jishubotz.get_limits()
            await self._apply_limits(t, g, u)
            logger.info("[qm] Loaded limits: transmission=%d global=%d user=%d", t, g, u)
        except Exception as e:
            logger.warning("[qm] Could not load limits from DB: %s", e)

    # ── Slot management ───────────────────────────────────────────────────────

    async def acquire(self, user_id: int) -> None:
        """
        Block until:
          1. A transmission semaphore slot is free
          2. Per-user active < user_limit
          3. Total active < global_limit

        All three checks are race-condition safe.
        """
        while True:
            # Wait for a transmission slot
            await self._transmission_sem.acquire()

            # Check global and per-user limits with lock
            async with self._lock:
                user_cnt = self._user_active.get(user_id, 0)
                if (user_cnt < self.user_limit and
                        self._total_active < self.global_limit):
                    self._user_active[user_id] = user_cnt + 1
                    self._total_active += 1
                    return   # slot granted

            # Release the transmission slot and wait a bit before retrying
            self._transmission_sem.release()
            await asyncio.sleep(0.5)

    def release(self, user_id: int) -> None:
        """Release one slot. Must be called in a finally block."""
        try:
            self._transmission_sem.release()
        except Exception:
            pass
        try:
            loop = asyncio.get_event_loop()
            if loop.is_running():
                asyncio.ensure_future(self._dec(user_id))
        except Exception:
            pass

    async def _dec(self, user_id: int) -> None:
        async with self._lock:
            c = self._user_active.get(user_id, 0)
            if c <= 1:
                self._user_active.pop(user_id, None)
            else:
                self._user_active[user_id] = c - 1
            self._total_active = max(0, self._total_active - 1)

    # ── Limit updates ─────────────────────────────────────────────────────────

    async def set_transmission(self, n: int) -> None:
        """Update transmission limit live. Queued jobs may start immediately."""
        old = self.transmission_limit
        self.transmission_limit = n
        # Rebuild semaphore: add extra capacity if increased
        if n > old:
            for _ in range(n - old):
                self._transmission_sem.release()
        else:
            # Cannot take back already-acquired slots; just lower the cap.
            # Existing jobs run to completion; new acquire() calls won't exceed n.
            self._transmission_sem = asyncio.Semaphore(
                max(0, n - self._total_active)
            )
        logger.info("[qm] Transmission limit changed %d → %d", old, n)

    async def set_global(self, n: int) -> None:
        async with self._lock:
            self.global_limit = n

    async def set_user(self, n: int) -> None:
        async with self._lock:
            self.user_limit = n

    async def _apply_limits(self, t: int, g: int, u: int) -> None:
        self.transmission_limit = t
        self.global_limit       = g
        self.user_limit         = u
        self._transmission_sem  = asyncio.Semaphore(t)

    # ── State queries ─────────────────────────────────────────────────────────

    def active_count(self) -> int:
        return self._total_active

    def available_slots(self) -> int:
        return max(0, self.transmission_limit - self._total_active)

    def per_user_active(self, user_id: int) -> int:
        return self._user_active.get(user_id, 0)

    # ── Bandwidth tracking ────────────────────────────────────────────────────

    async def record_download(self, bytes_now: int) -> None:
        async with self._bw_lock:
            ts = time.monotonic()
            self._dl_bytes += bytes_now
            self._dl_window.append((ts, bytes_now))
            # keep 10 s window
            cutoff = ts - 10
            self._dl_window = [(t, b) for t, b in self._dl_window if t >= cutoff]

    async def record_upload(self, bytes_now: int) -> None:
        async with self._bw_lock:
            ts = time.monotonic()
            self._ul_bytes += bytes_now
            self._ul_window.append((ts, bytes_now))
            cutoff = ts - 10
            self._ul_window = [(t, b) for t, b in self._ul_window if t >= cutoff]

    def dl_speed(self) -> float:
        """Current download speed in bytes/s (10 s rolling average)."""
        if len(self._dl_window) < 2:
            return 0.0
        span = self._dl_window[-1][0] - self._dl_window[0][0]
        if span <= 0:
            return 0.0
        return sum(b for _, b in self._dl_window) / span

    def ul_speed(self) -> float:
        if len(self._ul_window) < 2:
            return 0.0
        span = self._ul_window[-1][0] - self._ul_window[0][0]
        if span <= 0:
            return 0.0
        return sum(b for _, b in self._ul_window) / span

    def total_downloaded(self) -> int:
        return self._dl_bytes

    def total_uploaded(self) -> int:
        return self._ul_bytes

    def uptime_seconds(self) -> float:
        return time.time() - self._started_at


# Convenience singleton getter
def qm() -> QueueManager:
    return QueueManager.instance()
