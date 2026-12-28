import datetime as dt
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import pypdf


COMPANY_ID = 1


@dataclass
class Client:
    number: str
    unit_id: int
    company_id: int = COMPANY_ID
    id: int | None = None


@dataclass
class Commune:
    id: int
    name: str


@dataclass
class Meter:
    number: str
    client_id: int
    id: int | None = None


@dataclass
class Unit:
    id: int
    name: str
    address: str
    commune_id: int

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)

    def as_text(self) -> str:
        return f"""\
ID        : {self.id}
Nombre    : {self.name}
Dirección : {self.address}"""


@dataclass
class SuralisReceipt:
    actual_read: dt.datetime
    previous_read: dt.datetime
    used: float
    client_number: str
    receipt_number: str
    meter_number: str
    total_account: int
    pdf: pypdf.PdfWriter | None = None

    def as_dict(self) -> dict:
        return asdict(self)

    def as_text(self) -> str:
        buffer = ""
        buffer += f"N° de Factura  : {self.receipt_number}\n"
        buffer += f"N° cliente     : {self.client_number}\n"
        buffer += f"N° medidor     : {self.meter_number}\n"
        buffer += f"Lectura previa : {self.previous_read.strftime('%d-%m-%Y')}\n"
        buffer += f"Lectura actual : {self.actual_read.strftime('%d-%m-%Y')}\n"
        buffer += f"Consumo        : {self.used} m3\n"
        buffer += f"Total a pagar  : {self.total_account}\n"
        return buffer

    def write_pdf(self, output: Path) -> bool:
        """Write the receipt PDF to `output`."""
        if self.pdf is None:
            return False

        with open(output, "wb") as fp:
            self.pdf.write(fp)

        return True

    def add_page(self, page: pypdf.PageObject) -> bool:
        if self.pdf is None:
            self.pdf = pypdf.PdfWriter()
        self.pdf.add_page(page)
        return True
