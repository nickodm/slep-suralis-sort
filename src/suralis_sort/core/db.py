import datetime as dt
import importlib.resources
import sqlite3
from dataclasses import dataclass
from typing import Generator

from typing_extensions import Self

from suralis_sort import data
from suralis_sort.core.config import get_config
from suralis_sort.core.errors import (
    ReceiptOutOfRangeError,
    RepeatedClientNumberError,
    RepeatedMeterError,
    RepeatedReceiptError,
    UnitNotFoundError,
)
from suralis_sort.core.models import Unit
from suralis_sort.core.parser import SuralisReceipt


@dataclass
class SummaryReceiptCountByUnit:
    unit: Unit
    count: int
    used: float
    total_account: int


@dataclass
class SummaryReceiptByPeriod:
    unit: Unit
    previous_read: dt.datetime
    actual_read: dt.datetime
    count: int
    used: float
    total_account: int


class Database:
    __instance: Self | None = None

    def __new__(cls, conn: sqlite3.Connection) -> Self:
        if cls.__instance is not None:
            return cls.__instance
        else:
            self = super().__new__(cls)
            self.__init__(conn)
            return self

    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn
        self.run_ddl()
        self.run_dml()

    def run_ddl(self) -> None:
        ddl = importlib.resources.read_text(data, "ddl.sql")
        self._conn.executescript(ddl)

    def run_dml(self) -> None:
        dml = importlib.resources.read_text(data, "dml.sql")
        self._conn.executescript(dml)

    def add_receipt(self, receipt: SuralisReceipt) -> None:
        """Add a receipt to the database.

        Raises:
            RepeatedReceptError: When the receipt already exists in the
                database.
        """
        conf = get_config()

        if conf.initial_date is not None and receipt.actual_read < conf.initial_date:
            raise ReceiptOutOfRangeError(receipt)

        client_number = receipt.client_number

        cursor = self._conn.execute(
            "SELECT c.unit_id FROM client_numbers c WHERE c.id = ?", [client_number]
        )

        try:
            unit_id: int = int(cursor.fetchone()[0])
        except TypeError:
            raise UnitNotFoundError(receipt)

        actual_read = receipt.actual_read.isoformat()
        previous_read = receipt.previous_read.isoformat()
        used = receipt.used
        meter_number = receipt.meter_number
        total_amount = receipt.total_account

        try:
            self._conn.execute(
                """INSERT INTO receipts(
                id,
                unit_id,
                actual_read,
                previous_read,
                used,
                client_number_id,
                meter_number_id,
                total_account
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                [
                    receipt.receipt_number,
                    unit_id,
                    actual_read,
                    previous_read,
                    used,
                    client_number,
                    meter_number,
                    total_amount,
                ],
            )
        except sqlite3.IntegrityError as e:
            if e.sqlite_errorcode == sqlite3.SQLITE_CONSTRAINT_PRIMARYKEY:
                raise RepeatedReceiptError(receipt)
            else:
                raise

    def add_client_number(self, client_number: str, unit_id: int) -> None:
        cursor = self._conn.execute(
            """
            SELECT u.name
            FROM client_numbers c
            INNER JOIN units u ON c.unit_id = u.id
            WHERE c.id = ?
            """,
            (client_number,),
        )

        result = cursor.fetchone()

        if result:
            raise RepeatedClientNumberError(client_number, result[0])

        self._conn.execute(
            "INSERT INTO client_numbers(id, unit_id) VALUES (?, ?)",
            (client_number, unit_id),
        )

    def add_meter_number(self, meter_number: str, client_number: str) -> None:
        cursor = self._conn.execute(
            """
            SELECT u.name, m.client_number_id
            FROM meter_numbers m
            INNER JOIN client_numbers c ON m.client_number_id = c.id
            INNER JOIN units u ON c.unit_id = u.id
            WHERE m.id = ?
            """,
            (meter_number,),
        )

        result = cursor.fetchone()

        if result:
            raise RepeatedMeterError(
                meter_number=meter_number, unit_name=result[0], client_number=result[1]
            )

        self._conn.execute(
            "INSERT INTO meter_numbers(id, client_number_id) VALUES (?, ?)",
            (meter_number, client_number),
        )

    def get_units(self) -> Generator[Unit]:
        cursor = self._conn.execute("SELECT * FROM units")

        while unit := cursor.fetchone():
            yield Unit(id=unit[0], name=unit[1], address=unit[2])

    def get_receipt_unit(self, receipt: SuralisReceipt) -> Unit | None:
        cursor = self._conn.execute(
            """
            SELECT u.id, u.name, u.address FROM units u
            INNER JOIN client_numbers c ON c.unit_id = u.id
            WHERE c.id = ?""",
            (receipt.client_number,),
        )

        result: tuple[int, str, str] | None = cursor.fetchone()

        if result is None:
            return None

        unit = Unit(id=result[0], name=result[1], address=result[2])
        return unit

    def get_unit_by_id(self, id: int) -> Unit:
        cursor = self._conn.execute(
            "SELECT id, name, address FROM units WHERE id = ?", (id,)
        )

        result = cursor.fetchone()

        if result is None:
            raise UnitNotFoundError(unit=id)

        unit = Unit(id=result[0], name=result[1], address=result[2])
        return unit

    def get_unit_by_name(self, name: str) -> Unit:
        cursor = self._conn.execute(
            "SELECT id, name, address FROM units WHERE name = ?", (name,)
        )

        result = cursor.fetchone()

        if result is None:
            raise UnitNotFoundError(unit=name)

        unit = Unit(id=result[0], name=result[1], address=result[2])
        return unit

    def get_receipts(
        self, unit: Unit | int | str | None = None
    ) -> Generator[SuralisReceipt]:

        if unit is None:
            cursor = self._conn.execute("""
                SELECT
                    id, unit_id, actual_read, previous_read, used,
                    client_number_id, meter_number_id, total_account
                FROM
                    receipts""")

            while result := cursor.fetchone():
                yield SuralisReceipt(
                    receipt_number=result[0],
                    actual_read=dt.datetime.fromisoformat(result[2]),
                    previous_read=dt.datetime.fromisoformat(result[3]),
                    used=result[4],
                    client_number=result[5],
                    meter_number=result[6],
                    total_account=result[7],
                )

            return

        elif isinstance(unit, int):
            unit: Unit = self.get_unit_by_id(unit)
        elif isinstance(unit, str):
            unit: Unit = self.get_unit_by_name(unit)

        cursor = self._conn.execute(
            """
            SELECT
                id, unit_id, actual_read, previous_read, used,
                client_number_id, meter_number_id, total_account
            FROM
                receipts
            WHERE unit_id = ?""",
            (unit.id,),
        )

        while result := cursor.fetchone():
            yield SuralisReceipt(
                receipt_number=result[0],
                actual_read=dt.datetime.fromisoformat(result[2]),
                previous_read=dt.datetime.fromisoformat(result[3]),
                used=result[4],
                client_number=result[5],
                meter_number=result[6],
                total_account=result[7],
            )

    def delete_all_receipts(self) -> int:
        self._conn.execute("DELETE FROM receipts")
        cursor = self._conn.execute("SELECT changes()")
        return int(cursor.fetchone()[0])

    def get_receipt_count_by_unit(self) -> Generator[SummaryReceiptCountByUnit]:
        cursor = self._conn.execute(
            """
            SELECT
                u.id,
                u.name,
                u.address,
                COUNT(r.id) AS count,
                COALESCE(SUM(r.used), 0) AS used,
                COALESCE(SUM(r.total_account), 0) AS total_account
            FROM units u
            LEFT JOIN receipts r ON r.unit_id = u.id
            GROUP BY u.name
            ORDER BY u.id ASC
            """
        )

        cursor.row_factory = sqlite3.Row

        while row := cursor.fetchone():
            yield SummaryReceiptCountByUnit(
                unit=Unit(
                    id=row["id"],
                    name=row["name"],
                    address=row["address"],
                ),
                count=row["count"],
                used=row["used"],
                total_account=row["total_account"],
            )

    def get_receipts_by_period(
        self, unit: Unit | int | str | None = None
    ) -> Generator[SummaryReceiptByPeriod]:
        """Aggregate receipts per unit and billing period.

        Receipts of the same unit sharing the same previous and actual read
        dates (e.g. from different client numbers) are summed together.
        """
        if isinstance(unit, int):
            unit = self.get_unit_by_id(unit)
        elif isinstance(unit, str):
            unit = self.get_unit_by_name(unit)

        query = """
            SELECT
                u.id,
                u.name,
                u.address,
                r.previous_read,
                r.actual_read,
                COUNT(r.id) AS count,
                COALESCE(SUM(r.used), 0) AS used,
                COALESCE(SUM(r.total_account), 0) AS total_account
            FROM receipts r
            INNER JOIN units u ON r.unit_id = u.id
            {where}
            GROUP BY u.id, r.previous_read, r.actual_read
            ORDER BY u.id ASC, r.previous_read ASC, r.actual_read ASC
        """

        if unit is None:
            cursor = self._conn.execute(query.format(where=""))
        else:
            cursor = self._conn.execute(
                query.format(where="WHERE u.id = ?"), (unit.id,)
            )

        cursor.row_factory = sqlite3.Row

        while row := cursor.fetchone():
            yield SummaryReceiptByPeriod(
                unit=Unit(id=row["id"], name=row["name"], address=row["address"]),
                previous_read=dt.datetime.fromisoformat(row["previous_read"]),
                actual_read=dt.datetime.fromisoformat(row["actual_read"]),
                count=row["count"],
                used=row["used"],
                total_account=row["total_account"],
            )

    def __enter__(self) -> Self:
        self._conn.__enter__()
        return self

    def __exit__(self, *args, **kw) -> None:
        self._conn.__exit__(*args, **kw)


def get_db() -> Database:
    config = get_config()
    conn = sqlite3.connect(config.db_path)
    db = Database(conn)
    return db
