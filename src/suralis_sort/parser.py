import datetime as dt
import re
from pathlib import Path

import pypdf
from typing_extensions import Self

PATTERN_ActualRead = re.compile(r"^LECTURA ACTUAL (\d{2})\-(\w+)\-(\d{4}) (\d+) m3$")
PATTERN_PreviousRead = re.compile(r"^LECTURA ANTERIOR (\d{2})-(\w+)-(\d{4}) (\d+) m3$")
PATTERN_UsedM3 = re.compile(r"^DIFERENCIA DE LECTURAS ([\d,]+) m3$")
PATTERN_ClientNumber = re.compile(r"^Número de cliente: (\d+).*$")

MONTHS = (
    "ENE",
    "FEB",
    "MAR",
    "ABR",
    "MAY",
    "JUN",
    "JUL",
    "AGO",
    "SEP",
    "OCT",
    "NOV",
    "DIC",
)


def extract_date(match: re.Match[str]) -> dt.datetime | None:
    raw_day = int(match.group(1))
    raw_month = match.group(2)
    month_num = MONTHS.index(raw_month) + 1
    raw_year = int(match.group(3))

    return dt.datetime(raw_year, month_num, raw_day)


class SuralisReceipt:
    def __init__(self) -> None:
        self.actual_read: dt.datetime | None = None
        self.previous_read: dt.datetime | None = None
        self.used: float | None = None
        self.client_number: str | None = None

    @classmethod
    def read_text(cls, text: str) -> Self:
        self = cls.__new__(cls)
        self.__init__()

        for line in text.splitlines():
            res_actual_read = PATTERN_ActualRead.match(line)

            if res_actual_read:
                self.actual_read = extract_date(res_actual_read)

            res_previous_read = PATTERN_PreviousRead.match(line)

            if res_previous_read:
                self.previous_read = extract_date(res_previous_read)

            res_used = re.match(PATTERN_UsedM3, line)

            if res_used:
                raw: str = res_used.group(1)
                raw = raw.replace(",", ".")
                self.used = float(raw)

            res_client_number = re.match(PATTERN_ClientNumber, line)

            if res_client_number:
                self.client_number = res_client_number.group(1)

        return self

    @classmethod
    def read_pdf(cls, source: Path, page_index: int = 0) -> Self:
        with pypdf.PdfReader(source) as pdf:
            page = pdf.get_page(page_index)
            text = page.extract_text()
            return cls.read_text(text)

    def as_dict(self) -> dict:
        return {
            "used": self.used,
            "client_number": self.client_number,
            "actual_read": self.actual_read,
            "previous_read": self.previous_read,
        }
