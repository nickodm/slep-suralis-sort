import json
import math
from collections.abc import Generator
from dataclasses import dataclass
from datetime import UTC, datetime
from email.utils import format_datetime
from io import BytesIO
from pathlib import Path
from typing import Iterable, Literal, Self

import keyring
import openpyxl as xl
import requests
from keyring.errors import PasswordDeleteError
from openpyxl.worksheet.worksheet import Worksheet

from suralis_sort.core import pdirs
from suralis_sort.core.db import Database
from suralis_sort.core.errors import SuralisSortError
from suralis_sort.core.models import Commune, SuralisReceipt, Unit

APPNAME = "suralis-sort"
API = "https://api-gestionaenergia.minenergia.cl/api"
REPORTS = "https://reportes.minenergia.cl/2017"
ID = "1530"

# Consumptions of these years are already settled in the platform, so they
# are never pushed without an explicit confirmation.
PROTECTED_YEARS = frozenset({2025})


def _http_date(dt: datetime) -> str:
    return format_datetime(dt.astimezone(UTC), usegmt=True)


def _parse_date(value: str | None) -> datetime | None:
    return None if value is None else datetime.fromisoformat(value)


class GEConnectionError(SuralisSortError): ...


class InvalidSessionError(GEConnectionError):
    def __init__(self) -> None:
        super().__init__("Sesión inválida. Por favor, inicie sesión nuevamente.")


class MissingDatesError(GEConnectionError):
    def __init__(self) -> None:
        super().__init__(
            "No se puede cargar un consumo sin fecha de lectura inicial y final."
        )


class AlreadyUploadedError(GEConnectionError):
    def __init__(self) -> None:
        super().__init__(
            "Ya existe un consumo igual (misma cantidad y mes) en la plataforma."
        )


@dataclass
class Consumption:
    unit_id: int
    initial_read_date: datetime | None  # the platform may lack the dates
    final_read_date: datetime | None
    quantity: float
    id: int | None = None

    @classmethod
    def from_receipt(cls, receipt: SuralisReceipt) -> Self:
        quantity = receipt.used
        initial_read_date = receipt.previous_read
        final_read_date = receipt.actual_read

        return cls(0, initial_read_date, final_read_date, quantity)

    def is_duplicate_of(self, other: "Consumption") -> bool:
        """Whether both consumptions are of the same unit, have the same
        quantity and are loaded in the same month (the one of the final
        read date).
        """
        if self.final_read_date is None or other.final_read_date is None:
            return False

        return (
            self.unit_id == other.unit_id
            and math.isclose(self.quantity, other.quantity, abs_tol=1e-6)
            and (self.final_read_date.year, self.final_read_date.month)
            == (other.final_read_date.year, other.final_read_date.month)
        )

    def as_data(self) -> dict[str, str]:
        return {
            "divisionId": str(self.unit_id),
            "tipoSuministroId": "1",
            "compraAgregada": "false",
            "inicioLectura": _http_date(self.initial_read_date),
            "finLectura": _http_date(self.final_read_date),
            "cantidad": str(self.quantity),
        }

    def as_multipart(self) -> dict[str, tuple[None, str]]:
        return {name: (None, value) for name, value in self.as_data().items()}


@dataclass
class Token:
    key: str
    expiration: datetime

    @classmethod
    def read_json(cls, s: str) -> Self:
        """Read the token from a raw JSON."""
        data: dict[str, str] = json.loads(s)
        return cls(data["token"], datetime.fromisoformat(data["expiration"]))

    def is_expired(self) -> bool:
        """Check whether the token is expired."""
        return datetime.now(self.expiration.tzinfo) >= self.expiration


class GEConnection:
    """Remote connection to Gestiona Energía."""

    _EMAIL_PATH: Path = pdirs.user_state_path / "ge_email"

    def __init__(self) -> None:
        self.token: Token | None = None

    def _save_email(self, email: str) -> None:
        with open(self._EMAIL_PATH, "w", encoding="utf-8") as fp:
            fp.write(email)

    def read_email(self) -> str | None:
        if not self._EMAIL_PATH.exists():
            return

        with open(self._EMAIL_PATH, "r", encoding="utf-8") as fp:
            return fp.read()

    def login(self, email: str, password: str) -> bool:
        """Login in Gestiona Energía and save the access token in the
        system's keyring.

        Returns:
            bool: Whether the login was successfull.
        """
        body = {"email": email, "password": password}

        with requests.post(f"{API}/account/login", json=body, timeout=30) as res:
            if res.status_code == 400:
                return False
            elif res.status_code != 200:
                res.raise_for_status()

            token: str = res.content.decode()

        keyring.set_password(APPNAME, email, token)
        self._save_email(email)
        return True

    def logout(self) -> bool:
        """Logout in Gestiona Energía and delete the access token from
        the system's keyring.

        Returns:
            bool: Whether there was a session to close.
        """
        email = self.read_email()

        if not email:
            return False

        try:
            keyring.delete_password(APPNAME, email)
        except PasswordDeleteError:
            return False
        else:
            self._EMAIL_PATH.unlink(missing_ok=True)
            return True

    def fetch_token(self) -> bool:
        """Fetch the token from the keyring, with the given email."""
        email = self.read_email()

        if not email:
            return False

        raw = keyring.get_password(APPNAME, email)

        if raw is None:
            return False

        try:
            self.token = Token.read_json(raw)
        except ValueError, KeyError:
            return False

        return True

    def is_logged_in(self) -> bool:
        """Check whether the connection is ok."""
        return self.fetch_token() and not self.token.is_expired()

    def raise_invalid_session(self) -> None:
        """Raise if the session is not valid."""
        if not self.is_logged_in():
            raise InvalidSessionError()

    def get_units(self, communes: Iterable[Commune]) -> Generator[Unit]:
        """Fetch the units from the remote platform. This does not need
        any token.
        """
        with requests.get(f"{REPORTS}/edificios/{ID}.xlsx", timeout=30) as res:
            res.raise_for_status()
            wb = xl.open(BytesIO(res.content), read_only=True)

        ws: Worksheet = wb[wb.sheetnames[0]]

        rows: Generator[tuple] = ws.iter_rows(
            min_row=5, min_col=2, max_col=17, values_only=True
        )

        commune_name_id: dict[str, int] = {c.name: c.id for c in communes}

        for row in rows:
            id: int = row[5]
            name: str = row[4].strip()
            address: str = row[2].strip()
            commune_name: str = row[1]

            if commune_name not in commune_name_id:
                raise GEConnectionError(f"Comuna desconocida: {commune_name}")

            yield Unit(id, name, address, commune_name_id[commune_name])

        wb.close()

    def is_uploaded(self, consumption: Consumption) -> bool:
        """Check whether the platform already has a consumption with the
        same unit, quantity and month.

        Raises:
            MissingDatesError: When the final read date is missing.
        """
        if consumption.final_read_date is None:
            raise MissingDatesError()

        year = consumption.final_read_date.year

        return any(
            consumption.is_duplicate_of(c)
            for c in self.get_consumptions(consumption.unit_id, year)
        )

    def push_consumption(self, consumption: Consumption) -> bool:
        """Post a consumption to Gestiona Energía.

        Raises:
            MissingDatesError: When a read date is missing.
            AlreadyUploadedError: When the platform already has it.
        """
        if consumption.initial_read_date is None or consumption.final_read_date is None:
            raise MissingDatesError()

        self.raise_invalid_session()

        if self.is_uploaded(consumption):
            raise AlreadyUploadedError()

        headers = {"Authorization": f"Bearer {self.token.key}"}
        parts = consumption.as_multipart()

        with requests.post(f"{API}/aguas", headers=headers, files=parts) as res:
            res.raise_for_status()

            if res.status_code == 200 and res.json()["ok"]:
                return True

        return False

    def get_consumptions(self, unit_id: int, year: int) -> Generator[Consumption]:
        """Get unit consumptions from Gestiona Energía, in the given year."""
        self.raise_invalid_session()
        headers = {"Authorization": f"Bearer {self.token.key}"}

        params = {
            "divisionId": unit_id,
            "anioDoc": year,
        }

        i = 1

        while True:
            params["page"] = i

            with requests.get(
                f"{API}/aguas", params=params, headers=headers, timeout=30
            ) as res:
                res.raise_for_status()
                data: dict = res.json()

            consumptions: list[dict] = data["consumos"]

            if not consumptions:
                break

            for c in consumptions:
                initial_read_date = _parse_date(c["inicioLectura"])
                final_read_date = _parse_date(c["finLectura"])
                yield Consumption(
                    id=c["id"],
                    initial_read_date=initial_read_date,
                    final_read_date=final_read_date,
                    quantity=c["cantidad"],
                    unit_id=c["divisionId"],
                )

            i += 1


@dataclass
class ReceiptCheck:
    receipt: SuralisReceipt
    unit: Unit | None
    uploaded: bool | None  # None when the receipt has no unit


def check_receipts(
    conn: GEConnection, db: Database, unit: int | str | None = None
) -> list[ReceiptCheck]:
    """Check which receipts are already uploaded to the platform.

    Receipts of a unit sharing the same read dates are summed before
    comparing, as they are uploaded as a single consumption.

    Args:
        unit: ID or name of the unit to filter the receipts.
    """
    conn.raise_invalid_session()

    entries: list[tuple[SuralisReceipt, Unit | None, tuple | None]] = []
    totals: dict[tuple, float] = {}

    for receipt in db.get_receipts(unit):
        receipt_unit = db.get_receipt_unit(receipt)
        key = None

        if receipt_unit is not None:
            key = (receipt_unit.id, receipt.previous_read, receipt.actual_read)
            totals[key] = totals.get(key, 0.0) + receipt.used

        entries.append((receipt, receipt_unit, key))

    remote: dict[tuple[int, int], list[Consumption]] = {}
    uploaded: dict[tuple, bool] = {}
    results: list[ReceiptCheck] = []

    for receipt, receipt_unit, key in entries:
        if receipt_unit is None or key is None:
            results.append(ReceiptCheck(receipt, None, None))
            continue

        if key not in uploaded:
            consumption = Consumption(
                receipt_unit.id, receipt.previous_read, receipt.actual_read, totals[key]
            )
            year = receipt.actual_read.year
            if (receipt_unit.id, year) not in remote:
                remote[receipt_unit.id, year] = list(
                    conn.get_consumptions(receipt_unit.id, year)
                )
            uploaded[key] = any(
                consumption.is_duplicate_of(c) for c in remote[receipt_unit.id, year]
            )

        results.append(ReceiptCheck(receipt, receipt_unit, uploaded[key]))

    return results


def pending_consumptions(checks: Iterable[ReceiptCheck]) -> list[Consumption]:
    """Build the consumptions to upload from the receipts not yet uploaded.

    There is one consumption per unit and period, summing its receipts,
    so nothing is uploaded twice.
    """
    totals: dict[tuple[int, datetime, datetime], float] = {}

    for check in checks:
        if check.unit is None or check.uploaded is not False:
            continue

        r = check.receipt
        key = (check.unit.id, r.previous_read, r.actual_read)
        totals[key] = totals.get(key, 0.0) + r.used

    return [
        Consumption(unit_id, initial, final, round(total, 6))
        for (unit_id, initial, final), total in sorted(
            totals.items(), key=lambda item: (item[0][0], item[0][2])
        )
    ]


def is_protected(consumption: Consumption) -> bool:
    """Whether the consumption belongs to a year that needs confirmation."""
    final = consumption.final_read_date
    return final is not None and final.year in PROTECTED_YEARS


@dataclass
class PushResult:
    consumption: Consumption
    status: Literal["pushed", "skipped", "failed"]
    message: str = ""


def push_all(
    conn: GEConnection, consumptions: Iterable[Consumption]
) -> Generator[PushResult]:
    """Push each consumption, yielding the outcome of every one. A failure
    does not stop the following pushes.
    """
    for c in consumptions:
        try:
            ok = conn.push_consumption(c)
        except AlreadyUploadedError:
            yield PushResult(c, "skipped", "ya estaba subido, se omite")
        except GEConnectionError as e:
            yield PushResult(c, "failed", str(e))
        else:
            if ok:
                yield PushResult(c, "pushed")
            else:
                yield PushResult(c, "failed", "la plataforma no lo aceptó")


def pull_units(conn: GEConnection, db: Database) -> int:
    """Add or update in the database the units of the platform."""
    count = 0

    for unit in conn.get_units(db.get_communes()):
        db.add_unit(unit)
        count += 1

    return count
