from argparse import ArgumentParser
from pathlib import Path

from rich.console import Console

from suralis_sort.core.config import config_file_path, get_config
from suralis_sort.core.parser import SuralisReceipt

console = Console()
print = console.print

econsole = Console(stderr=True)
eprint = econsole.print


def get_argparser() -> ArgumentParser:
    parser = ArgumentParser(
        prog="suralis-sort", description="Analiza y organiza facturas de Suralis"
    )

    from suralis_sort import VERSION

    parser.add_argument("-V", "--version", action="version", version=VERSION)

    subp = parser.add_subparsers(dest="cmd")

    p_gui = subp.add_parser("gui", help="Abre la interfaz gráfica del programa")
    p_read = subp.add_parser("read", help="Lee una factura e imprime sus datos")

    p_read.add_argument(
        "--raw-dict",
        help="Imprime los datos leídos como un diccionario crudo de Python",
        action="store_true",
    )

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
    parsed_args = get_argparser().parse_args()
    config = get_config()

    match parsed_args.cmd:
        case "read":
            source = parsed_args.source
            raw_dict = parsed_args.raw_dict

            try:
                source: Path = Path(source)
            except ValueError:
                eprint("Ruta inválida.")
                return 1

            receipt = SuralisReceipt.read_pdf(source)

            if raw_dict:
                print(receipt.as_dict())
                return 0

            print(f"N° de Factura  : {receipt.receipt_number}")
            print(f"N° cliente     : {receipt.client_number}")
            print(f"N° medidor     : {receipt.measurer_number}")

            if receipt.previous_read is not None:
                print(f"Lectura previa : {receipt.previous_read.strftime('%d-%m-%Y')}")

            if receipt.actual_read is not None:
                print(f"Lectura actual : {receipt.actual_read.strftime('%d-%m-%Y')}")

            print(f"Consumo        : {receipt.used} m3")
            print(f"Total a pagar  : {receipt.total_account}")

            return 0

        case "config":
            get_path = parsed_args.get_path

            if get_path:
                print(config_file_path)
                return 0

            eprint("Comando no implementado aún.")
            return 1

        case other:
            eprint(f"Unrecognized command: {other}")
            return 1

    return 0
