"""RoboWeb · участник 2. Учебный шаблон."""
from __future__ import annotations


class ModelMeta(type):

    def __new__(mcls, name, bases, namespace):
        # TODO(2): Собрать Field, включая унаследованные. Проверить имена SQL.
        raise NotImplementedError

class Model(metaclass=ModelMeta):

    def create_table(cls, db):
        # TODO(2): Добавить @classmethod здесь и для create/get/all. Привязать db к подклассу и создать таблицу.
        raise NotImplementedError

    def create(cls, **values):
        # TODO(2): Валидация, INSERT, вернуть экземпляр с id.
        raise NotImplementedError

    def get(cls, id):
        # TODO(2): SELECT по ключу, обработать отсутствие.
        raise NotImplementedError

    def all(cls):
        # TODO(2): Ленивое чтение с освобождением курсора.
        raise NotImplementedError

    def save(self):
        # TODO(2): UPDATE по ключу.
        raise NotImplementedError

    def delete(self):
        # TODO(2): DELETE по ключу. Ограничения предметной области проверяет Store.
        raise NotImplementedError

