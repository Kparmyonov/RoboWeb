"""RoboWeb · участник 1. Учебный шаблон."""
from __future__ import annotations


class Response:

    def __init__(self, body=b"", status=200, headers=None):
        # TODO(1): Статус, заголовки и тело в байтах.
        raise NotImplementedError

    async def send(self, writer):
        # TODO(1): HTTP/1.1, Content-Length в байтах, drain.
        raise NotImplementedError

class JSONResponse(Response):

    def __init__(self, data, status=200):
        # TODO(1): JSON UTF-8 и Content-Type.
        raise NotImplementedError

