import json
from collections.abc import Generator
from dataclasses import dataclass
from datetime import UTC, datetime
from email.utils import format_datetime
from io import BytesIO
from pathlib import Path
from typing import Iterable, Self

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

    def as_data(self) -> dict[str, str]:
        return {
            "divisionId": str(self.unit_id),
            "tipoSumistroId": "1",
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

    def push_consumption(self, consumption: Consumption) -> bool:
        """Post a consumption to Gestiona Energía.

        Raises:
            MissingDatesError: When a read date is missing.
        """
        if consumption.initial_read_date is None or consumption.final_read_date is None:
            raise MissingDatesError()

        self.raise_invalid_session()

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


def pull_units(conn: GEConnection, db: Database) -> int:
    """Add or update in the database the units of the platform."""
    count = 0

    for unit in conn.get_units(db.get_communes()):
        db.add_unit(unit)
        count += 1

    return count
