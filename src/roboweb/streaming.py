import asyncio
from collections.abc import AsyncIterator


class StreamingResponse:
    def __init__(
        self,
        chunks: AsyncIterator[bytes],
        content_type: str,
    ):
        self.chunks = chunks
        self.status = 200
        self.headers = {
            "Content-Type": content_type,
            "Connection": "close",
        }
        self.write_timeout = (
            2.0 if content_type.startswith("multipart/x-mixed-replace")
            else 5.0
        )

    async def send(self, writer):
        try:
            lines = ["HTTP/1.1 200 OK"]

            for name, value in self.headers.items():
                lines.append(f"{name}: {value}")

            head = "\r\n".join(lines) + "\r\n\r\n"

            writer.write(head.encode("ascii"))
            await asyncio.wait_for(
                writer.drain(),
                timeout=self.write_timeout,
            )

            async for chunk in self.chunks:
                writer.write(chunk)
                await asyncio.wait_for(
                    writer.drain(),
                    timeout=self.write_timeout,
                )

        finally:
            close = getattr(self.chunks, "aclose", None)

            if close is not None:
                await close()

