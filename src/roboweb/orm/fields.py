import json
import math


class Field:
    name = "Поле"
    sql_type = "TEXT"

    def __set_name__(self, owner, name):
        self.name = name
        self.storage_name = "_field_" + name

    def __get__(self, obj, owner=None):
        if obj is None:
            return self
        return obj.__dict__.get(self.storage_name)

    def __set__(self, obj, value):
        obj.__dict__[self.storage_name] = self.validate(value)

    def validate(self, value):
        return value

    def to_db(self, value):
        return value

    def from_db(self, value):
        return value


class _NumberField(Field):
    def __init__(self, *, min_value=None, max_value=None):
        self.min_value = min_value
        self.max_value = max_value

    def validate(self, value):
        if self.min_value is not None and value < self.min_value:
            raise ValueError(f"{self.name} меньше минимума")
        if self.max_value is not None and value > self.max_value:
            raise ValueError(f"{self.name} больше максимума")
        return value


class IntegerField(_NumberField):
    sql_type = "INTEGER"

    def validate(self, value):
        if type(value) is not int or not -(2**63) <= value < 2**63:
            raise ValueError(f"{self.name} должно быть целым числом SQLite")
        return super().validate(value)


class StringField(Field):
    def __init__(self, *, min_length=0, max_length=None, strip=False):
        self.min_length = min_length
        self.max_length = max_length
        self.strip = strip

    def validate(self, value):
        if type(value) is not str:
            raise ValueError(f"{self.name} должно быть строкой")
        if self.strip:
            value = value.strip()
        if len(value) < self.min_length or (
            self.max_length is not None and len(value) > self.max_length
        ):
            raise ValueError(f"Недопустимая длина поля {self.name}")
        try:
            value.encode("utf-8")
        except UnicodeEncodeError as exc:
            raise ValueError(f"Некорректная строка в поле {self.name}") from exc
        return value


class FloatField(_NumberField):
    sql_type = "REAL"

    def validate(self, value):
        if type(value) not in (int, float):
            raise ValueError(f"{self.name} должно быть числом")
        try:
            value = float(value)
        except OverflowError as exc:
            raise ValueError(f"Слишком большое число в поле {self.name}") from exc
        if not math.isfinite(value):
            raise ValueError(f"{self.name} должно быть конечным числом")
        return super().validate(value)


class BooleanField(Field):
    sql_type = "INTEGER"

    def validate(self, value):
        if type(value) is not bool:
            raise ValueError(f"{self.name} должно быть логическим значением")
        return value

    def to_db(self, value):
        return int(value)

    def from_db(self, value):
        if value not in (0, 1):
            raise ValueError(f"Недопустимое значение поля {self.name} в SQLite")
        return bool(value)


class JSONField(Field):
    def validate(self, value):
        self.to_db(value)
        return value

    def to_db(self, value):
        try:
            return json.dumps(value, allow_nan=False, separators=(",", ":"))
        except (TypeError, ValueError, RecursionError) as exc:
            raise ValueError(f"Некорректный JSON в поле {self.name}") from exc

    def from_db(self, value):
        return json.loads(value)
