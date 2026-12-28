import datetime as dt
import os
import re
from pathlib import Path
from typing import Generator

import pypdf

from suralis_sort.core.errors import InvalidReceiptError
from suralis_sort.core.models import SuralisReceipt

PATTERN_ActualRead = re.compile(r"LECTURA ACTUAL (\d{2})\-(\w+)\-(\d{4}) (\d+) m3")
PATTERN_PreviousRead = re.compile(r"LECTURA ANTERIOR (\d{2})-(\w+)-(\d{4}) (\d+) m3")
PATTERN_UsedM3 = re.compile(r"DIFERENCIA DE LECTURAS ([\d,]+) m3")
PATTERN_ClientNumber = re.compile(r"Número de cliente: (\d+)-[\dkK]")
PATTERN_ReceiptNumber = re.compile(r"FACTURA ELECTRÓNICA\nN° (\d+)")
PATTERN_MeasurerNumber = re.compile(r"Número de Medidor (\d+)")
PATTERN_TotalAccount = re.compile(r"TOTAL A PAGAR \$([\d.]+)")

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


def read_text(text: str) -> SuralisReceipt | None:
    res_actual_read = PATTERN_ActualRead.search(text)
    res_previous_read = PATTERN_PreviousRead.search(text)
    res_used = PATTERN_UsedM3.search(text)
    res_client_number = PATTERN_ClientNumber.search(text)
    res_receipt_number = PATTERN_ReceiptNumber.search(text)
    res_measurer_number = PATTERN_MeasurerNumber.search(text)
    res_total_account = PATTERN_TotalAccount.search(text)

    results = (
        res_actual_read,
        res_previous_read,
        res_used,
        res_client_number,
        res_receipt_number,
        res_measurer_number,
        res_total_account,
    )

    for result in results:
        if result is None:
            return None

    actual_read = extract_date(res_actual_read)
    previous_read = extract_date(res_previous_read)

    raw: str = res_used.group(1)
    raw = raw.replace(",", ".")
    used = float(raw)

    client_number = res_client_number.group(1)

    receipt_number = res_receipt_number.group(1)

    meter_number = res_measurer_number.group(1).lstrip("0")

    raw = res_total_account.group(1)
    raw = raw.replace(".", "")
    total_account = int(raw)

    return SuralisReceipt(
        actual_read,
        previous_read,
        used,
        client_number,
        receipt_number,
        meter_number,
        total_account,
    )


def read_pdf(source: Path, page_index: int = 0) -> SuralisReceipt:
    with pypdf.PdfReader(source) as pdf:
        page = pdf.get_page(page_index)
        text = page.extract_text()

        result = read_text(text)

        if result is None:
            raise InvalidReceiptError(source)

        result.add_page(page)

    return result


def read_pdf_all(source: Path) -> Generator[SuralisReceipt]:
    with pypdf.PdfReader(source) as pdf:
        for page in pdf.pages:
            text = page.extract_text()
            result = read_text(text)

            if result is not None:
                result.add_page(page)
                yield result


def read_dir_all(directory: Path) -> Generator[SuralisReceipt]:
    for root, dirs, files in os.walk(directory):
        for file in files:
            abspath = Path(root) / file

            if abspath.suffix != ".pdf":
                continue

            yield from read_pdf_all(abspath)
