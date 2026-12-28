import sqlite3
from collections.abc import Callable, Iterator

import pytest

from suralis_sort.core.db import Database
from suralis_sort.core.models import Unit


@pytest.fixture
def new_db() -> Iterator[Callable[[], Database]]:
    """Factory of in-memory databases with the units 1 ("A") and 2 ("B")."""
    connections: list[sqlite3.Connection] = []

    def factory() -> Database:
        connections.append(sqlite3.connect(":memory:"))
        db = Database(connections[-1])
        db.add_unit(Unit(1, "A", "x", 1))
        db.add_unit(Unit(2, "B", "y", 1))
        return db

    yield factory

    for conn in connections:
        conn.close()


@pytest.fixture
def db(new_db: Callable[[], Database]) -> Database:
    return new_db()
