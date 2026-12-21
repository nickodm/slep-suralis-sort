import importlib.resources
import sqlite3

from typing_extensions import Self

from suralis_sort import data
from suralis_sort.core.config import get_config
from suralis_sort.core.errors import UnitNotFoundError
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

    def add_receipt(self, receipt: SuralisReceipt) -> bool:
        id = receipt.client_number

        cursor = self._conn.execute(
            "SELECT c.unit_id FROM client_numbers c WHERE c.id = ?", [id]
        )

        try:
            unit_id: int = int(cursor.fetchone())
        except TypeError:
            raise UnitNotFoundError()

        actual_read = receipt.actual_read.isoformat()
        previous_read = receipt.previous_read.isoformat()
        used = receipt.used
        client_number = receipt.client_number
        meter_number = receipt.meter_number
        total_amount = receipt.total_account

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
                id,
                unit_id,
                actual_read,
                previous_read,
                used,
                client_number,
                meter_number,
                total_amount,
            ],
        )

        return False

    def get_units(self) -> list[Unit]:
        cursor = self._conn.execute("SELECT * FROM units")
        buffer = []

        for unit in cursor.fetchall():
            buffer.append(Unit(id=unit[0], name=unit[1], address=unit[2]))

        return buffer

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
