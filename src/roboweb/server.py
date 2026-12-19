import asyncio
import logging
from pathlib import Path

from .errors import HTTPError
from .request import read_request
from .response import JSONResponse, Response
from .streaming import StreamingResponse

logger = logging.getLogger(__name__)


async def serve(app, host="127.0.0.1", port=8080):
    if (host, port) != ("127.0.0.1", 8080):
        raise ValueError("Only 127.0.0.1:8080 is supported")

    clients = set()

    async def connected(reader, writer):
        task = asyncio.current_task()
        clients.add(task)

        try:
            await handle_client(reader, writer, app)
        finally:
            clients.discard(task)

    server = None

    try:
        for callback in app.startup_callbacks:
            await callback()

        server = await asyncio.start_server(
            connected, host, port
        )

        print(f"RoboWeb: http://{host}:{port}")
        await asyncio.Event().wait()

    finally:
        if server is not None:
            server.close()

        tasks = list(clients)

        for task in tasks:
            task.cancel()

        try:
            if tasks:
                await asyncio.wait(tasks, timeout=5)

            if server is not None:
                try:
                    await asyncio.wait_for(
                        server.wait_closed(), timeout=5
                    )
                except TimeoutError:
                    logger.warning("Server shutdown timeout")

            for callback in reversed(app.shutdown_callbacks):
                try:
                    await asyncio.wait_for(callback(), timeout=15)
                except Exception:
                    logger.exception("Shutdown failed")
        finally:
            app.executor.shutdown(
                wait=False, cancel_futures=True
            )


async def handle_client(reader, writer, app):
    try:
        try:
            request = await read_request(reader)
            validate_request(request)
            response = await app.dispatch(request)
        except HTTPError as exc:
            response = JSONResponse(
                {"error": exc.message}, status=exc.status
            )

        response.headers["Connection"] = "close"

        if isinstance(response, StreamingResponse):
            await send_stream(response, reader, writer)
        else:
            try:
                payload = response.to_bytes()
            except Exception:
                logger.exception("Response serialization failed")
                payload = JSONResponse(
                    {"error": "Internal Server Error"},
                    status=500,
                    headers={"Connection": "close"},
                ).to_bytes()

            writer.write(payload)
            await asyncio.wait_for(writer.drain(), timeout=5)

    except (ConnectionError, TimeoutError):
        pass
    except Exception:
        logger.exception("Client error")
    finally:
        writer.close()

        try:
            await asyncio.wait_for(
                writer.wait_closed(), timeout=2
            )
        except (ConnectionError, TimeoutError):
            writer.transport.abort()


def static_route(path, root):
    files = {
        "/": ("index.html", "text/html"),
        "/style.css": ("style.css", "text/css"),
        "/app.js": ("app.js", "application/javascript"),
    }

    if path not in files:
        raise HTTPError(404, "Not Found")

    filename, mime = files[path]
    file = Path(root) / filename

    if not file.is_file():
        raise HTTPError(404, "Not Found")

    return Response(
        file.read_bytes(),
        headers={"Content-Type": f"{mime}; charset=utf-8"},
    )


def validate_request(request):
    headers = request.headers

    if headers.get("host") != "127.0.0.1:8080":
        raise HTTPError(403, "Invalid Host")

    if request.method in ("POST", "DELETE"):
        if headers.get("origin") != "http://127.0.0.1:8080":
            raise HTTPError(403, "Invalid Origin")

        if headers.get("x-roboweb") != "1":
            raise HTTPError(403, "Missing X-RoboWeb")

    if request.method == "POST":
        mime = headers.get("content-type", "").split(";")[0]

        if mime.strip().lower() != "application/json":
            raise HTTPError(400, "Expected application/json")

    if request.method == "DELETE" and request.body:
        raise HTTPError(400, "Unexpected body")


async def send_stream(response, reader, writer):
    sending = asyncio.create_task(response.send(writer))
    disconnect = asyncio.create_task(reader.read(1))

    try:
        done, _ = await asyncio.wait(
            {sending, disconnect},
            return_when=asyncio.FIRST_COMPLETED,
        )

        if sending in done:
            await sending
    finally:
        sending.cancel()
        disconnect.cancel()

        await asyncio.gather(
            sending, disconnect, return_exceptions=True
        )
