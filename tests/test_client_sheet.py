from collections.abc import Callable
from pathlib import Path

import pytest
from openpyxl import load_workbook

from suralis_sort.core.client_sheet import SHEET, import_sheet, write_sheet
from suralis_sort.core.db import Database
from suralis_sort.core.errors import SuralisSortError
from suralis_sort.core.models import Client, Meter


@pytest.fixture
def path(tmp_path: Path) -> Path:
    return tmp_path / "clientes.xlsx"


def fill_template(db: Database, path: Path, row: tuple) -> None:
    write_sheet(db, path, template=True)
    wb = load_workbook(path)
    for column, value in enumerate(row, 1):
        wb[SHEET].cell(2, column, value)
    wb.save(path)


def test_round_trip(new_db: Callable[[], Database], path: Path) -> None:
    source = new_db()
    client = Client("0100", 1)
    source.add_client(client)
    source.add_client(Client("200", 2))
    assert client.id is not None
    source.add_meter(Meter("5", client.id))
    source.add_meter(Meter("6", client.id))
    assert write_sheet(source, path) == 3

    target = new_db()
    report = import_sheet(target, path)

    assert (report.clients, report.meters, report.problems) == (2, 2, [])
    assert [c.number for c in target.get_clients()] == ["0100", "200"]
    assert import_sheet(target, path).unchanged == 3


@pytest.mark.parametrize(
    "row",
    [
        (2, "", "100", "5"),  # client of another unit
        (9, "", "300", ""),  # unit does not exist
        (1, "", "400-5", ""),  # client number with verifier digit
        (1, "", "500", "abc"),  # invalid meter: the client is not added either
    ],
)
def test_bad_row_adds_nothing(db: Database, path: Path, row: tuple) -> None:
    db.add_client(Client("100", 1))
    fill_template(db, path, row)

    report = import_sheet(db, path)

    assert len(report.problems) == 1
    assert [c.number for c in db.get_clients()] == ["100"]
    assert list(db.get_meters()) == []


def test_numbers_typed_in_excel(db: Database, path: Path) -> None:
    fill_template(db, path, (1.0, "", 600.0, 7))

    assert import_sheet(db, path).problems == []
    assert [c.number for c in db.get_clients()] == ["600"]
    assert [m.number for m in db.get_meters()] == ["7"]


def test_not_excel(db: Database, path: Path) -> None:
    path.write_text("x")

    with pytest.raises(SuralisSortError):
        import_sheet(db, path)
