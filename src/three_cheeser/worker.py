"""Run async Playwright jobs on one dedicated thread with an event loop we create ourselves.

Jupyter on Windows installs a global "selector" event-loop policy; loops made from it cannot start subprocesses,
so Playwright fails with NotImplementedError. Building the loop explicitly (Proactor on Windows, Selector
elsewhere) sidesteps the policy on every OS, and keeps us independent of Jupyter's own running loop.
"""
from __future__ import annotations

import asyncio
import sys
from concurrent.futures import ThreadPoolExecutor


class AsyncWorker:
    def __init__(self, name: str = "playwright"):
        self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix=name)

    def run(self, coro_fn, *args):
        """Run `await coro_fn(*args)` on the worker thread and return its result (blocking)."""
        def runner():
            loop = asyncio.ProactorEventLoop() if sys.platform == "win32" else asyncio.SelectorEventLoop()
            asyncio.set_event_loop(loop)
            try:
                return loop.run_until_complete(coro_fn(*args))
            finally:
                loop.run_until_complete(loop.shutdown_asyncgens())
                asyncio.set_event_loop(None)
                loop.close()
        return self._pool.submit(runner).result()

    def close(self) -> None:
        self._pool.shutdown(wait=True)
