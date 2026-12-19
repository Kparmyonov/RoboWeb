import asyncio
import json
import re
from urllib.parse import parse_qs, urlsplit

from roboweb.errors import HTTPError


class Request:
    def __init__(self, method, path, headers, body, query):
        self.method = method.upper()
        self.path = path
        self.headers = {k.lower(): v for k, v in headers.items()}
        self.body = body
        self.query = query
        self.json = None

        mime = self.headers.get("content-type", "").split(";")[0]

        if mime.strip().lower() == "application/json" and body:
            try:
                self.json = json.loads(body)
            except ValueError as exc:
                raise HTTPError(400, "Invalid JSON") from exc


async def read_request(reader):
    try:
        async with asyncio.timeout(5):
            return await _read_request(reader)
    except TimeoutError as exc:
        raise HTTPError(408, "Request timeout") from exc
    except (ValueError, asyncio.IncompleteReadError) as exc:
        raise HTTPError(400, "Invalid request") from exc


async def _read_request(reader):
    line = await reader.readline()

    if len(line) > 8192 or not line.endswith(b"\r\n"):
        raise HTTPError(400, "Invalid request line")

    method, target, version = line.decode("ascii").split()

    if not re.fullmatch(r"[A-Z]+", method):
        raise HTTPError(400, "Invalid method")

    if not target.startswith("/") or target.startswith("//"):
        raise HTTPError(400, "Invalid target")

    if version != "HTTP/1.1":
        raise HTTPError(505, "HTTP version not supported")

    url = urlsplit(target)
    headers = {}
    size = 0

    while True:
        line = await reader.readline()
        size += len(line)

        if size > 32768:
            raise HTTPError(431, "Headers too large")

        if not line.endswith(b"\r\n"):
            raise HTTPError(400, "Invalid header")

        if line == b"\r\n":
            break

        name, value = line.decode("latin-1").split(":", 1)
        name = name.lower()

        if not re.fullmatch(r"[!#$%&'*+\-.^_`|~0-9a-z]+", name):
            raise HTTPError(400, "Invalid header name")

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

    body = await reader.readexactly(int(length))

    return Request(
        method, url.path, headers, body, parse_qs(url.query)
    )
