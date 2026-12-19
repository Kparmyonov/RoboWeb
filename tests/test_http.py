import asyncio
import unittest

from roboweb.errors import HTTPError
from roboweb.request import read_request
from roboweb.response import JSONResponse, Response


class TestHTTP(unittest.IsolatedAsyncioTestCase):

    async def parse(self, raw):
        reader = asyncio.StreamReader()
        reader.feed_data(raw)
        reader.feed_eof()
        return await read_request(reader)


    async def test_request(self):
        request = await self.parse(
            b"POST /api/poses?limit=10 HTTP/1.1\r\n"
            b"Host: 127.0.0.1:8080\r\n"
            b"Content-Type: application/json\r\n"
            b"Content-Length: 15\r\n\r\n"
            b'{"name":"home"}'
        )

        self.assertEqual(request.method, "POST")
        self.assertEqual(request.path, "/api/poses")
        self.assertEqual(request.query, {"limit": ["10"]})
        self.assertEqual(request.json, {"name": "home"})


    async def test_invalid_requests(self):
        cases = [
            (b"INVALID\r\n", 400),
            (b"GET / HTTP/1.0\r\n\r\n", 505),
            (b"POST / HTTP/1.1\r\nContent-Length: -1\r\n\r\n", 400),
            (b"POST / HTTP/1.1\r\nContent-Length: 2000000\r\n\r\n", 413),
            (b"POST / HTTP/1.1\r\nContent-Length: 10\r\n\r\nabc", 400),
            (b"POST / HTTP/1.1\r\nTransfer-Encoding: chunked\r\n\r\n", 400),
            (
                (
                    b"POST / HTTP/1.1\r\nContent-Length: 0\r\n"
                    b"Content-Length: 0\r\n\r\n"
                ),
                400,
            ),
        ]

        for raw, status in cases:
            with self.subTest(raw=raw):
                with self.assertRaises(HTTPError) as ctx:
                    await self.parse(raw)

                self.assertEqual(ctx.exception.status, status)


    async def test_invalid_json(self):
        with self.assertRaises(HTTPError) as ctx:
            await self.parse(
                b"POST / HTTP/1.1\r\n"
                b"Content-Type: application/json\r\n"
                b"Content-Length: 1\r\n\r\n"
                b"{"
            )

        self.assertEqual(ctx.exception.status, 400)


    async def test_request_line_limit(self):
        raw = b"GET /" + b"a" * 8192 + b" HTTP/1.1\r\n\r\n"

        with self.assertRaises(HTTPError) as ctx:
            await self.parse(raw)

        self.assertEqual(ctx.exception.status, 400)


    async def test_headers_limit(self):
        raw = (
            b"GET / HTTP/1.1\r\n"
            b"X-Test: " + b"a" * 32768 + b"\r\n\r\n"
        )

        with self.assertRaises(HTTPError) as ctx:
            await self.parse(raw)

        self.assertEqual(ctx.exception.status, 431)


    async def test_request_timeout(self):
        reader = asyncio.StreamReader()
        reader.feed_data(b"GET / HTTP/1.1\r\n")

        with self.assertRaises(HTTPError) as ctx:
            await read_request(reader)

        self.assertEqual(ctx.exception.status, 408)


    async def test_invalid_header_name(self):
        with self.assertRaises(HTTPError) as ctx:
            await self.parse(
                b"GET / HTTP/1.1\r\n"
                b"Invalid Header: value\r\n\r\n"
            )

        self.assertEqual(ctx.exception.status, 400)


    def test_response(self):
        response = Response("Привет")

        self.assertEqual(response.status, 200)
        self.assertEqual(response.headers["Content-Length"], "12")
        self.assertTrue(response.to_bytes().endswith("Привет".encode()))


    def test_json_response(self):
        response = JSONResponse({"ok": True})

        self.assertEqual(response.headers["Content-Type"], "application/json")
        self.assertEqual(response.body, b'{"ok": true}')


    def test_no_content(self):
        response = Response(status=204)

        self.assertEqual(response.body, b"")
        self.assertNotIn("Content-Length", response.headers)
