"""Excel sheet of client and meter numbers: template, export and import."""

from dataclasses import dataclass, field
from pathlib import Path
from typing import cast

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from suralis_sort.core.db import Database, check_meter_number, check_number
from suralis_sort.core.db.errors import ClientNumberNotFound, MeterNotRegisteredError
from suralis_sort.core.errors import SuralisSortError
from suralis_sort.core.models import Client, Meter

SHEET = "Datos"
HEADERS = ("ID unidad", "Unidad (referencia)", "N° cliente", "N° medidor")

INSTRUCTIONS = (
    f'Rellena solo la hoja "{SHEET}", sin cambiar sus encabezados.',
    "Usa una fila por medidor: si un cliente tiene dos, repite su número.",
    "Si no conoces el medidor, deja la celda vacía.",
    'El ID de cada unidad está en la hoja "Unidades".',
    "El nombre de la unidad es solo de referencia: no se lee al importar.",
    "El N° de cliente va sin el dígito verificador. Usa solo dígitos.",
    "Importar solo agrega lo que falta: no borra ni modifica.",
)


@dataclass
class ImportReport:
    clients: int = 0
    meters: int = 0
    unchanged: int = 0
    problems: list[str] = field(default_factory=list)

    def as_text(self) -> str:
        lines = [
            f"Clientes agregados  : {self.clients}",
            f"Medidores agregados : {self.meters}",
            f"Filas sin cambios   : {self.unchanged}",
            f"Filas con problemas : {len(self.problems)}",
        ]
        return "\n".join(lines + [f"  {p}" for p in self.problems])


def write_sheet(db: Database, path: Path, template: bool = False) -> int:
    """Write the sheet, empty if `template`. Return the number of data rows."""
    units = {u.id: u.name for u in db.get_units()}

    wb = Workbook()
    data = cast(Worksheet, wb.active)
    data.title = SHEET
    data.append(HEADERS)

    rows = 0
    if not template:
        meters: dict[int, list[str]] = {}
        for meter in db.get_meters():
            meters.setdefault(meter.client_id, []).append(meter.number)

        for client in db.get_clients():
            assert client.id is not None  # read from the database
            for number in meters.get(client.id, [None]):
                data.append(
                    (client.unit_id, units[client.unit_id], client.number, number)
                )
                rows += 1

    # Text format, so Excel keeps the numbers as they are typed.
    for row in data.iter_rows(min_row=2, max_row=max(rows + 1, 500), min_col=3):
        for cell in row:
            cell.number_format = "@"

    unit_sheet: Worksheet = wb.create_sheet("Unidades")
    unit_sheet.append(("ID unidad", "Unidad"))
    for unit in sorted(units.items()):
        unit_sheet.append(unit)

    help_sheet: Worksheet = wb.create_sheet("Instrucciones")
    for line in INSTRUCTIONS:
        help_sheet.append((line,))
        help_sheet.cell(help_sheet.max_row, 1).alignment = Alignment(wrap_text=True)
    help_sheet.column_dimensions["A"].width = 80

    for sheet, widths in ((data, (12, 50, 16, 16)), (unit_sheet, (12, 50))):
        sheet.freeze_panes = "A2"
        for i, (cell, width) in enumerate(zip(sheet[1], widths), 1):
            cell.font = Font(bold=True)
            sheet.column_dimensions[get_column_letter(i)].width = width

    try:
        wb.save(path)
    except OSError as e:
        raise SuralisSortError(f"No se pudo escribir el archivo: {e}") from e

    return rows


def _read_rows(path: Path) -> list[tuple[str, ...]]:
    try:
        wb = load_workbook(path, data_only=True)
    except Exception as e:  # openpyxl raises many unrelated types on bad files
        raise SuralisSortError(f"No se pudo leer el archivo Excel: {e}") from e

    if SHEET not in wb.sheetnames:
        raise SuralisSortError(f'El archivo no tiene la hoja "{SHEET}".')

    rows = []
    for values in wb[SHEET].iter_rows(max_col=len(HEADERS), values_only=True):
        cells = []
        for value in values:
            # Excel may hand back a typed number as a float.
            if isinstance(value, float) and value.is_integer():
                value = int(value)
            cells.append("" if value is None else str(value).strip())
        rows.append(tuple(cells))

    if not rows or rows[0] != HEADERS:
        raise SuralisSortError(
            f'La hoja "{SHEET}" debe tener las columnas: {", ".join(HEADERS)}.'
        )

    return rows[1:]


def import_sheet(db: Database, path: Path) -> ImportReport:
    """Add the clients and meters of the sheet that are not registered yet.

    Nothing is modified or deleted. Rows with problems are reported and skipped.
    """
    report = ImportReport()

    for i, (unit_id, _, client_number, meter_number) in enumerate(_read_rows(path), 2):
        if not (unit_id or client_number or meter_number):
            continue

        try:
            _import_row(db, report, unit_id, client_number, meter_number)
        except SuralisSortError as e:
            report.problems.append(f"Fila {i}: {e}")

    return report


def _import_row(
    db: Database,
    report: ImportReport,
    unit_id: str,
    client_number: str,
    meter_number: str,
) -> None:
    # Everything is checked before writing, so a bad row adds nothing.
    unit = db.get_unit_by_id(int(check_number(unit_id)))
    client_number = check_number(client_number)
    if meter_number:
        meter_number = check_meter_number(meter_number)

    added = False

    try:
        client = db.get_client_by_number(client_number)
    except ClientNumberNotFound:
        client = Client(client_number, unit.id)
        db.add_client(client)
        report.clients += 1
        added = True

    if client.unit_id != unit.id:
        other = db.get_unit_by_id(client.unit_id)
        raise SuralisSortError(
            f'el cliente N°{client_number} ya está en la unidad "{other.name}".'
        )

    if meter_number:
        try:
            db.get_meter(meter_number, client)
        except MeterNotRegisteredError:
            assert client.id is not None
            db.add_meter(Meter(meter_number, client.id))
            report.meters += 1
            added = True

    if not added:
        report.unchanged += 1
