"""RoboWeb · участник 2. Учебный шаблон."""
from __future__ import annotations


class Database:

    def __init__(self, path):
        # TODO(2): Хранить путь к SQLite.
        raise NotImplementedError

    def transaction(self):
        # TODO(2): Контекстный менеджер, соединение на операцию, commit/rollback/close.
        raise NotImplementedError

    def execute(self, sql, params=()):
        # TODO(2): Параметризованные запросы, результат до закрытия курсора.
        raise NotImplementedError

