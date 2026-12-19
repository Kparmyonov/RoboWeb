"""RoboWeb · участник 1. Учебный шаблон."""
from __future__ import annotations
from .response import Response


async def serve(app, host, port):
    # TODO(1): asyncio.start_server и жизненный цикл сервера.
    raise NotImplementedError

async def handle_client(reader, writer, app):
    # TODO(1): Один запрос, dispatch, отправка и закрытие в finally.
    raise NotImplementedError

def static_route(path, root) -> Response:
    # TODO(1): Разрешить только файлы из списка в docs/api.md.
    raise NotImplementedError

