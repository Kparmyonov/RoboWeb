"""RoboWeb · участник 1. Учебный шаблон."""
from __future__ import annotations


class App:

    def __init__(self, workers=4):
        # TODO(1): Создать Router, middleware, ThreadPoolExecutor.
        raise NotImplementedError

    def route(self, method, path):
        # TODO(1): Вернуть декоратор, сохранить исходный handler.
        raise NotImplementedError

    def get(self, path):
        # TODO(1): GET через route.
        raise NotImplementedError

    def post(self, path):
        # TODO(1): POST через route.
        raise NotImplementedError

    def delete(self, path):
        # TODO(1): DELETE через route.
        raise NotImplementedError

    def middleware(self, func):
        # TODO(1): Сохранить порядок обёрток.
        raise NotImplementedError

    async def dispatch(self, request):
        # TODO(1): Собрать цепочку, async await либо executor с параметрами пути.
        raise NotImplementedError

    def on_startup(self, callback):
        # TODO(1): Зарегистрировать async callback() до начала приёма соединений.
        raise NotImplementedError

    def on_shutdown(self, callback):
        # TODO(1): Выполнить async callback() в обратном порядке при завершении.
        raise NotImplementedError

    def run(self, host="127.0.0.1", port=8080):
        # TODO(1): Запустить сервис и закрыть ресурсы при остановке.
        raise NotImplementedError

