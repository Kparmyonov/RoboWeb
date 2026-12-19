import asyncio
import logging
from pathlib import Path

from .errors import HTTPError
from .request import read_request
from .response import JSONResponse, Response
from .streaming import StreamingResponse

logger = logging.getLogger(__name__)


async def serve(app, host="127.0.0.1", port=8080):
    if host != "127.0.0.1" or port != 8080:
        raise ValueError(
            "RoboWeb must run on 127.0.0.1:8080"
        )

    clients = set()

    async def client_connected(reader, writer):
        task = asyncio.current_task()
        clients.add(task)

        try:
            await handle_client(reader, writer, app)
        finally:
            clients.discard(task)

    try:
        for callback in app.startup_callbacks:
            await callback()

        server = await asyncio.start_server(
            client_connected, host, port
        )

        async with server:
            print(f"RoboWeb: http://{host}:{port}")
            await server.serve_forever()

    finally:
        print("\nStopping RoboWeb...")

        pending = list(clients)

        for task in pending:
            task.cancel()

        if pending:
            done, unfinished = await asyncio.wait(
                pending,
                timeout=5.0,
            )

            await asyncio.gather(
                *done, return_exceptions=True
            )

            if unfinished:
                print(
                    f"Shutdown timeout: "
                    f"{len(unfinished)} unfinished tasks"
                )

        try:
            for callback in reversed(app.shutdown_callbacks):
                try:
                    await asyncio.wait_for(callback(), timeout=5.0)
                except Exception:
                    logger.exception("Shutdown callback failed")
        finally:
            app.executor.shutdown(
                wait=False,
                cancel_futures=True,
            )

        print("RoboWeb stopped")


async def handle_client(reader, writer, app):
    try:
        try:
            request = await read_request(reader)
            validate_request(request)
            response = await app.dispatch(request)
        except HTTPError as exc:
            response = JSONResponse(
                {"error": exc.message},
                status=exc.status,
            )

        response.headers["Connection"] = "close"
        if isinstance(response, StreamingResponse):
            await send_stream(response, reader, writer)
        else:
            await response.send(writer)

    except (ConnectionError, asyncio.IncompleteReadError, TimeoutError):
        pass
    finally:
        writer.close()
        try:
            await writer.wait_closed()
        except ConnectionError:
            pass


def static_route(path, root) -> Response:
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
    if request.headers.get("host") != "127.0.0.1:8080":
        raise HTTPError(403, "Invalid Host")

    if request.method in ("POST", "DELETE"):
        if request.headers.get("origin") != "http://127.0.0.1:8080":
            raise HTTPError(403, "Invalid Origin")

        if request.headers.get("x-roboweb") != "1":
            raise HTTPError(403, "Missing X-RoboWeb")

    if request.method == "POST":
        mime = request.headers.get("content-type", "")
        if mime.split(";")[0].strip().lower() != "application/json":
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
            sending,
            disconnect,
            return_exceptions=True,
        )
