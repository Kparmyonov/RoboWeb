import unittest

from roboweb.app import App
from roboweb.request import Request
from roboweb.response import JSONResponse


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
