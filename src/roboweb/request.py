from __future__ import annotations

import asyncio
import json
import re
from urllib.parse import parse_qs, urlsplit

from roboweb.errors import HTTPError


class Request:

    def __init__(self, method, path, headers, body, query):
        self.method = method.upper()
        self.path = path
        self.headers = {
            k.lower(): v for k, v in headers.items()
        }
        self.body = body
        self.query = query
        self.json = None

        content_type = self.headers.get("content-type", "")
        mime = content_type.split(";")[0].strip().lower()

        if mime == "application/json" and self.body:
            try:
                self.json = json.loads(self.body)
            except (ValueError, UnicodeError) as exc:
                raise HTTPError(400, "Invalid JSON") from exc


async def _read_request(reader) -> Request:
    line = await reader.readline()

    if not line.endswith(b"\r\n"):
        raise HTTPError(400, "Invalid line ending")

    if not line or len(line) > 8192:
        raise HTTPError(400, "Invalid request line")

    try:
        method, target, version = line.decode("ascii").strip().split()
    except ValueError as exc:
        raise HTTPError(400, "Invalid request line") from exc

    if not re.fullmatch(r"[A-Z]+", method):
        raise HTTPError(400, "Invalid method")

    if not target.startswith("/") or target.startswith("//"):
        raise HTTPError(400, "Invalid target")

    if version != "HTTP/1.1":
        raise HTTPError(505, "HTTP version not supported")

    url = urlsplit(target)
    path = url.path
    query = parse_qs(url.query)

    headers = {}
    total_size = 0

    while True:
        line = await reader.readline()

        if not line.endswith(b"\r\n"):
            raise HTTPError(400, "Invalid line ending")

        total_size += len(line)

        if total_size > 32768:
            raise HTTPError(431, "Headers too large")

        if line == b"\r\n":
            break

        if not line or b":" not in line:
            raise HTTPError(400, "Invalid header")

        name, value = line.decode("latin-1").split(":", 1)

        if not re.fullmatch(r"[!#$%&'*+\-.^_`|~0-9a-zA-Z]+", name):
            raise HTTPError(400, "Invalid header name")

        name = name.lower()

        if name in headers:
            raise HTTPError(400, "Duplicate header")

        headers[name] = value.strip()

    if "transfer-encoding" in headers:
        raise HTTPError(400, "Unsupported Transfer-Encoding")

    length = headers.get("content-length", "0")

    if not length.isascii() or not length.isdecimal():
        raise HTTPError(400, "Invalid Content-Length")

    if len(length) > 10 or int(length) > 1024 * 1024:
        raise HTTPError(413, "Body too large")

    try:
        body = await reader.readexactly(int(length))
    except asyncio.IncompleteReadError as exc:
        raise HTTPError(400, "Incomplete body") from exc

    return Request(method, path, headers, body, query)


async def read_request(reader) -> Request:
    try:
        async with asyncio.timeout(5):
            return await _read_request(reader)
    except TimeoutError as exc:
        raise HTTPError(408, "Request timeout") from exc
    except ValueError as exc:
        raise HTTPError(400, "Invalid request") from exc
