import datetime as dt
import sqlite3
import unittest

from suralis_sort.core.db import Database
from suralis_sort.core.db.errors import *
from suralis_sort.core.models import Client, Meter, Unit


class ClientMeterCrudTest(unittest.TestCase):
    def test_crud(self) -> None:
        db = Database(sqlite3.connect(":memory:"))
        db.add_unit(Unit(1, "A", "x", 1))
        db.add_unit(Unit(2, "B", "y", 1))

        first, second = Client("100", 1), Client("200", 1)
        db.add_client(first)
        db.add_client(second)
        self.assertRaises(RepeatedClientError, db.add_client, Client("100", 2))
        self.assertRaises(InvalidNumberError, db.add_client, Client("1-9", 1))
        second.number = "100"
        self.assertRaises(RepeatedClientError, db.update_client, second)
        second.number, second.unit_id = "300", 2
        db.update_client(second)

        meter = Meter("007", first.id)
        db.add_meter(meter)
        self.assertEqual(list(db.get_meters()), [meter])
        self.assertEqual(meter.number, "7")
        self.assertRaises(RepeatedMeterError, db.add_meter, Meter("7", first.id))
        self.assertRaises(ClientInUseError, db.delete_client, first)
        meter.number, meter.client_id = "8", second.id
        db.update_meter(meter)
        self.assertEqual(db.get_meter("8", second), meter)
        self.assertRaises(MeterNotRegisteredError, db.get_meter, "8", first)

        date = dt.date(2030, 1, 1).isoformat()
        db._conn.execute(
            "INSERT INTO receipt(receipt_number, current_read_date, "
            "previous_read_date, used, total_account, meter_id) "
            "VALUES ('1', ?, ?, 1, 1, ?)",
            (date, date, meter.id),
        )
        self.assertRaises(MeterInUseError, db.delete_meter, meter)

        db.delete_client(first)
        self.assertEqual(list(db.get_clients()), [second])
        self.assertRaises(ClientNumberNotFound, db.get_client_by_number, "100")


if __name__ == "__main__":
    unittest.main()
