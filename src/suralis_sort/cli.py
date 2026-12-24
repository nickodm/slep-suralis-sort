import locale
import zipfile
from argparse import ArgumentParser, Namespace
from pathlib import Path
from typing import Generator

from rich.console import Console
from rich.prompt import Prompt
from rich.table import Table

from suralis_sort.core import saves
from suralis_sort.core.config import config_file_path, get_config
from suralis_sort.core.db import get_db
from suralis_sort.core.errors import (
    ConfigError,
    ReceiptOutOfRangeError,
    RepeatedReceiptError,
    SuralisSortError,
    UnitNotFoundError,
)
from suralis_sort.core.parser import read_dir_all, read_pdf_all

console = Console()
print = console.print

econsole = Console(stderr=True, style="red")
eprint = econsole.print


def get_argparser() -> ArgumentParser:
    parser = ArgumentParser(
        prog="suralis-sort", description="Analiza y organiza facturas de Suralis"
    )

    from suralis_sort import VERSION

    parser.add_argument("-V", "--version", action="version", version=VERSION)

    subp = parser.add_subparsers(dest="cmd")

    ############
    # RECEIPTS
    ############

    p_receipt = subp.add_parser("receipt", help="Gestiona facturas de agua")

    subp_receipt = p_receipt.add_subparsers(dest="subcmd")

    p_receipt_add = subp_receipt.add_parser(
        "add", help="Agrega una boleta a la base de datos"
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

    p_receipt_read = subp_receipt.add_parser(
        "read", help="Lee una factura e imprime sus datos"
    )

    p_receipt_read.add_argument(
        "--raw-dict",
        help="Imprime los datos leídos como un diccionario crudo de Python",
        action="store_true",
    )
    p_receipt_read.add_argument("source", help="Archivo PDF de la factura")

    p_receipt_list = subp_receipt.add_parser(
        "list", help="Lista todas las facturas en la base de datos"
    )

    def int_or_str(val) -> int | str:
        try:
            return int(val)
        except ValueError:
            return val

    p_receipt_list.add_argument(
        "-u",
        "--unit",
        help="ID o nombre de la unidad para filtrar el listado",
        type=int_or_str,
    )

    p_summary = subp_receipt.add_parser(
        "summary",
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

    p_receipt_drop = subp_receipt.add_parser(
        "drop",
        help="Elimina TODAS las facturas de la base de datos.",
        description="Elimina TODAS las facturas de la base de datos. NO SE PUEDE DESHACER!",
    )

    #########
    # UNITS
    #########

    p_units = subp.add_parser("unit", help="Gestiona las unidades")

    subp_units = p_units.add_subparsers(dest="subcmd")

    p_units_list = subp_units.add_parser("list", help="Muestra todas las unidades")

    ##################
    # CLIENT NUMBERS
    ##################

    p_client_numbers = subp.add_parser(
        "client-number",
        help="Gestiona números de cliente",
        description="Gestiona números de cliente",
    )

    subp_client_numbers = p_client_numbers.add_subparsers(dest="subcmd")

    p_cn_add = subp_client_numbers.add_parser(
        "add",
        help="Agrega un número de cliente",
        description="Agrega un número de cliente a la base de datos.",
    )

    p_cn_add.add_argument("-n", "--number", help="Número de cliente", required=True)

    p_cn_add.add_argument(
        "-u",
        "--unit",
        help="Unidad del número de cliente",
        required=True,
        type=int_or_str,
    )

    ##########
    # METERS
    ##########

    p_meters = subp.add_parser(
        "meter",
        help="Gestiona los medidores",
        description="Gestiona los medidores en la base de datos",
    )

    subp_meters = p_meters.add_subparsers(dest="subcmd")

    p_meters_add = subp_meters.add_parser(
        "add",
        help="Agrega un medidor",
        description="Agrega un medidor a la base de datos",
    )

    p_meters_add.add_argument("-n", "--number", help="Número de medidor", required=True)

    p_meters_add.add_argument(
        "-c", "--client", help="Número de cliente del medidor", required=True
    )

    ##########
    # EXPORT
    ##########

    p_export = subp.add_parser(
        "export",
        help="Exporta la base de datos y las boletas",
        description="Exporta la base de datos y las boletas guardadas a un "
        "archivo ZIP.",
    )

    p_export.add_argument(
        "-o",
        "--output",
        help="Ruta del archivo ZIP de salida, o carpeta donde crearlo "
        "(por defecto, la carpeta actual)",
        type=Path,
        metavar="PATH",
    )

    ##########
    # IMPORT
    ##########

    p_import = subp.add_parser(
        "import",
        help="Importa la base de datos y las boletas desde un ZIP",
        description="Importa un ZIP creado con 'export'. REEMPLAZA la base de "
        "datos actual y agrega las boletas guardadas, sobrescribiendo las "
        "que tengan el mismo nombre.",
    )

    p_import.add_argument("source", help="Archivo ZIP creado con 'export'", type=Path)

    p_import.add_argument(
        "-y",
        "--yes",
        help="No pide confirmación antes de reemplazar la base de datos",
        action="store_true",
    )

    ##########
    # CONFIG
    ##########

    p_config = subp.add_parser("config", help="Configuración del programa")
    subp_config = p_config.add_subparsers(dest="subcmd")

    subp_config.add_parser(
        "write-defaults",
        help="Escribe el archivo de ajustes con los valores predeterminados",
        description="Escribe el archivo de ajustes con los valores predeterminados",
    )

    subp_config.add_parser(
        "get-path",
        help="Muestra la ruta absoluta del archivo de configuración.",
        description="Muestra la ruta absoluta del archivo de configuración.",
    )

    subp_config.add_parser(
        "drop",
        help="Elimina el archivo de configuración",
        description="Elimina el archivo de configuración",
    )

    return parser

def cmd_receipts(argparser: ArgumentParser, parsed_args: Namespace) -> int:
    match parsed_args.subcmd:
        case "add":
            pdf_path: Path | None = parsed_args.pdf_path
            dir_path: Path | None = parsed_args.dir_path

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

            with get_db() as db:
                for receipt in receipts:
                    all += 1
                    try:
                        db.add_receipt(receipt)
                        unit = db.get_receipt_unit(receipt)

                        if unit is None:
                            raise UnitNotFoundError
                    except UnitNotFoundError as e:
                        eprint(f"Boleta {receipt.receipt_number}: {e}")
                        no_unit += 1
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
[bold blue ]Total          : {all}[/]""")

            return 0 if added == all else 1

        case "read":
            source = parsed_args.source
            raw_dict = parsed_args.raw_dict

            try:
                source: Path = Path(source)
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

        case "list":
            try:
                locale.setlocale(locale.LC_ALL, "es_CL.UTF-8")
            except locale.Error:
                pass

            with get_db() as db:
                unit_arg: int | str | None = parsed_args.unit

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

        case "summary":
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

            output: Path | None = parsed_args.output

            if output is not None:
                if output.suffix.lower() != ".xlsx":
                    output = output.with_name(output.name + ".xlsx")
                if output.is_dir():
                    eprint("La ruta de salida es un directorio.")
                    return 1

                from openpyxl import Workbook

                wb = Workbook()
                ws = wb.active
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
                for column in ws.columns:
                    ws.column_dimensions[column[0].column_letter].width = (
                        max(len(str(c.value or "")) for c in column) + 2
                    )
                try:
                    wb.save(output)
                except OSError as e:
                    eprint(f"No se pudo escribir el archivo: {e}")
                    return 1
                print(f"Resumen exportado a {output}")

            return 0

        case "period":
            try:
                locale.setlocale(locale.LC_ALL, "es_CL.UTF-8")
            except locale.Error:
                pass

            output: Path | None = parsed_args.output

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
                for row in db.get_receipts_by_period(parsed_args.unit):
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

                wb = Workbook()
                ws = wb.active
                ws.title = "Resumen por período"
                ws.append(headers)
                for xlsx_row in xlsx_rows:
                    ws.append(xlsx_row)

                for cell in ws["C"][1:] + ws["D"][1:]:
                    cell.number_format = "DD-MM-YYYY"

                for column in ws.columns:
                    ws.column_dimensions[column[0].column_letter].width = (
                        max(len(str(c.value or "")) for c in column) + 2
                    )

                try:
                    wb.save(output)
                except OSError as e:
                    eprint(f"No se pudo escribir el archivo: {e}")
                    return 1
                print(f"Resumen exportado a {output}")

            return 0

        case "drop":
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
                row_count = db.delete_all_receipts()
                file_count = saves.clear()

            print(
                f"Se han eliminado {row_count} facturas de la base de datos, y {file_count} de los PDF guardados."
            )

            return 0

        case _:
            argparser.print_help()
            return 1

    return 0


def cmd_units(argparser: ArgumentParser, parsed_args: Namespace) -> int:
    match parsed_args.subcmd:
        case "list":
            with get_db() as db:
                units = db.get_units()

            table = Table()

            table.add_column("ID")
            table.add_column("Nombre")
            table.add_column("Dirección")

            counter = 0
            for unit in units:
                table.add_row(str(unit.id), unit.name, unit.address)
                counter += 1

            print(table)
            print(f"=== Total unidades: {counter}")

            return 0

        case _:
            argparser.print_help()
            return 1
    return 0

def cmd_client_numbers(argparser: ArgumentParser, parsed_args: Namespace) -> int:
    match parsed_args.subcmd:
        case "add":
            number: str = parsed_args.number
            unit_arg: str | int = parsed_args.unit

            with get_db() as db:
                if isinstance(unit_arg, int):
                    unit = db.get_unit_by_id(unit_arg)
                else:
                    unit = db.get_unit_by_name(unit_arg)

                db.add_client_number(number, unit.id)

            print(f"Cliente N°{number} asociado a la siguiente unidad:")
            print(unit.as_text())
            return 0

        case _:
            argparser.print_help()
            return 1
    return 0


def cmd_meters(argparser: ArgumentParser, parsed_args: Namespace) -> int:
    match parsed_args.subcmd:
        case "add":
            number: str = parsed_args.number
            client_number: str = parsed_args.client

            with get_db() as db:
                db.add_meter_number(number, client_number)

            print(f"Medidor N°{number} asociado al cliente N°{client_number}")
            return 0

        case _:
            argparser.print_help()
            return 1
    return 0


def cmd_export(argparser: ArgumentParser, parsed_args: Namespace) -> int:
    output: Path | None = parsed_args.output

    if output is None:
        output = Path.cwd()

    if output.is_dir():
        output = output / "suralis-sort-export.zip"
    elif output.suffix.lower() != ".zip":
        output = output.with_name(output.name + ".zip")

    conf = get_config()

    if not conf.db_path.exists() and not conf.saves_dir.exists():
        eprint("No hay nada que exportar: no existe la base de datos ni boletas.")
        return 1

    pdf_count = 0

    try:
        with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as zf:
            if conf.db_path.exists():
                zf.write(conf.db_path, "database.sqlite3")

            if conf.saves_dir.exists():
                for file in sorted(conf.saves_dir.rglob("*")):
                    if file.is_file():
                        zf.write(file, Path("saves") / file.relative_to(conf.saves_dir))
                        pdf_count += 1
    except OSError as e:
        eprint(f"No se pudo escribir el archivo: {e}")
        return 1

    print(f"Exportados la base de datos y {pdf_count} archivos de boletas a {output}")
    return 0


def cmd_import(argparser: ArgumentParser, parsed_args: Namespace) -> int:
    source: Path = parsed_args.source

    if not source.is_file():
        eprint("El archivo especificado no existe.")
        return 1

    conf = get_config()

    try:
        zf = zipfile.ZipFile(source)
    except zipfile.BadZipFile:
        eprint("El archivo no es un ZIP válido.")
        return 1

    with zf:
        names = zf.namelist()

        if "database.sqlite3" not in names:
            eprint("El ZIP no contiene una base de datos (database.sqlite3).")
            return 1

        saves_root = conf.saves_dir.resolve()
        pdfs: list[tuple[zipfile.ZipInfo, Path]] = []

        for info in zf.infolist():
            if info.is_dir() or not info.filename.startswith("saves/"):
                continue

            dest = (conf.saves_dir / info.filename.removeprefix("saves/")).resolve()

            if not dest.is_relative_to(saves_root):
                eprint(f"Ruta insegura en el ZIP: {info.filename}")
                return 1

            pdfs.append((info, dest))

        if conf.db_path.exists() and not parsed_args.yes:
            confirm = (
                Prompt().ask(
                    "Esto REEMPLAZARÁ la base de datos actual. ¿Continuar?",
                    choices=["y", "n"],
                )
                == "y"
            )

            if not confirm:
                print("No se han aplicado cambios.")
                return 0

        conf.db_path.parent.mkdir(parents=True, exist_ok=True)
        conf.db_path.write_bytes(zf.read("database.sqlite3"))

        for info, dest in pdfs:
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(zf.read(info))

    print(f"Importados la base de datos y {len(pdfs)} archivos de boletas.")
    return 0


def cmd_config(argparser: ArgumentParser, parsed_args: Namespace) -> int:
    match parsed_args.subcmd:
        case "write-defaults":
            conf = get_config(read=False)
            conf.write()
            print("Se ha escrito el archivo de configuración predeterminado.")
            return 0

        case "get-path":
            print(config_file_path)
            return 0

        case "drop":
            config_file_path.unlink(missing_ok=True)
            print("Se ha eliminado el archivo de configuración.")
            return 0

        case _:
            argparser.print_help()
            return 1


def main() -> int:
    argparser = get_argparser()
    parsed_args = argparser.parse_args()

    match parsed_args.cmd:
        case "receipt":
            return cmd_receipts(argparser, parsed_args)

        case "unit":
            return cmd_units(argparser, parsed_args)

        case "client-number":
            return cmd_client_numbers(argparser, parsed_args)

        case "meter":
            return cmd_meters(argparser, parsed_args)

        case "export":
            return cmd_export(argparser, parsed_args)

        case "import":
            return cmd_import(argparser, parsed_args)

        case "config":
            return cmd_config(argparser, parsed_args)

        case _:
            argparser.print_help()
            return 1

    return 0


def run() -> int:
    try:
        return main()
    except ConfigError as e:
        eprint(f"Error en el archivo de configuración: {e}")
        return 1
    except SuralisSortError as e:
        eprint(f"Error: {e}")
        return 1
    except Exception:
        econsole.print_exception()
        return 1
