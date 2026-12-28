"""`receipt` command."""

import locale
from argparse import ArgumentParser, Namespace
from pathlib import Path
from typing import cast

from rich.prompt import Prompt
from rich.table import Table

from suralis_sort.cli.console import eprint, print
from suralis_sort.cli.parser import command, int_or_str
from suralis_sort.core import saves
from suralis_sort.core.db import get_db
from suralis_sort.core.db.errors import *
from suralis_sort.core.errors import (
    SuralisSortError,
)
from suralis_sort.core.models import Meter
from suralis_sort.core.parser import read_dir_all, read_pdf_all


def _configure_receipt(parser: ArgumentParser) -> None:
    subp_receipt = parser.add_subparsers(dest="subcmd")

    p_receipt_add = subp_receipt.add_parser(
        "add", aliases=("a",), help="Agrega una boleta a la base de datos"
    )

    p_receipt_add_source = p_receipt_add.add_mutually_exclusive_group(required=True)

    p_receipt_add_source.add_argument(
        "-p",
        "--pdf",
        help="Ruta del archivo PDF con la o las facturas",
        type=Path,
        metavar="PATH",
        dest="pdf_path",
    )

    p_receipt_add_source.add_argument(
        "-d",
        "--directory",
        help="Ruta de la carpeta en la que se buscarán facturas.",
        type=Path,
        metavar="PATH",
        dest="dir_path",
    )

    p_receipt_add.add_argument(
        "-m",
        "--add-meters",
        help="Agrega automáticamente los medidores no registrados",
        action="store_true",
    )

    p_receipt_read = subp_receipt.add_parser(
        "read", aliases=("r",), help="Lee una factura e imprime sus datos"
    )

    p_receipt_read.add_argument(
        "--raw-dict",
        help="Imprime los datos leídos como un diccionario crudo de Python",
        action="store_true",
    )
    p_receipt_read.add_argument("source", help="Archivo PDF de la factura")

    p_receipt_list = subp_receipt.add_parser(
        "list", aliases=("l",), help="Lista todas las facturas en la base de datos"
    )

    p_receipt_list.add_argument(
        "-u",
        "--unit",
        help="ID o nombre de la unidad para filtrar el listado",
        type=int_or_str,
    )

    p_summary = subp_receipt.add_parser(
        "summary",
        aliases=("s",),
        help="Resume las facturas registradas",
        description="Genera un resumen de las facturas registradas",
    )

    p_summary.add_argument(
        "-o",
        "--output",
        help="Exporta el resumen a un archivo Excel (.xlsx) en esta ruta",
        type=Path,
        metavar="PATH",
    )

    p_period = subp_receipt.add_parser(
        "period",
        aliases=("p",),
        help="Resume las facturas por unidad y período",
        description="Suma las facturas de cada unidad que comparten el mismo "
        "período (lectura anterior y actual), sin importar el N° de cliente.",
    )

    p_period.add_argument(
        "-u",
        "--unit",
        help="ID o nombre de la unidad para filtrar el resumen",
        type=int_or_str,
    )

    p_period.add_argument(
        "-o",
        "--output",
        help="Exporta el resumen a un archivo Excel (.xlsx) en esta ruta",
        type=Path,
        metavar="PATH",
    )

    subp_receipt.add_parser(
        "drop",
        help="Elimina TODAS las facturas de la base de datos.",
        description="Elimina TODAS las facturas de la base de datos. NO SE PUEDE DESHACER!",
    )


def cmd_add(pdf_path: Path | None, dir_path: Path | None, add_meters: bool) -> int:
    if dir_path is not None and not dir_path.is_dir():
        eprint("La ruta especificada no es un directorio.")
        return 1

    if dir_path is not None:
        receipts = read_dir_all(dir_path)
    elif pdf_path is not None:
        receipts = read_pdf_all(pdf_path)
    else:
        # TODO: Manual writing
        eprint("Debes especificar una fuente para leer los datos.")
        return 1

    added = 0
    all = 0
    out_of_range = 0
    repeated = 0
    no_unit = 0
    no_meter = 0
    meters_added = 0

    with get_db() as db:
        for receipt in receipts:
            all += 1
            try:
                try:
                    db.add_receipt(receipt)
                except MeterNotFoundError:
                    if not add_meters:
                        raise

                    client = db.get_client_by_number(receipt.client_number)
                    assert client.id is not None
                    meter = Meter(receipt.meter_number, client.id)
                    db.add_meter(meter)
                    db.add_receipt(receipt)
                    meters_added += 1
                    print(
                        f"Medidor N°{meter.number} asociado al cliente "
                        f"N°{client.number}."
                    )

                unit = db.get_receipt_unit(receipt)

                if unit is None:
                    raise UnitNotFoundError
            except UnitNotFoundError as e:
                eprint(f"Boleta {receipt.receipt_number}: {e}")
                no_unit += 1
                continue
            except MeterNotFoundError as e:
                eprint(e)
                no_meter += 1
                continue
            except RepeatedReceiptError as e:
                repeated += 1
                eprint(e)
                continue
            except ReceiptOutOfRangeError as e:
                out_of_range += 1
                eprint(e)
                continue
            except SuralisSortError as e:
                eprint(e)
                continue

            saves.save_receipt(receipt, unit)

            print(f"Boleta N°{receipt.receipt_number} de {unit.name} guardada.")

            added += 1

    print(f"""\
======= RESUMEN =======
[bold green]Agregadas      : {added}[/]
[bold red  ]Repetidas      : {repeated}[/]
[bold red  ]Fuera de rango : {out_of_range}[/]
[bold red  ]Sin unidad     : {no_unit}[/]
[bold red  ]Sin medidor    : {no_meter}[/]
[bold blue ]Total          : {all}[/]""")

    if add_meters:
        print(f"Medidores agregados: {meters_added}")

    return 0 if added == all else 1


def cmd_read(raw_source: str | Path, raw_dict: bool) -> int:
    try:
        source: Path = Path(raw_source)
    except ValueError:
        eprint("Ruta inválida.")
        return 1

    receipts = read_pdf_all(source)

    db = get_db()
    for i, receipt in enumerate(receipts, 1):
        unit = db.get_receipt_unit(receipt)

        print(f"==[{i:>2}]=====================")
        if raw_dict:
            print(receipt.as_dict())
        else:
            print(receipt.as_text())

            if unit is not None:
                print(f'Esta boleta pertenece a la unidad "{unit.name}".')

    return 0


def cmd_list(unit_arg: int | str | None = None) -> int:
    try:
        locale.setlocale(locale.LC_ALL, "es_CL.UTF-8")
    except locale.Error:
        pass

    with get_db() as db:
        table = Table()

        table.add_column("N° Factura")
        table.add_column("N° Cliente")
        table.add_column("Lectura Anterior")
        table.add_column("Lectura Actual")
        table.add_column("Consumo (m3)")
        table.add_column("Total a Pagar")

        receipts = db.get_receipts(unit_arg)

        counter = 0
        for receipt in receipts:
            table.add_row(
                receipt.receipt_number,
                receipt.client_number,
                receipt.previous_read.strftime("%d-%m-%Y"),
                receipt.actual_read.strftime("%d-%m-%Y"),
                f"{receipt.used:n}",
                f"{receipt.total_account:n}",
            )
            counter += 1

        print(table)
        print(f"=== Total de facturas registradas: {counter}")

    return 0


def cmd_summary(output: Path | None = None) -> int:
    try:
        locale.setlocale(locale.LC_ALL, "es_CL.UTF-8")
    except locale.Error:
        pass

    table = Table()

    table.add_column("ID Unidad")
    table.add_column("Nombre Unidad")
    table.add_column("Dirección Unidad")
    table.add_column("Cantidad Facturas")
    table.add_column("Consumo Total (m3)")

    if output is not None:
        if output.suffix.lower() != ".xlsx":
            output = output.with_name(output.name + ".xlsx")
        if output.is_dir():
            eprint("La ruta de salida es un directorio.")
            return 1

        from openpyxl import Workbook
        from openpyxl.utils import get_column_letter
        from openpyxl.worksheet.worksheet import Worksheet

        wb = Workbook()
        ws = cast(Worksheet, wb.active)
        ws.title = "Resumen"
        ws.append([col.header for col in table.columns])

    with get_db() as db:
        summary = db.get_receipt_count_by_unit()

        for row in summary:
            unit = row.unit
            table.add_row(
                str(unit.id),
                unit.name,
                unit.address,
                f"{row.count:n}",
                f"{row.used:n}",
            )
            if output is not None:
                ws.append([unit.id, unit.name, unit.address, row.count, row.used])

    print(table)

    if output is not None:
        for i, column in enumerate(ws.columns, 1):
            ws.column_dimensions[get_column_letter(i)].width = (
                max(len(str(c.value or "")) for c in column) + 2
            )
        try:
            wb.save(output)
        except OSError as e:
            eprint(f"No se pudo escribir el archivo: {e}")
            return 1
        print(f"Resumen exportado a {output}")

    return 0


def cmd_period(unit_arg: int | str | None = None, output: Path | None = None) -> int:
    try:
        locale.setlocale(locale.LC_ALL, "es_CL.UTF-8")
    except locale.Error:
        pass

    if output is not None:
        if output.suffix.lower() != ".xlsx":
            output = output.with_name(output.name + ".xlsx")
        if output.is_dir():
            eprint("La ruta de salida es un directorio.")
            return 1

    headers = [
        "ID Unidad",
        "Nombre Unidad",
        "Lectura Anterior",
        "Lectura Actual",
        "Cantidad Facturas",
        "Consumo Total (m3)",
        "Total a Pagar",
    ]

    table = Table()
    for header in headers:
        table.add_column(header)

    xlsx_rows = []

    with get_db() as db:
        for row in db.get_receipts_by_period(unit_arg):
            table.add_row(
                str(row.unit.id),
                row.unit.name,
                row.previous_read.strftime("%d-%m-%Y"),
                row.actual_read.strftime("%d-%m-%Y"),
                f"{row.count:n}",
                f"{row.used:n}",
                f"{row.total_account:n}",
            )
            xlsx_rows.append(
                [
                    row.unit.id,
                    row.unit.name,
                    row.previous_read.date(),
                    row.actual_read.date(),
                    row.count,
                    row.used,
                    row.total_account,
                ]
            )

    print(table)

    if output is not None:
        from openpyxl import Workbook
        from openpyxl.utils import get_column_letter
        from openpyxl.worksheet.worksheet import Worksheet

        wb = Workbook()
        ws = cast(Worksheet, wb.active)
        ws.title = "Resumen por período"
        ws.append(headers)
        for xlsx_row in xlsx_rows:
            ws.append(xlsx_row)

        for cell in ws["C"][1:] + ws["D"][1:]:
            cell.number_format = "DD-MM-YYYY"

        for i, column in enumerate(ws.columns, 1):
            ws.column_dimensions[get_column_letter(i)].width = (
                max(len(str(c.value or "")) for c in column) + 2
            )

        try:
            wb.save(output)
        except OSError as e:
            eprint(f"No se pudo escribir el archivo: {e}")
            return 1
        print(f"Resumen exportado a {output}")

    return 0


def cmd_drop() -> int:
    prompt = Prompt()
    confirm: bool = (
        prompt.ask(
            "¿Estás seguro/a de que quieres ELIMINAR TODAS LAS FACTURAS?",
            choices=["y", "n"],
        )
        == "y"
    )

    if not confirm:
        print("No se han aplicado cambios.")
        return 0

    with get_db() as db:
        row_count = db.delete_receipts_all()
        file_count = saves.clear()

    print(
        f"Se han eliminado {row_count} facturas de la base de datos, y {file_count} de los PDF guardados."
    )

    return 0


@command(
    "receipt", _configure_receipt, aliases=("r",), help="Gestiona facturas de agua"
)
def main(argparser: ArgumentParser, parsed_args: Namespace) -> int:
    match parsed_args.subcmd:
        case "add" | "a":
            add_meters: bool = parsed_args.add_meters
            pdf_path: Path | None = parsed_args.pdf_path
            dir_path: Path | None = parsed_args.dir_path
            return cmd_add(pdf_path, dir_path, add_meters)

        case "read" | "r":
            source = parsed_args.source
            raw_dict = parsed_args.raw_dict
            return cmd_read(source, raw_dict)

        case "list" | "l":
            unit_arg = parsed_args.unit
            return cmd_list(unit_arg)

        case "summary" | "s":
            return cmd_summary(parsed_args.output)

        case "period" | "p":
            return cmd_period(parsed_args.unit, parsed_args.output)

        case "drop":
            return cmd_drop()

        case _:
            argparser.print_help()
            return 1
