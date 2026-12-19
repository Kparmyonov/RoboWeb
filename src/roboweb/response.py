import json
from asyncio import StreamWriter
from http import HTTPStatus


class Response:

    def __init__(self, body=b"", status=200, headers=None):
        if isinstance(body, str):
            body = body.encode("utf-8")

        self.body = body
        self.status = status
        self.headers = dict(headers or {})

        if status == 204:
            self.body = b""
            self.headers.pop("Content-Length", None)
        else:
            self.headers["Content-Length"] = str(len(self.body))


    def to_bytes(self) -> bytes:
        phrase = HTTPStatus(self.status).phrase
        lines = [f"HTTP/1.1 {self.status} {phrase}"]

        for name, value in self.headers.items():
            lines.append(f"{name}: {value}")

        head = "\r\n".join(lines) + "\r\n\r\n"

        return head.encode("utf-8") + self.body


    async def send(self, writer: StreamWriter) -> None:
        writer.write(self.to_bytes())
        await writer.drain()


class JSONResponse(Response):

    def __init__(self, data, status=200, headers=None):
        headers = dict(headers or {})
        headers["Content-Type"] = "application/json"

        body = json.dumps(data, ensure_ascii=False)

        super().__init__(body, status, headers)
