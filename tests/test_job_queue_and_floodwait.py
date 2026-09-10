"""
Focused, dependency-free tests for the new queue + FloodWait-retry
logic (helper/job_queue.py, helper/tg_safe.py). These do not touch
Telegram/Pyrogram/Mongo at all, so they run anywhere with plain
asyncio - including this sandbox, which has no network access and
cannot install pyrogram/pymongo to exercise the bot end-to-end.

Run with:  python3 -m pytest tests/ -q
   or:     python3 tests/test_job_queue_and_floodwait.py
"""
import asyncio
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from helper.job_queue import JobQueue  # noqa: E402


class _FakeFloodWait(Exception):
    """Stand-in for pyrogram.errors.FloodWait so these tests don't
    need pyrogram installed. Mirrors its `.value` attribute."""
    def __init__(self, value):
        super().__init__(f"FloodWait {value}")
        self.value = value


class TestJobQueue(unittest.IsolatedAsyncioTestCase):
    async def test_jobs_run_with_bounded_concurrency(self):
        max_concurrent = 0
        current = 0
        lock = asyncio.Lock()

        async def handler(job):
            nonlocal max_concurrent, current
            async with lock:
                current += 1
                max_concurrent = max(max_concurrent, current)
            await asyncio.sleep(0.05)
            async with lock:
                current -= 1

        q = JobQueue(worker_count=2, name="test")
        for _ in range(10):
            await q.put(handler, payload=None)
        await q.shutdown(wait=True)

        self.assertLessEqual(max_concurrent, 2, "queue must never exceed its worker count")

    async def test_one_failed_job_does_not_kill_worker_or_other_jobs(self):
        results = []

        async def handler(job):
            if job.payload == "boom":
                raise RuntimeError("simulated failure")
            results.append(job.payload)

        q = JobQueue(worker_count=1, name="test-fail-isolation")
        for payload in ["a", "boom", "b", "c"]:
            await q.put(handler, payload=payload)
        await q.shutdown(wait=True)

        self.assertEqual(sorted(results), ["a", "b", "c"])

    async def test_task_done_called_for_every_job(self):
        # If task_done() weren't called correctly, queue.join() (used by
        # shutdown(wait=True)) would hang forever - so simply completing
        # is itself the assertion here.
        async def handler(job):
            if job.payload % 2 == 0:
                raise ValueError("even numbers fail")

        q = JobQueue(worker_count=3, name="test-taskdone")
        for i in range(20):
            await q.put(handler, payload=i)

        await asyncio.wait_for(q.shutdown(wait=True), timeout=5)


class TestSafeCallFloodWaitRetry(unittest.IsolatedAsyncioTestCase):
    async def test_retries_on_floodwait_and_returns_result(self):
        from helper import tg_safe
        tg_safe.FloodWait = _FakeFloodWait  # patch in our lightweight stand-in

        calls = {"n": 0}

        async def flaky():
            calls["n"] += 1
            if calls["n"] < 3:
                raise _FakeFloodWait(0)  # 0s wait keeps the test fast
            return "ok"

        result = await tg_safe.safe_call(flaky, max_retries=5)
        self.assertEqual(result, "ok")
        self.assertEqual(calls["n"], 3)

    async def test_gives_up_after_max_retries_and_reraises(self):
        from helper import tg_safe
        tg_safe.FloodWait = _FakeFloodWait

        async def always_flaky():
            raise _FakeFloodWait(0)

        with self.assertRaises(_FakeFloodWait):
            await tg_safe.safe_call(always_flaky, max_retries=2)

    async def test_non_floodwait_exceptions_propagate_immediately(self):
        from helper import tg_safe
        tg_safe.FloodWait = _FakeFloodWait

        async def broken():
            raise ValueError("not a flood wait")

        with self.assertRaises(ValueError):
            await tg_safe.safe_call(broken, max_retries=5)


if __name__ == "__main__":
    unittest.main()
