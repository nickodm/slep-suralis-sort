import pytest

from suralis_sort.core.db import Database
from suralis_sort.core.db.errors import *
from suralis_sort.core.models import Client, Meter


def add_client(db: Database, number: str = "100", unit_id: int = 1) -> Client:
    client = Client(number, unit_id)
    db.add_client(client)
    return client


def add_meter(db: Database, client: Client, number: str = "7") -> Meter:
    assert client.id is not None
    meter = Meter(number, client.id)
    db.add_meter(meter)
    return meter


def add_receipt(db: Database, meter: Meter) -> None:
    db._conn.execute(
        "INSERT INTO receipt(receipt_number, current_read_date, "
        "previous_read_date, used, total_account, meter_id) "
        "VALUES ('1', '2030-01-01', '2030-01-01', 1, 1, ?)",
        (meter.id,),
    )


def test_update_client(db: Database) -> None:
    client = add_client(db)

    client.number, client.unit_id = "300", 2
    db.update_client(client)

    assert list(db.get_clients()) == [client]


def test_repeated_client(db: Database) -> None:
    add_client(db, "100")
    other = add_client(db, "200")

    with pytest.raises(RepeatedClientError):
        add_client(db, "100", 2)

    other.number = "100"
    with pytest.raises(RepeatedClientError):
        db.update_client(other)


@pytest.mark.parametrize("number", ["", "1-9", "abc", "١٢"])
def test_invalid_client_number(db: Database, number: str) -> None:
    with pytest.raises(InvalidNumberError):
        add_client(db, number)


def test_meter_leading_zeros(db: Database) -> None:
    client = add_client(db)

    assert add_meter(db, client, "007").number == "7"
    with pytest.raises(RepeatedMeterError):
        add_meter(db, client, "7")


def test_move_meter(db: Database) -> None:
    first = add_client(db, "100")
    second = add_client(db, "200", 2)
    meter = add_meter(db, first)

    assert second.id is not None
    meter.number, meter.client_id = "8", second.id
    db.update_meter(meter)

    assert db.get_meter("8", second) == meter
    with pytest.raises(MeterNotRegisteredError):
        db.get_meter("8", first)


def test_delete(db: Database) -> None:
    client = add_client(db)
    meter = add_meter(db, client)

    with pytest.raises(ClientInUseError):
        db.delete_client(client)

    db.delete_meter(meter)
    db.delete_client(client)

    assert list(db.get_meters()) == []
    with pytest.raises(ClientNumberNotFound):
        db.get_client_by_number("100")


def test_meter_with_receipts_is_kept(db: Database) -> None:
    meter = add_meter(db, add_client(db))
    add_receipt(db, meter)

    with pytest.raises(MeterInUseError):
        db.delete_meter(meter)
