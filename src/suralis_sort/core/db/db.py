import datetime as dt
import importlib.resources
import sqlite3
from dataclasses import dataclass
from typing import Generator

from typing_extensions import Self

from suralis_sort import data
from suralis_sort.core.config import get_config
from suralis_sort.core.db.errors import *
from suralis_sort.core.errors import SuralisSortError
from suralis_sort.core.models import COMPANY_ID, Client, Commune, Meter, Unit
from suralis_sort.core.parser import SuralisReceipt

def check_number(number: str) -> str:
    number = number.strip()

    if not (number.isascii() and number.isdigit()):
        raise InvalidNumberError(number)

    return number


def check_meter_number(number: str) -> str:
    # The receipt parser drops leading zeros, so stored numbers must too.
    stripped = check_number(number).lstrip("0")

    if not stripped:
        raise InvalidNumberError(number)

    return stripped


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
    CURRENT_VERSION: int = 2
    __instance: Self | None = None

    def __new__(cls, conn: sqlite3.Connection) -> Self:
        if cls.__instance is not None:
            return cls.__instance
        else:
            self = super().__new__(cls)
            return self

    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn
        self._conn.execute("PRAGMA foreign_keys = ON")

        version = self.version()

        if version == 0:
            self.run_ddl()
            self.run_dml()
        elif version != self.CURRENT_VERSION:
            path = self._conn.execute("PRAGMA database_list").fetchone()[2]
            raise SchemaVersionError(version, path)

    def run_ddl(self) -> None:
        """Create the schema in an empty database."""
        ddl = importlib.resources.read_text(data, "ddl.sql")
        self._conn.executescript(ddl)

    def run_dml(self) -> None:
        dml = importlib.resources.read_text(data, "dml.sql")
        self._conn.executescript(dml)

    def version(self) -> int:
        cursor = self._conn.execute("PRAGMA user_version")
        return cursor.fetchone()[0]

    #############
    ## RECEIPT ##
    #############

    def add_receipt(self, receipt: SuralisReceipt) -> None:
        """Add a receipt to the database.

        Raises:
            RepeatedReceptError: When the receipt already exists in the
                database.
        """
        conf = get_config()

        if conf.initial_date is not None and receipt.actual_read < conf.initial_date:
            raise ReceiptOutOfRangeError(receipt)

        try:
            client = self.get_client_by_number(receipt.client_number)
        except ClientNumberNotFound as e:
            raise UnitNotFoundError(receipt) from e

        meter = self._conn.execute(
            "SELECT id FROM meter WHERE client_id = ? AND number = ?",
            (client.id, receipt.meter_number),
        ).fetchone()

        if meter is None:
            raise MeterNotFoundError(receipt)

        meter_id: int = meter[0]

        try:
            self._conn.execute(
                """INSERT INTO receipt(
                receipt_number,
                current_read_date,
                previous_read_date,
                used,
                total_account,
                meter_id
                ) VALUES (?, ?, ?, ?, ?, ?)""",
                [
                    receipt.receipt_number,
                    receipt.actual_read.date().isoformat(),
                    receipt.previous_read.date().isoformat(),
                    receipt.used,
                    receipt.total_account,
                    meter_id,
                ],
            )
        except sqlite3.IntegrityError as e:
            if e.sqlite_errorcode == sqlite3.SQLITE_CONSTRAINT_UNIQUE:
                raise RepeatedReceiptError(receipt)
            else:
                raise

    def get_receipts(
        self, unit: Unit | int | str | None = None
    ) -> Generator[SuralisReceipt]:

        if isinstance(unit, int):
            unit = self.get_unit_by_id(unit)
        elif isinstance(unit, str):
            unit = self.get_unit_by_name(unit)

        query = """
            SELECT
                r.receipt_number, r.current_read_date, r.previous_read_date,
                r.used, c.number, m.number, r.total_account
            FROM receipt r
            INNER JOIN meter m ON m.id = r.meter_id
            INNER JOIN client c ON c.id = m.client_id"""
        params: tuple[int, ...] = ()

        if unit is not None:
            query += " WHERE c.unit_id = ?"
            params = (unit.id,)

        cursor = self._conn.execute(query, params)

        while result := cursor.fetchone():
            yield SuralisReceipt(
                receipt_number=result[0],
                actual_read=dt.datetime.fromisoformat(result[1]),
                previous_read=dt.datetime.fromisoformat(result[2]),
                used=result[3],
                client_number=result[4],
                meter_number=result[5],
                total_account=result[6],
            )

    def delete_receipts_all(self) -> int:
        self._conn.execute("DELETE FROM receipt")
        cursor = self._conn.execute("SELECT changes()")
        return int(cursor.fetchone()[0])

    ############
    ## CLIENT ##
    ############

    def add_client(self, client: Client) -> None:
        client.number = check_number(client.number)

        try:
            cursor = self._conn.execute(
                """INSERT INTO client(number, unit_id, company_id)
                VALUES (?, ?, ?) RETURNING id""",
                (client.number, client.unit_id, client.company_id),
            )
            client.id = cursor.fetchone()[0]
        except sqlite3.IntegrityError as e:
            self._raise_if_repeated_client(e, client.number)
            raise

    def get_clients(self) -> Generator[Client]:
        cursor = self._conn.execute(
            """SELECT id, number, unit_id, company_id FROM client
            WHERE company_id = ? ORDER BY unit_id, number""",
            (COMPANY_ID,),
        )

        for row in cursor:
            yield Client(id=row[0], number=row[1], unit_id=row[2], company_id=row[3])

    def get_client_by_number(self, number: str) -> Client:
        cursor = self._conn.execute(
            """SELECT id, number, unit_id, company_id FROM client
            WHERE company_id = ? AND number = ?""",
            (COMPANY_ID, number),
        )

        row = cursor.fetchone()

        if row is None:
            raise ClientNumberNotFound(number)

        return Client(id=row[0], number=row[1], unit_id=row[2], company_id=row[3])

    def get_client_by_id(self, id: int) -> Client:
        cursor = self._conn.execute(
            "SELECT id, number, unit_id, company_id FROM client WHERE id = ?", (id,)
        )

        row = cursor.fetchone()

        if row is None:
            raise ClientNumberNotFound(str(id))

        return Client(id=row[0], number=row[1], unit_id=row[2], company_id=row[3])

    def update_client(self, client: Client) -> None:
        """Save the number and unit of a client. Its receipts follow it."""
        client.number = check_number(client.number)

        try:
            self._conn.execute(
                "UPDATE client SET number = ?, unit_id = ? WHERE id = ?",
                (client.number, client.unit_id, client.id),
            )
        except sqlite3.IntegrityError as e:
            self._raise_if_repeated_client(e, client.number)
            raise

    def delete_client(self, client: Client) -> None:
        """Delete a client that has no meters."""
        try:
            self._conn.execute("DELETE FROM client WHERE id = ?", (client.id,))
        except sqlite3.IntegrityError as e:
            if e.sqlite_errorcode == sqlite3.SQLITE_CONSTRAINT_FOREIGNKEY:
                raise ClientInUseError(client.number) from e
            raise

    def _raise_if_repeated_client(
        self, error: sqlite3.IntegrityError, number: str
    ) -> None:
        if error.sqlite_errorcode == sqlite3.SQLITE_CONSTRAINT_UNIQUE:
            client = self.get_client_by_number(number)
            unit = self.get_unit_by_id(client.unit_id)
            raise RepeatedClientError(number, unit.name) from error

    ###########
    ## METER ##
    ###########

    def add_meter(self, meter: Meter) -> None:
        meter.number = check_meter_number(meter.number)

        try:
            cursor = self._conn.execute(
                "INSERT INTO meter(number, client_id) VALUES (?, ?) RETURNING id",
                (meter.number, meter.client_id),
            )
            meter.id = cursor.fetchone()[0]
        except sqlite3.IntegrityError as e:
            self._raise_if_repeated_meter(e, meter)
            raise

    def get_meters(self) -> Generator[Meter]:
        cursor = self._conn.execute(
            """SELECT m.id, m.number, m.client_id FROM meter m
            INNER JOIN client c ON c.id = m.client_id
            WHERE c.company_id = ? ORDER BY c.unit_id, c.number, m.number""",
            (COMPANY_ID,),
        )

        for row in cursor:
            yield Meter(id=row[0], number=row[1], client_id=row[2])

    def get_meter(self, number: str, client: Client) -> Meter:
        row = self._conn.execute(
            "SELECT id FROM meter WHERE client_id = ? AND number = ?",
            (client.id, number),
        ).fetchone()

        if row is None:
            raise MeterNotRegisteredError(number, client.number)

        return Meter(id=row[0], number=number, client_id=client.id)

    def update_meter(self, meter: Meter) -> None:
        """Save the number and client of a meter. Its receipts follow it."""
        meter.number = check_meter_number(meter.number)

        try:
            self._conn.execute(
                "UPDATE meter SET number = ?, client_id = ? WHERE id = ?",
                (meter.number, meter.client_id, meter.id),
            )
        except sqlite3.IntegrityError as e:
            self._raise_if_repeated_meter(e, meter)
            raise

    def delete_meter(self, meter: Meter) -> None:
        """Delete a meter that has no receipts."""
        try:
            self._conn.execute("DELETE FROM meter WHERE id = ?", (meter.id,))
        except sqlite3.IntegrityError as e:
            if e.sqlite_errorcode == sqlite3.SQLITE_CONSTRAINT_FOREIGNKEY:
                raise MeterInUseError(meter.number) from e
            raise

    def _raise_if_repeated_meter(
        self, error: sqlite3.IntegrityError, meter: Meter
    ) -> None:
        if error.sqlite_errorcode == sqlite3.SQLITE_CONSTRAINT_UNIQUE:
            client = self.get_client_by_id(meter.client_id)
            unit = self.get_unit_by_id(client.unit_id)
            raise RepeatedMeterError(meter.number, client.number, unit.name) from error

    #############
    ## COMMUNE ##
    #############

    def get_communes(self) -> Generator[Commune]:
        """Get all the communes in the database."""
        cursor = self._conn.execute("SELECT id, name FROM commune")

        for row in cursor:
            yield Commune(id=row[0], name=row[1])

    def add_commune(self, commune: Commune) -> None:
        """Add a commune to the database."""
        cursor = self._conn.execute(
            "INSERT INTO commune(name) VALUES (?) RETURNING id", (commune.name,)
        )

        id = cursor.fetchone()[0]
        commune.id = id

    ##########
    ## UNIT ##
    ##########

    def add_unit(self, unit: Unit) -> None:
        """Add a unit to the database. If the unit exists, update it."""
        self._conn.execute(
            """
            INSERT INTO unit(id, name, address, commune_id) VALUES (?, ?, ?, ?)
            ON CONFLICT(id) DO
                UPDATE SET
                    name = excluded.name,
                    address = excluded.address,
                    commune_id = excluded.commune_id
            """,
            (unit.id, unit.name, unit.address, unit.commune_id),
        )

    def get_units(self) -> Generator[Unit]:
        cursor = self._conn.execute("SELECT id, name, address, commune_id FROM unit")

        while unit := cursor.fetchone():
            yield Unit(id=unit[0], name=unit[1], address=unit[2], commune_id=unit[3])

    def get_receipt_unit(self, receipt: SuralisReceipt) -> Unit | None:
        cursor = self._conn.execute(
            """
            SELECT u.id, u.name, u.address, u.commune_id FROM unit u
            INNER JOIN client c ON c.unit_id = u.id
            INNER JOIN company co ON co.id = c.company_id
            WHERE co.id = ? AND c.number = ?""",
            (COMPANY_ID, receipt.client_number),
        )

        result: tuple[int, str, str, int] | None = cursor.fetchone()

        if result is None:
            return None

        unit = Unit(
            id=result[0], name=result[1], address=result[2], commune_id=result[3]
        )
        return unit

    def get_unit_by_id(self, id: int) -> Unit:
        cursor = self._conn.execute(
            "SELECT id, name, address, commune_id FROM unit WHERE id = ?", (id,)
        )

        result = cursor.fetchone()

        if result is None:
            raise UnitNotFoundError(unit=id)

        unit = Unit(
            id=result[0], name=result[1], address=result[2], commune_id=result[3]
        )
        return unit

    def get_unit_by_name(self, name: str) -> Unit:
        cursor = self._conn.execute(
            "SELECT id, name, address, commune_id FROM unit WHERE name = ?", (name,)
        )

        result = cursor.fetchone()

        if result is None:
            raise UnitNotFoundError(unit=name)

        unit = Unit(
            id=result[0], name=result[1], address=result[2], commune_id=result[3]
        )
        return unit

    #############
    ## SUMMARY ##
    #############

    def get_receipt_count_by_unit(self) -> Generator[SummaryReceiptCountByUnit]:
        cursor = self._conn.execute(
            """
            SELECT
                u.id,
                u.name,
                u.address,
                u.commune_id,
                COUNT(r.id) AS count,
                COALESCE(SUM(r.used), 0) AS used,
                COALESCE(SUM(r.total_account), 0) AS total_account
            FROM unit u
            LEFT JOIN v_unit_receipts r ON r.unit_id = u.id
            GROUP BY u.id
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
                    commune_id=row["commune_id"],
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
                u.commune_id,
                r.previous_read_date AS previous_read,
                r.current_read_date AS actual_read,
                COUNT(r.id) AS count,
                COALESCE(SUM(r.used), 0) AS used,
                COALESCE(SUM(r.total_account), 0) AS total_account
            FROM v_unit_receipts r
            INNER JOIN unit u ON r.unit_id = u.id
            {where}
            GROUP BY u.id, r.previous_read_date, r.current_read_date
            ORDER BY u.id ASC, r.previous_read_date ASC, r.current_read_date ASC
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
                unit=Unit(
                    id=row["id"],
                    name=row["name"],
                    address=row["address"],
                    commune_id=row["commune_id"],
                ),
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

    try:
        return Database(conn)
    except Exception:
        conn.close()
        raise


def check_backup(content: bytes) -> None:
    """Check that a database file can be used, before it replaces the current one.

    Raises:
        SuralisSortError: When it is not a database or has another schema version.
    """
    conn = sqlite3.connect(":memory:")

    try:
        conn.deserialize(content)
        version = conn.execute("PRAGMA user_version").fetchone()[0]
    except sqlite3.Error as e:
        raise SuralisSortError("El respaldo no contiene una base de datos válida.") from e
    finally:
        conn.close()

    if version != Database.CURRENT_VERSION:
        raise SchemaVersionError(version)
