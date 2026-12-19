import asyncio
import threading
import unittest

from roboweb.app import App
from roboweb.request import Request
from roboweb.response import JSONResponse


class TestConcurrency(unittest.IsolatedAsyncioTestCase):

    async def asyncSetUp(self):
        self.app = App()


    async def asyncTearDown(self):
        self.app.executor.shutdown(wait=True)


    async def test_sync_handler_does_not_block(self):
        started = asyncio.Event()
        release = threading.Event()
        loop = asyncio.get_running_loop()

        @self.app.get("/slow")
        def slow(request):
            loop.call_soon_threadsafe(started.set)
            release.wait(timeout=3)
            return JSONResponse({"ok": True})

        @self.app.get("/fast")
        async def fast(request):
            return JSONResponse({"ok": True})

        task = asyncio.create_task(
            self.app.dispatch(
                Request("GET", "/slow", {}, b"", {})
            )
        )

        try:
            await asyncio.wait_for(started.wait(), timeout=1)

            response = await asyncio.wait_for(
                self.app.dispatch(
                    Request("GET", "/fast", {}, b"", {})
                ),
                timeout=1,
            )

            self.assertEqual(response.status, 200)
            self.assertFalse(task.done())
        finally:
            release.set()
            await task
