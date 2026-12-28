from datetime import datetime

import pytest
import requests

from suralis_sort.core.db import Database
from suralis_sort.core.models import SuralisReceipt, Unit
from suralis_sort.core.remote import (
    AlreadyUploadedError,
    Consumption,
    GEConnection,
    MissingDatesError,
    ReceiptCheck,
    Token,
    is_protected,
    push_all,
    pending_consumptions,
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


def _remote_consumptions(monkeypatch, remote: list[Consumption]) -> None:
    monkeypatch.setattr(GEConnection, "raise_invalid_session", lambda self: None)
    monkeypatch.setattr(
        GEConnection, "get_consumptions", lambda self, unit, year: iter(remote)
    )


@pytest.mark.parametrize(
    ("remote_date", "quantity", "expected"),
    [
        (datetime(2025, 3, 5), 10.0, True),  # same month and quantity
        (datetime(2025, 4, 5), 10.0, False),  # other month
        (datetime(2025, 3, 5), 11.0, False),  # other quantity
        (None, 10.0, False),
    ],
)
def test_is_uploaded(monkeypatch, remote_date, quantity, expected) -> None:
    remote = Consumption(1, None, remote_date, quantity, id=7)
    _remote_consumptions(monkeypatch, [remote])
    local = Consumption(1, datetime(2025, 2, 1), datetime(2025, 3, 28), 10.0)

    assert GEConnection().is_uploaded(local) is (expected and quantity == 10.0)


def test_push_duplicate_is_rejected(monkeypatch) -> None:
    _remote_consumptions(
        monkeypatch, [Consumption(1, None, datetime(2025, 3, 5), 10.0, id=7)]
    )

    def post(*args, **kw):
        pytest.fail("nothing must be sent")

    monkeypatch.setattr(requests, "post", post)

    with pytest.raises(AlreadyUploadedError):
        GEConnection().push_consumption(
            Consumption(1, datetime(2025, 2, 1), datetime(2025, 3, 28), 10.0)
        )


def test_pending_consumptions_sums_period_and_skips_uploaded() -> None:
    def check(number, client, used, start, uploaded, unit=Unit(1, "A", "x", 1)):
        r = SuralisReceipt(
            datetime(2025, 3, 1), datetime(2025, start, 1), used, client, number, "m", 1
        )
        return ReceiptCheck(r, unit, uploaded)

    checks = [
        check("1", "a", 4.0, 2, False),  # same unit and period: summed
        check("2", "b", 6.0, 2, False),
        check("3", "a", 9.0, 1, True),  # already uploaded
        check("4", "a", 1.0, 1, None, unit=None),  # no unit
    ]

    [c] = pending_consumptions(checks)

    assert (c.unit_id, c.quantity) == (1, 10.0)


def test_is_protected_by_year() -> None:
    assert is_protected(Consumption(1, None, datetime(2025, 5, 1), 1.0))
    assert not is_protected(Consumption(1, None, datetime(2026, 5, 1), 1.0))
    assert not is_protected(Consumption(1, None, None, 1.0))


def test_push_all_reports_each_outcome(monkeypatch) -> None:
    def push(self, c):
        if c.quantity == 1.0:
            raise AlreadyUploadedError()
        return c.quantity != 3.0

    monkeypatch.setattr(GEConnection, "push_consumption", push)
    items = [Consumption(1, None, datetime(2026, 1, 1), q) for q in (1.0, 2.0, 3.0)]

    statuses = [r.status for r in push_all(GEConnection(), items)]

    assert statuses == ["skipped", "pushed", "failed"]
