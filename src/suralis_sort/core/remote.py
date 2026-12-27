import json
from collections.abc import Generator
from dataclasses import dataclass
from datetime import datetime
from io import BytesIO
from pathlib import Path
from typing import Self

import keyring
import openpyxl as xl
import requests
from keyring.errors import PasswordDeleteError
from openpyxl.worksheet.worksheet import Worksheet

from suralis_sort.core import pdirs
from suralis_sort.core.models import Unit

APPNAME = "suralis-sort"
API = "https://api-gestionaenergia.minenergia.cl/api"
REPORTS = "https://reportes.minenergia.cl/2017"
ID = "1530"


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

    def get_units(self) -> Generator[Unit]:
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

        for row in rows:
            id: int = row[5]
            name: str = row[4]
            address: str = row[2]

            # TODO: commune_id
            yield Unit(id, name, address, 0)

        wb.close()
