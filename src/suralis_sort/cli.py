import sqlite3
from argparse import ArgumentParser
from pathlib import Path

from rich.console import Console
from rich.table import Table

from suralis_sort.core.config import config_file_path
from suralis_sort.core.db import get_db
from suralis_sort.core.errors import SuralisSortError, UnitNotFoundError
from suralis_sort.core.parser import read_pdf, read_pdf_all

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

    p_gui = subp.add_parser("gui", help="Abre la interfaz gráfica del programa")
    p_add = subp.add_parser("add", help="Agrega una boleta a la base de datos")

    add_source = p_add.add_mutually_exclusive_group(required=True)
    add_source.add_argument("--pdf", help="Ruta del archivo PDF", type=Path)
    add_source.add_argument(
        "--many", help="Carga varias facturas desde un solo PDF", type=Path
    )

    p_read = subp.add_parser("read", help="Lee una factura e imprime sus datos")

    p_read.add_argument(
        "--raw-dict",
        help="Imprime los datos leídos como un diccionario crudo de Python",
        action="store_true",
    )

    p_read.add_argument(
        "--many",
        help="Carga varias facturas desde un solo PDF",
        action="store_true",
    )

    p_units = subp.add_parser("units", help="Gestiona las unidades")

    subp_units = p_units.add_subparsers(dest="subcmd")

    p_units_list = subp_units.add_parser("list", help="Muestra todas las unidades")

    p_read.add_argument("source", help="Archivo PDF de la factura")

    p_sort = subp.add_parser("sort", help="Ordena y organiza facturas")

    p_config = subp.add_parser("config", help="Configuración del programa")

    p_config.add_argument(
        "--get-path",
        help="Muestra la ruta del archivo de configuración.",
        action="store_true",
    )

    return parser


def main() -> int:
    argparser = get_argparser()
    parsed_args = argparser.parse_args()

    match parsed_args.cmd:
        case "add":
            if parsed_args.many:
                receipts = read_pdf_all(parsed_args.many)
            else:
                receipts = [read_pdf(parsed_args.pdf)]

            if not receipts:
                eprint("El archivo PDF no contiene boletas suralis válidas.")
                return 1

            added = 0

            with get_db() as db:
                for receipt in receipts:
                    try:
                        db.add_receipt(receipt)
                    except UnitNotFoundError as e:
                        eprint(f"Boleta {receipt.receipt_number}: {e}")
                    except sqlite3.IntegrityError:
                        eprint(f"Boleta {receipt.receipt_number}: ya está registrada.")
                    else:
                        added += 1

            print(f"Boletas agregadas: {added} de {len(receipts)}")

            return 0 if added == len(receipts) else 1

        case "read":
            source = parsed_args.source
            raw_dict = parsed_args.raw_dict
            many = parsed_args.many

            try:
                source: Path = Path(source)
            except ValueError:
                eprint("Ruta inválida.")
                return 1

            if many:
                receipts = read_pdf_all(source)
            else:
                receipts = [read_pdf(source)]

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

        case "units":
            match parsed_args.subcmd:
                case "list":
                    with get_db() as db:
                        units = db.get_units()

                    table = Table()

                    table.add_column("ID")
                    table.add_column("Nombre")
                    table.add_column("Dirección")

                    for unit in units:
                        table.add_row(str(unit.id), unit.name, unit.address)

                    print(table)
                    print(f"=== Total unidades: {len(units)}")

                    return 0

                case _:
                    argparser.print_help()
                    return 1

        case "config":
            get_path = parsed_args.get_path

            if get_path:
                print(config_file_path)
                return 0

            eprint("Comando no implementado aún.")
            return 1

        case _:
            argparser.print_help()
            return 1

    return 0


def run() -> int:
    try:
        return main()
    except SuralisSortError as e:
        eprint(f"Error: {e}")
        return 1
    except Exception:
        econsole.print_exception()
        return 1
