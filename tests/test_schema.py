import sqlite3
from pathlib import Path

import pytest

from suralis_sort.core.db import Database, check_backup
from suralis_sort.core.db.errors import SchemaVersionError
from suralis_sort.core.errors import SuralisSortError


def make_file(path: Path, version: int) -> Path:
    conn = sqlite3.connect(path)
    conn.execute(f"PRAGMA user_version = {version}")
    conn.close()
    return path


@pytest.mark.parametrize("version", [1, 3])
def test_other_schema_is_rejected_untouched(tmp_path: Path, version: int) -> None:
    path = make_file(tmp_path / "db.sqlite3", version)
    before = path.read_bytes()

    conn = sqlite3.connect(path)
    with pytest.raises(SchemaVersionError):
        Database(conn)
    conn.close()

    with pytest.raises(SchemaVersionError):
        check_backup(before)
    assert path.read_bytes() == before


def test_backup(tmp_path: Path) -> None:
    check_backup(make_file(tmp_path / "db.sqlite3", 2).read_bytes())

    with pytest.raises(SuralisSortError):
        check_backup(b"not a database")
