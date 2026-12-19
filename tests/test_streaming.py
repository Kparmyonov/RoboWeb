import asyncio
import unittest

from roboweb.server import send_stream
from roboweb.streaming import StreamingResponse


class FakeWriter:

    def __init__(self):
        self.data = bytearray()

    def write(self, data):
        self.data.extend(data)

    async def drain(self):
        pass


class TestStreaming(unittest.IsolatedAsyncioTestCase):

    async def test_streaming_response(self):
        async def generate():
            yield b"data: 1\n\n"
            yield b"data: 2\n\n"

        writer = FakeWriter()
        response = StreamingResponse(
            generate(), "text/event-stream"
        )

        await response.send(writer)

        headers, body = bytes(writer.data).split(
            b"\r\n\r\n", 1
        )

        self.assertIn(b"HTTP/1.1 200 OK", headers)
        self.assertIn(b"Content-Type: text/event-stream", headers)
        self.assertNotIn(b"Content-Length", headers)
        self.assertEqual(body, b"data: 1\n\ndata: 2\n\n")


    async def test_disconnect_closes_generator(self):
        started = asyncio.Event()
        closed = asyncio.Event()

        async def generate():
            try:
                yield b"data: started\n\n"
                started.set()
                await asyncio.sleep(60)
            finally:
                closed.set()

        reader = asyncio.StreamReader()
        writer = FakeWriter()

        response = StreamingResponse(
            generate(), "text/event-stream"
        )

        task = asyncio.create_task(
            send_stream(response, reader, writer)
        )

        try:
            await asyncio.wait_for(started.wait(), timeout=1)
            reader.feed_eof()

            await asyncio.wait_for(task, timeout=1)
            self.assertTrue(closed.is_set())
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    async def test_mjpeg_response(self):
        frame = (
            b"--frame\r\n"
            b"Content-Type: image/jpeg\r\n\r\n"
            b"\xff\xd8\xff\xd9\r\n"
        )

        async def frames():
            yield frame
            yield frame

        response = StreamingResponse(
            frames(),
            "multipart/x-mixed-replace; boundary=frame",
        )

        writer = FakeWriter()
        await response.send(writer)

        headers, body = bytes(writer.data).split(
            b"\r\n\r\n", 1
        )

        self.assertIn(b"HTTP/1.1 200 OK", headers)
        self.assertIn(
            b"multipart/x-mixed-replace; boundary=frame",
            headers,
        )
        self.assertNotIn(b"Content-Length", headers)
        self.assertEqual(body, frame * 2)
