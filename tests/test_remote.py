from datetime import datetime

import pytest
import requests

from suralis_sort.core.db import Database
from suralis_sort.core.models import Unit
from suralis_sort.core.remote import (
    Consumption,
    GEConnection,
    MissingDatesError,
    Token,
    pull_units,
)


def test_consumption_without_dates(monkeypatch) -> None:
    record = {
        "id": 1,
        "inicioLectura": None,
        "finLectura": None,
        "cantidad": 0.0,
        "divisionId": 1,
    }
    pages = iter([[record], []])

    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def raise_for_status(self):
            pass

        def json(self):
            return {"consumos": next(pages)}

    conn = GEConnection()
    conn.token = Token("x", datetime.max)
    monkeypatch.setattr(GEConnection, "raise_invalid_session", lambda self: None)
    monkeypatch.setattr(requests, "get", lambda *args, **kw: Response())

    [consumption] = conn.get_consumptions(1, 2025)

    assert consumption.initial_read_date is None


def test_pull_units_adds_and_updates(db: Database, monkeypatch) -> None:
    remote = [Unit(1, "Nuevo nombre", "x", 1), Unit(3, "C", "z", 1)]
    monkeypatch.setattr(GEConnection, "get_units", lambda self, communes: iter(remote))

    assert pull_units(GEConnection(), db) == 2
    assert [u.name for u in db.get_units()] == ["Nuevo nombre", "B", "C"]


@pytest.mark.parametrize(
    "dates", [(None, None), (datetime(2025, 1, 1), None), (None, datetime(2025, 2, 1))]
)
def test_push_without_dates_is_rejected(monkeypatch, dates: tuple) -> None:
    def post(*args, **kw):
        pytest.fail("nothing must be sent")

    monkeypatch.setattr(requests, "post", post)

    with pytest.raises(MissingDatesError):
        GEConnection().push_consumption(Consumption(1, *dates, quantity=1.0))
