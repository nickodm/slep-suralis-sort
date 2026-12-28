from suralis_sort.core.db import Database
from suralis_sort.core.models import Unit
from suralis_sort.core.remote import GEConnection, pull_units


def test_pull_units_adds_and_updates(db: Database, monkeypatch) -> None:
    remote = [Unit(1, "Nuevo nombre", "x", 1), Unit(3, "C", "z", 1)]
    monkeypatch.setattr(GEConnection, "get_units", lambda self, communes: iter(remote))

    assert pull_units(GEConnection(), db) == 2
    assert [u.name for u in db.get_units()] == ["Nuevo nombre", "B", "C"]
