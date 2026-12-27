from collections.abc import Generator
from io import BytesIO

import openpyxl as xl
import requests
from openpyxl.worksheet.worksheet import Worksheet

from suralis_sort.core.models import Unit

REPORTS = "https://reportes.minenergia.cl/2017"
ID = "1530"


class GEConnection:
    """Remote connection to Gestiona Energía."""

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
