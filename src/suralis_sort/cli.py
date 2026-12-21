from argparse import ArgumentParser
from pathlib import Path

from rich.console import Console
from rich.table import Table

from suralis_sort.core.config import config_file_path
from suralis_sort.core.db import get_db
from suralis_sort.core.errors import SuralisSortError
from suralis_sort.core.parser import read_pdf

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

    p_add.add_argument("--pdf", help="Ruta del archivo PDF", type=Path)

    p_read = subp.add_parser("read", help="Lee una factura e imprime sus datos")

    p_read.add_argument(
        "--raw-dict",
        help="Imprime los datos leídos como un diccionario crudo de Python",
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
            pdf_path = parsed_args.pdf
            receipt = read_pdf(pdf_path)

            if receipt is None:
                eprint("El archivo PDF no es una boleta suralis válida.")
                return 1

            with get_db() as db:
                db.add_receipt(receipt)

            print("Boleta agregada con éxito.")

            return 0

        case "read":
            source = parsed_args.source
            raw_dict = parsed_args.raw_dict

            try:
                source: Path = Path(source)
            except ValueError:
                eprint("Ruta inválida.")
                return 1

            receipt = read_pdf(source)

            if raw_dict:
                print(receipt.as_dict())
                return 0

            print(f"N° de Factura  : {receipt.receipt_number}")
            print(f"N° cliente     : {receipt.client_number}")
            print(f"N° medidor     : {receipt.meter_number}")

            if receipt.previous_read is not None:
                print(f"Lectura previa : {receipt.previous_read.strftime('%d-%m-%Y')}")

            if receipt.actual_read is not None:
                print(f"Lectura actual : {receipt.actual_read.strftime('%d-%m-%Y')}")

            print(f"Consumo        : {receipt.used} m3")
            print(f"Total a pagar  : {receipt.total_account}")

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
