"""RoboWeb · участник 1. Учебный шаблон."""
from __future__ import annotations


async def errors(request, call_next):
    # TODO(1): HTTPError в JSON, неизвестные ошибки в 500, скрыть внутренний traceback.
    raise NotImplementedError

async def access_log(request, call_next):
    # TODO(1): Записать метод, путь, статус и задержку.
    raise NotImplementedError

async def timeout(request, call_next):
    # TODO(1): Ограничить получение ответа, отдельно контролировать запись потока.
    raise NotImplementedError

async def local_only(request, call_next):
    # TODO(1): Проверять Host, Origin и X-RoboWeb согласно контракту.
    raise NotImplementedError

