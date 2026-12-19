"""RoboWeb · участник 2. Учебный шаблон."""
from __future__ import annotations


def register_storage(app, store, robot):
    # TODO(2): Регистрация CRUD из docs/api.md. Блокирующие операции в sync handlers.
    raise NotImplementedError

class Store:

    def capture(self, name, snapshot):
        # TODO(2): Проверить свежесть, сохранить 6 положений.
        raise NotImplementedError

    def create_scenario(self, name, pose_ids):
        # TODO(2): Проверить ссылки, порядок и повторы.
        raise NotImplementedError

    def resolve(self, id):
        # TODO(2): Получить неизменяемую последовательность поз для запуска.
        raise NotImplementedError

    def record(self, episode):
        # TODO(2): Записать итог цикла вне управления.
        raise NotImplementedError

