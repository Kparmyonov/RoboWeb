"""RoboWeb · участник 1. Учебный шаблон."""
from __future__ import annotations


class Router:

    def add(self, method, pattern, handler):
        # TODO(1): Скомпилировать параметры {id:int}, отклонить дубликаты.
        raise NotImplementedError

    def resolve(self, method, path):
        # TODO(1): Вернуть handler и kwargs. Различать 404 и 405.
        raise NotImplementedError

