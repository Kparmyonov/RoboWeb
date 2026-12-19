"""RoboWeb · участник 1. Учебный шаблон."""
from __future__ import annotations


class StreamingResponse:

    def __init__(self, chunks, content_type):
        # TODO(1): Принять AsyncIterator[bytes].
        raise NotImplementedError

    async def send(self, writer):
        # TODO(1): Без Content-Length, Connection: close, drain с дедлайном и aclose при разрыве.
        raise NotImplementedError

