"""RoboWeb · участник 1. Учебный шаблон."""
from __future__ import annotations


class Request:

    def __init__(self, method, path, headers, body, query):
        # TODO(1): Сохранить нормализованные поля, декодировать JSON по MIME.
        raise NotImplementedError

async def read_request(reader) -> Request:
    # TODO(1): Лимиты строки, заголовков и тела, readexactly, дедлайн. Отклонить неоднозначное framing.
    raise NotImplementedError

