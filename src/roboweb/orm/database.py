import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from os import PathLike


class Database:
    def __init__(self, path: str | PathLike[str]):
        self.path = path

    @contextmanager
    def transaction(self, *, immediate: bool = False) -> Iterator[sqlite3.Connection]:
        with closing(sqlite3.connect(self.path, isolation_level=None)) as conn:
            conn.row_factory = sqlite3.Row
            with conn:
                conn.execute("BEGIN IMMEDIATE" if immediate else "BEGIN")
                yield conn

    def execute(self, sql: str, params=()) -> list[sqlite3.Row]:
        with self.transaction() as conn, closing(conn.execute(sql, params)) as cursor:
            return cursor.fetchall()
