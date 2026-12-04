"""Test-only fallback shim for aiosqlite when running offline without PyPI."""
from __future__ import annotations

import sqlite3
import sys
import types
from typing import Any


def install_aiosqlite_shim_if_missing() -> None:
    try:
        import aiosqlite  # noqa: F401
        return
    except ImportError:
        pass

    shim = types.ModuleType("aiosqlite")
    for attr in (
        "Error",
        "Warning",
        "InterfaceError",
        "DatabaseError",
        "DataError",
        "OperationalError",
        "IntegrityError",
        "InternalError",
        "ProgrammingError",
        "NotSupportedError",
        "sqlite_version",
        "sqlite_version_info",
        "paramstyle",
    ):
        setattr(shim, attr, getattr(sqlite3, attr))

    class _AsyncCursor:
        def __init__(self, cursor: sqlite3.Cursor) -> None:
            self._cur = cursor

        @property
        def description(self) -> Any:
            return self._cur.description

        @property
        def rowcount(self) -> int:
            return self._cur.rowcount

        @property
        def lastrowid(self) -> int | None:
            return self._cur.lastrowid

        @property
        def arraysize(self) -> int:
            return self._cur.arraysize

        @arraysize.setter
        def arraysize(self, val: int) -> None:
            self._cur.arraysize = val

        async def execute(self, sql: str, parameters: Any = ()) -> "_AsyncCursor":
            self._cur.execute(sql, parameters)
            return self

        async def executemany(self, sql: str, seq_of_parameters: Any) -> "_AsyncCursor":
            self._cur.executemany(sql, seq_of_parameters)
            return self

        async def fetchone(self) -> Any:
            return self._cur.fetchone()

        async def fetchmany(self, size: int | None = None) -> list[Any]:
            return self._cur.fetchmany(size) if size is not None else self._cur.fetchmany()

        async def fetchall(self) -> list[Any]:
            return self._cur.fetchall()

        async def close(self) -> None:
            self._cur.close()

    class _AsyncConnection:
        def __init__(self, conn: sqlite3.Connection) -> None:
            self._conn = conn
            self.daemon = True

        def __await__(self):
            async def _ret() -> "_AsyncConnection":
                return self

            return _ret().__await__()

        @property
        def isolation_level(self) -> str | None:
            return self._conn.isolation_level

        @isolation_level.setter
        def isolation_level(self, val: str | None) -> None:
            self._conn.isolation_level = val

        @property
        def row_factory(self) -> Any:
            return self._conn.row_factory

        @row_factory.setter
        def row_factory(self, val: Any) -> None:
            self._conn.row_factory = val

        @property
        def in_transaction(self) -> bool:
            return self._conn.in_transaction

        async def cursor(self) -> _AsyncCursor:
            return _AsyncCursor(self._conn.cursor())

        async def execute(self, sql: str, parameters: Any = ()) -> _AsyncCursor:
            return _AsyncCursor(self._conn.execute(sql, parameters))

        async def commit(self) -> None:
            self._conn.commit()

        async def rollback(self) -> None:
            self._conn.rollback()

        async def close(self) -> None:
            self._conn.close()

        async def create_function(self, *args: Any, **kwargs: Any) -> None:
            self._conn.create_function(*args, **kwargs)

    def connect(database: str, **kwargs: Any) -> _AsyncConnection:
        kwargs.pop("loop", None)
        kwargs["check_same_thread"] = False
        return _AsyncConnection(sqlite3.connect(database, **kwargs))

    shim.Connection = _AsyncConnection  # type: ignore[attr-defined]
    shim.Cursor = _AsyncCursor  # type: ignore[attr-defined]
    shim.connect = connect  # type: ignore[attr-defined]
    sys.modules["aiosqlite"] = shim
