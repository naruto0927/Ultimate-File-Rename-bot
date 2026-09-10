# ----------------------------------------
# Fixed-size async worker-pool queue.
#
# Replaces "spawn an unbounded asyncio.create_task per incoming file"
# with:
#
#     incoming file -> Job -> asyncio.Queue -> worker 1..N -> handler()
#
# Only a fixed number of jobs are ever being actively processed
# (downloaded/converted/uploaded) at once, no matter how many files a
# user throws at the bot at once. Everything else waits its turn in the
# queue - which is exactly what stops us from hammering Telegram with
# concurrent GetFile/upload calls and triggering FloodWait storms.
#
# One job failing (any exception) never kills a worker: the worker
# logs it, marks the job failed and immediately goes back to pulling
# the next job.
# ----------------------------------------
from __future__ import annotations

import asyncio
import logging
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable, Optional

logger = logging.getLogger(__name__)

# Valid lifecycle states for a job. Handlers are free to set
# job.status to any of the intermediate values (downloading,
# processing, uploading) as they progress; the queue itself only ever
# sets: queued -> processing -> (completed | failed | cancelled).
JOB_STATES = {
    "queued",
    "downloading",
    "processing",
    "uploading",
    "completed",
    "failed",
    "cancelled",
}


@dataclass
class Job:
    job_id: str
    payload: Any
    handler: Callable[["Job"], Awaitable[None]]
    status: str = "queued"
    error: Optional[str] = None
    created_at: float = field(default_factory=time.time)
    started_at: Optional[float] = None
    finished_at: Optional[float] = None


class JobQueue:
    """A named, fixed-worker-count asyncio.Queue wrapper."""

    def __init__(self, worker_count: int = 2, name: str = "jobqueue"):
        self.worker_count = max(1, int(worker_count))
        self.name = name
        self._queue: "asyncio.Queue[Job]" = asyncio.Queue()
        self._workers: list[asyncio.Task] = []
        self._started = False

    # -- lifecycle -----------------------------------------------------

    def start(self) -> None:
        """Idempotent. Must be called from inside a running event loop
        (e.g. from the first message handler invocation), not at
        import time."""
        if self._started:
            return
        self._started = True
        for i in range(self.worker_count):
            task = asyncio.create_task(self._worker_loop(i), name=f"{self.name}-worker-{i}")
            self._workers.append(task)
        logger.info("%s: started %d worker(s)", self.name, self.worker_count)

    async def shutdown(self, wait: bool = True) -> None:
        """Graceful shutdown: stop pulling new jobs, optionally let the
        currently in-flight jobs finish, then cancel the worker tasks."""
        if not self._started:
            return
        if wait:
            await self._queue.join()
        for task in self._workers:
            task.cancel()
        await asyncio.gather(*self._workers, return_exceptions=True)
        self._workers.clear()
        self._started = False
        logger.info("%s: shut down", self.name)

    # -- submission ------------------------------------------------

    async def put(self, handler: Callable[["Job"], Awaitable[None]], payload: Any) -> Job:
        """Enqueue a job. Returns immediately - the job runs whenever a
        worker becomes free. Never spawns a task per-call; this is the
        only entry point into the pool."""
        self.start()
        job = Job(job_id=uuid.uuid4().hex[:10], payload=payload, handler=handler)
        await self._queue.put(job)
        return job

    def qsize(self) -> int:
        return self._queue.qsize()

    # -- worker loop -----------------------------------------------

    async def _worker_loop(self, idx: int) -> None:
        logger.info("%s worker-%d: started", self.name, idx)
        while True:
            job = await self._queue.get()
            job.status = "processing"
            job.started_at = time.time()
            try:
                await job.handler(job)
                if job.status not in ("failed", "cancelled"):
                    job.status = "completed"
            except asyncio.CancelledError:
                job.status = "cancelled"
                # Let the worker task itself be cancelled on shutdown;
                # re-raise so the outer gather() sees it.
                self._queue.task_done()
                raise
            except Exception as e:  # noqa: BLE001 - intentional: job isolation boundary
                job.status = "failed"
                job.error = str(e)
                logger.exception(
                    "%s worker-%d: job %s failed", self.name, idx, job.job_id
                )
            finally:
                job.finished_at = time.time()
                self._queue.task_done()
