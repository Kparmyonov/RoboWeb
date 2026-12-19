import asyncio
import unittest
from unittest.mock import patch

from roboweb.app import App
from roboweb.server import serve


class TestLifecycle(unittest.IsolatedAsyncioTestCase):

    async def test_callback_order(self):
        app = App()
        calls = []

        @app.on_startup
        async def startup_first():
            calls.append("startup_first")

        @app.on_startup
        async def startup_second():
            calls.append("startup_second")

        @app.on_shutdown
        async def shutdown_first():
            calls.append("shutdown_first")

        @app.on_shutdown
        async def shutdown_second():
            calls.append("shutdown_second")

        started = asyncio.Event()
        start_server = asyncio.start_server

        async def start_on_free_port(callback, host, port):
            server = await start_server(callback, host, 0)
            started.set()
            return server

        with patch(
            "roboweb.server.asyncio.start_server",
            side_effect=start_on_free_port,
        ):
            task = asyncio.create_task(
                serve(app, "127.0.0.1", 8080)
            )

            try:
                await asyncio.wait_for(started.wait(), timeout=2)
            finally:
                task.cancel()

                with self.assertRaises(asyncio.CancelledError):
                    await task

        self.assertEqual(
            calls,
            [
                "startup_first",
                "startup_second",
                "shutdown_second",
                "shutdown_first",
            ],
        )

        with self.assertRaises(RuntimeError):
            app.executor.submit(lambda: None)


    async def test_failed_startup(self):
        app = App()
        calls = []

        @app.on_startup
        async def startup():
            calls.append("startup")
            raise RuntimeError("Startup failed")

        @app.on_shutdown
        async def shutdown():
            calls.append("shutdown")

        with self.assertRaisesRegex(RuntimeError, "Startup failed"):
            await serve(app, "127.0.0.1", 8080)

        self.assertEqual(calls, ["startup", "shutdown"])

        with self.assertRaises(RuntimeError):
            app.executor.submit(lambda: None)
