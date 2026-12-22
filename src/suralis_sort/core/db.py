import datetime as dt
import importlib.resources
import sqlite3

from typing_extensions import Self

from suralis_sort import data
from suralis_sort.core.config import get_config
from suralis_sort.core.errors import (
    ReceiptOutOfRangeError,
    RepeatedReceiptError,
    UnitNotFoundError,
)
from suralis_sort.core.models import Unit
from suralis_sort.core.parser import SuralisReceipt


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
            raise UnitNotFoundError()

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

    def get_units(self) -> list[Unit]:
        cursor = self._conn.execute("SELECT * FROM units")
        buffer = []

        for unit in cursor.fetchall():
            buffer.append(Unit(id=unit[0], name=unit[1], address=unit[2]))

        return buffer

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

    def get_unit_by_id(self, id: int) -> Unit | None:
        cursor = self._conn.execute(
            "SELECT id, name, address FROM units WHERE id = ?", (id,)
        )

        result = cursor.fetchone()

        if result is None:
            return None

        unit = Unit(id=result[0], name=result[1], address=result[2])
        return unit

    def get_unit_by_name(self, name: str) -> Unit | None:
        cursor = self._conn.execute(
            "SELECT id, name, address FROM units WHERE name = ?", (name,)
        )

        result = cursor.fetchone()

        if result is None:
            return None

        unit = Unit(id=result[0], name=result[1], address=result[2])
        return unit

    def get_receipts(
        self, unit: Unit | int | str | None = None
    ) -> list[SuralisReceipt]:
        buffer = []

        if unit is None:
            cursor = self._conn.execute("""
                SELECT
                    id, unit_id, actual_read, previous_read, used,
                    client_number_id, meter_number_id, total_account
                FROM
                    receipts""")

            while result := cursor.fetchone():
                receipt = SuralisReceipt(
                    receipt_number=result[0],
                    actual_read=dt.datetime.fromisoformat(result[2]),
                    previous_read=dt.datetime.fromisoformat(result[3]),
                    used=result[4],
                    client_number=result[5],
                    meter_number=result[6],
                    total_account=result[7],
                )
                buffer.append(receipt)

            return buffer

        elif isinstance(unit, int):
            unit: Unit | None = self.get_unit_by_id(unit)
        elif isinstance(unit, str):
            unit: Unit | None = self.get_unit_by_name(unit)

        if unit is None:
            raise UnitNotFoundError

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
            receipt = SuralisReceipt(
                receipt_number=result[0],
                actual_read=dt.datetime.fromisoformat(result[2]),
                previous_read=dt.datetime.fromisoformat(result[3]),
                used=result[4],
                client_number=result[5],
                meter_number=result[6],
                total_account=result[7],
            )
            buffer.append(receipt)

        return buffer

    def delete_all_receipts(self) -> int:
        self._conn.execute("DELETE FROM receipts")
        cursor = self._conn.execute("SELECT changes()")
        return int(cursor.fetchone()[0])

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
