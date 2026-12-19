import asyncio
import unittest

from roboweb.app import App
from roboweb.response import JSONResponse
from roboweb.server import handle_client
from roboweb.streaming import StreamingResponse


class TestServer(unittest.IsolatedAsyncioTestCase):

    async def asyncSetUp(self):
        self.app = App()

        async def connected(reader, writer):
            await handle_client(reader, writer, self.app)

        self.server = await asyncio.start_server(
            connected, "127.0.0.1", 0
        )
        self.port = self.server.sockets[0].getsockname()[1]


    async def asyncTearDown(self):
        self.server.close()
        await self.server.wait_closed()
        self.app.executor.shutdown(wait=True)


    async def connect(self, path):
        reader, writer = await asyncio.open_connection(
            "127.0.0.1", self.port
        )

        self.addAsyncCleanup(self.close_connection, writer)

        writer.write(
            f"GET {path} HTTP/1.1\r\n"
            "Host: 127.0.0.1:8080\r\n\r\n".encode()
        )
        await writer.drain()

        return reader, writer


    @staticmethod
    async def close_connection(writer):
        writer.close()
        await writer.wait_closed()


    async def test_sse_does_not_block_get(self):
        closed = asyncio.Event()

        async def generate():
            try:
                yield b"data: ready\n\n"
                await asyncio.Event().wait()
            finally:
                closed.set()

        @self.app.get("/events")
        async def events(request):
            return StreamingResponse(
                generate(), "text/event-stream"
            )

        @self.app.get("/fast")
        async def fast(request):
            return JSONResponse({"ok": True})

        reader, writer = await self.connect("/events")

        headers = await asyncio.wait_for(
            reader.readuntil(b"\r\n\r\n"), timeout=2
        )
        self.assertIn(b"200 OK", headers)

        event = await asyncio.wait_for(
            reader.readuntil(b"\n\n"), timeout=2
        )
        self.assertEqual(event, b"data: ready\n\n")

        fast_reader, _ = await self.connect("/fast")

        response = await asyncio.wait_for(
            fast_reader.read(), timeout=2
        )

        self.assertIn(b"200 OK", response)
        self.assertIn(b'"ok": true', response)
        self.assertFalse(closed.is_set())

        await self.close_connection(writer)
        await asyncio.wait_for(closed.wait(), timeout=2)
