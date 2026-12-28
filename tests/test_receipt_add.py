import datetime as dt
from pathlib import Path

import pypdf
import pytest

from suralis_sort.cli.commands import receipt as cmd
from suralis_sort.core.db import Database
from suralis_sort.core.models import Client, Meter, SuralisReceipt


def make_receipt(number: str = "1", client: str = "100", meter: str = "7"):
    return SuralisReceipt(
        actual_read=dt.datetime(2030, 2, 1),
        previous_read=dt.datetime(2030, 1, 1),
        used=1.0,
        client_number=client,
        receipt_number=number,
        meter_number=meter,
        total_account=10,
        pdf=pypdf.PdfWriter(),
    )


@pytest.fixture
def run(monkeypatch, db: Database):
    saved: list[str] = []

    def _run(receipts, add_meters: bool) -> int:
        monkeypatch.setattr(cmd, "get_db", lambda: db)
        monkeypatch.setattr(cmd, "read_pdf_all", lambda path: iter(receipts))
        monkeypatch.setattr(
            cmd.saves, "save_receipt", lambda r, u: saved.append(r.receipt_number)
        )
        monkeypatch.setattr(cmd, "print", lambda *a, **k: None)
        monkeypatch.setattr(cmd, "eprint", lambda *a, **k: None)
        return cmd.cmd_add(Path("x.pdf"), None, add_meters)

    _run.saved = saved  # type: ignore[attr-defined]
    return _run


def meter_numbers(db: Database) -> list[str]:
    return [m.number for m in db.get_meters()]


def test_unknown_meter_rejected_without_flag(run, db: Database) -> None:
    db.add_client(Client("100", 1))

    assert run([make_receipt()], add_meters=False) == 1
    assert meter_numbers(db) == []
    assert run.saved == []


def test_unknown_meter_added_with_flag(run, db: Database) -> None:
    db.add_client(Client("100", 1))

    assert run([make_receipt()], add_meters=True) == 0
    assert meter_numbers(db) == ["7"]
    assert run.saved == ["1"]


def test_known_meter_not_duplicated(run, db: Database) -> None:
    client = Client("100", 1)
    db.add_client(client)
    assert client.id is not None
    db.add_meter(Meter("7", client.id))

    assert run([make_receipt()], add_meters=True) == 0
    assert meter_numbers(db) == ["7"]


def test_same_new_meter_in_two_receipts(run, db: Database) -> None:
    db.add_client(Client("100", 1))
    receipts = [make_receipt("1"), make_receipt("2")]

    assert run(receipts, add_meters=True) == 0
    assert meter_numbers(db) == ["7"]
    assert run.saved == ["1", "2"]


def test_unknown_client_is_not_created_with_flag(run, db: Database) -> None:
    assert run([make_receipt(client="999")], add_meters=True) == 1
    assert meter_numbers(db) == []
    assert run.saved == []


def test_repeated_receipt_after_flag(run, db: Database) -> None:
    db.add_client(Client("100", 1))

    assert run([make_receipt("1"), make_receipt("1")], add_meters=True) == 1
    assert run.saved == ["1"]
