from __future__ import annotations

import re
from collections.abc import Iterator
from contextlib import closing, nullcontext
from sqlite3 import Connection, Row
from typing import Self

from .database import Database
from .fields import Field, IntegerField


class ModelMeta(type):
    def __new__(mcls, name, bases, namespace):
        fields = {}
        for base in reversed(bases):
            fields.update(getattr(base, "_fields", {}))
        for key, value in namespace.items():
            if isinstance(value, Field):
                if (
                    key in {"conn", "cls", "self"}
                    or key.startswith("_")
                    or (key not in fields and any(hasattr(base, key) for base in bases))
                ):
                    raise ValueError(f"Имя поля {key} зарезервировано")
                fields[key] = value
            elif key in fields:
                raise TypeError(f"Поле {key} нельзя перекрыть обычным атрибутом")

        table = namespace.get("__tablename__", name.lower())
        for identifier in (table, *fields):
            if not re.fullmatch(r"[a-zA-Z_][a-zA-Z_0-9]*", identifier):
                raise ValueError(f"Недопустимое имя SQL: {identifier!r}")
        if len({key.lower() for key in fields}) != len(fields):
            raise ValueError("SQLite не различает регистр имён полей")
        if not isinstance(fields.get("id"), IntegerField):
            raise TypeError("Первичный ключ id должен быть целым числом")

        namespace["__tablename__"] = table
        namespace["_fields"] = fields
        namespace["_columns"] = tuple(key for key in fields if key != "id")
        namespace["_db"] = None
        return super().__new__(mcls, name, bases, namespace)


class Model(metaclass=ModelMeta):
    id = IntegerField(min_value=1)

    def __init__(self, **values):
        if values.keys() != set(self._columns):
            raise ValueError("Набор полей не соответствует модели")
        for key, value in values.items():
            setattr(self, key, value)
        self.validate()

    def validate(self) -> None:
        pass

    @classmethod
    def create_table(cls, db: Database) -> None:
        if not cls._columns:
            raise ValueError("Для таблицы нужно хотя бы одно поле помимо id")
        definitions = ['"id" INTEGER PRIMARY KEY AUTOINCREMENT']
        for name in cls._columns:
            definitions.append(f'"{name}" {cls._fields[name].sql_type} NOT NULL')
        db.execute(f'CREATE TABLE IF NOT EXISTS "{cls.__tablename__}" ({", ".join(definitions)})')
        cls._db = db

    @classmethod
    def _connection(cls, conn: Connection | None):
        if conn is not None:
            return nullcontext(conn)
        if cls._db is None:
            raise RuntimeError(f"Сначала вызовите {cls.__name__}.create_table(db)")
        return cls._db.transaction()

    @classmethod
    def _from_row(cls, row: Row) -> Self:
        obj = cls(**{key: cls._fields[key].from_db(row[key]) for key in cls._columns})
        obj.id = row["id"]
        return obj

    def to_dict(self) -> dict:
        return {key: getattr(self, key) for key in self._fields}

    @classmethod
    def create(cls, *, conn: Connection | None = None, **values) -> Self:
        obj = cls(**values)
        obj.save(conn=conn)
        return obj

    @classmethod
    def get(cls, id: int, *, conn: Connection | None = None) -> Self:
        cls.id.validate(id)
        with cls._connection(conn) as db:
            row = db.execute(f'SELECT * FROM "{cls.__tablename__}" WHERE id = ?', (id,)).fetchone()
        if row is None:
            raise LookupError("Запись не найдена")
        return cls._from_row(row)

    @classmethod
    def all(cls, *, conn: Connection | None = None) -> Iterator[Self]:
        sql = f'SELECT * FROM "{cls.__tablename__}" ORDER BY id'
        with cls._connection(conn) as db, closing(db.execute(sql)) as cursor:
            for row in cursor:
                yield cls._from_row(row)

    def save(self, *, conn: Connection | None = None) -> None:
        self.validate()
        values = [self._fields[k].to_db(getattr(self, k)) for k in self._columns]
        with self._connection(conn) as db:
            if self.id is None:
                columns = ", ".join(f'"{key}"' for key in self._columns)
                params = ", ".join("?" for _ in values)
                sql = f'INSERT INTO "{self.__tablename__}" ({columns}) VALUES ({params})'
                self.id = db.execute(sql, values).lastrowid
            else:
                changes = ", ".join(f'"{key}" = ?' for key in self._columns)
                sql = f'UPDATE "{self.__tablename__}" SET {changes} WHERE id = ?'
                if not db.execute(sql, (*values, self.id)).rowcount:
                    raise LookupError("Запись не найдена")

    def delete(self, *, conn: Connection | None = None) -> None:
        with self._connection(conn) as db:
            sql = f'DELETE FROM "{self.__tablename__}" WHERE id = ?'
            if not db.execute(sql, (self.id,)).rowcount:
                raise LookupError("Запись не найдена")
