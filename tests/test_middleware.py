import asyncio
import unittest
from unittest.mock import patch

from roboweb.app import App
from roboweb.errors import HTTPError
from roboweb.middleware import access_log, errors, local_only, timeout
from roboweb.request import Request
from roboweb.response import JSONResponse, Response


class TestMiddleware(unittest.IsolatedAsyncioTestCase):
    async def test_middleware_order(self):
        app = App()
        self.addCleanup(app.executor.shutdown)
        calls = []

        @app.middleware
        async def first(request, call_next):
            calls.append("first_before")
            response = await call_next(request)
            calls.append("first_after")
            return response

        @app.middleware
        async def second(request, call_next):
            calls.append("second_before")
            response = await call_next(request)
            calls.append("second_after")
            return response

        @app.get("/")
        async def handler(request):
            calls.append("handler")
            return JSONResponse({"ok": True})

        request = Request("GET", "/", {}, b"", {})
        response = await app.dispatch(request)

        self.assertEqual(response.status, 200)
        self.assertEqual(
            calls,
            [
                "first_before",
                "second_before",
                "handler",
                "second_after",
                "first_after",
            ],
        )


class TestStandardMiddleware(unittest.IsolatedAsyncioTestCase):
    async def test_errors(self):
        async def handler(request):
            raise HTTPError(404, "Not Found")

        response = await errors(None, handler)

        self.assertEqual(response.status, 404)
        self.assertIn(b"Not Found", response.body)

    async def test_unexpected_error(self):
        async def handler(request):
            raise RuntimeError("Private details")

        response = await errors(None, handler)

        self.assertEqual(response.status, 500)
        self.assertNotIn(b"Private details", response.body)

    async def test_access_log(self):
        request = Request("GET", "/", {}, b"", {})

        async def handler(request):
            return Response("OK")

        with self.assertLogs("roboweb.middleware", level="INFO") as logs:
            response = await access_log(request, handler)

        self.assertEqual(response.status, 200)
        self.assertIn("GET / 200", logs.output[0])

    async def test_timeout(self):
        async def handler(request):
            await asyncio.sleep(1)

        with (
            patch("roboweb.middleware.REQUEST_TIMEOUT", 0.01),
            self.assertRaises(HTTPError) as ctx,
        ):
            await timeout(None, handler)

        self.assertEqual(ctx.exception.status, 503)

    async def test_local_only(self):
        request = Request(
            "GET", "/", {"host": "example.com"}, b"", {}
        )

        async def handler(request):
            self.fail("Handler must not be called")

        with self.assertRaises(HTTPError) as ctx:
            await local_only(request, handler)

        self.assertEqual(ctx.exception.status, 403)