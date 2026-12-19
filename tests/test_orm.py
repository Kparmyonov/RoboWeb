import sqlite3

import pytest

from roboweb.orm import (
    BooleanField,
    Database,
    FloatField,
    IntegerField,
    JSONField,
    Model,
    StringField,
)


class Named(Model):
    name = StringField(min_length=1, max_length=40)


class Item(Named):
    count = IntegerField(min_value=0)
    weight = FloatField(min_value=0)
    ready = BooleanField()
    details = JSONField()


@pytest.fixture
def db(tmp_path):
    db = Database(tmp_path / "test.sqlite")
    Item.create_table(db)
    return db


def test_fields_and_crud(db):
    first = Item.create(name="O'Brien", count=1, weight=1.5, ready=True, details={"цвет": "синий"})
    second = Item.create(name="B", count=2, weight=0, ready=False, details=[1, None])

    assert Item.name is Named.name
    assert first.id != second.id
    assert Item.get(first.id).to_dict() == first.to_dict()
    assert Item.get(second.id).ready is False

    first.name = "C"
    first.details["цвет"] = "зелёный"
    first.save()
    assert Item.get(first.id).details == {"цвет": "зелёный"}
    assert [item.name for item in Item.all()] == ["C", "B"]

    first.delete()
    with pytest.raises(LookupError):
        Item.get(first.id)
    assert Item.get(second.id).to_dict() == second.to_dict()


@pytest.mark.parametrize(
    "field, value",
    [
        ("name", 10),
        ("name", ""),
        ("count", -1),
        ("count", True),
        ("count", 2**63),
        ("weight", float("inf")),
        ("weight", False),
        ("ready", 1),
        ("details", {1, 2}),
        ("details", [float("nan")]),
    ],
)
def test_invalid_assignment(field, value):
    item = Item(name="A", count=1, weight=0, ready=False, details={})
    before = item.to_dict()
    with pytest.raises(ValueError):
        setattr(item, field, value)
    assert item.to_dict() == before


def test_rollback_and_close(db):
    with pytest.raises(RuntimeError, match="abort"), db.transaction() as conn:
        Item.create(conn=conn, name="A", count=1, weight=0, ready=True, details={})
        assert len(list(Item.all(conn=conn))) == 1
        raise RuntimeError("abort")

    with pytest.raises(sqlite3.ProgrammingError):
        conn.execute("SELECT 1")
    assert list(Item.all()) == []


def test_lazy_read_and_early_close(db):
    rows = Item.all()
    item = Item.create(name="A", count=1, weight=0, ready=True, details={})
    assert next(rows).name == "A"
    rows.close()
    item.delete()


def test_sql_names_and_parameters(db):
    with pytest.raises(ValueError):
        type("Bad", (Model,), {"not a column": StringField()})
    with pytest.raises(ValueError):
        type("Bad", (Model,), {"__tablename__": "a; DROP TABLE item"})
    with pytest.raises(ValueError):
        type("Bad", (Model,), {"save": StringField()})

    text = "'); DROP TABLE item; --"
    Item.create(name=text, count=1, weight=0, ready=True, details={})
    rows = db.execute("SELECT name FROM item WHERE name = ?", (text,))
    assert rows[0]["name"] == text
