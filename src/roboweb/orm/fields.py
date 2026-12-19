"""RoboWeb · участник 2. Учебный шаблон."""
from __future__ import annotations


class Field:

    def __init__(self, **options):
        # TODO(2): Сохранить ограничения.
        raise NotImplementedError

    def __set_name__(self, owner, name):
        # TODO(2): Определить внутреннее имя.
        raise NotImplementedError

    def __get__(self, obj, owner=None):
        # TODO(2): При доступе через класс вернуть дескриптор.
        raise NotImplementedError

    def __set__(self, obj, value):
        # TODO(2): Валидировать и хранить в экземпляре.
        raise NotImplementedError

class IntegerField(Field):

    def validate(self, value):
        # TODO(2): Проверка Integer, ограничений и преобразования для SQLite.
        raise NotImplementedError

class StringField(Field):

    def validate(self, value):
        # TODO(2): Проверка String, ограничений и преобразования для SQLite.
        raise NotImplementedError

class FloatField(Field):

    def validate(self, value):
        # TODO(2): Проверка Float, ограничений и преобразования для SQLite.
        raise NotImplementedError

class BooleanField(Field):

    def validate(self, value):
        # TODO(2): Проверка Boolean, ограничений и преобразования для SQLite.
        raise NotImplementedError

class JSONField(Field):

    def validate(self, value):
        # TODO(2): Проверка JSON, ограничений и преобразования для SQLite.
        raise NotImplementedError

