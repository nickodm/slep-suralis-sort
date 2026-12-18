from argparse import ArgumentParser
from pathlib import Path

from rich.console import Console

from suralis_sort.parser import SuralisReceipt

VERSION = "0.1.0"

console = Console()
print = console.print

econsole = Console(stderr=True)
eprint = econsole.print


def get_argparser() -> ArgumentParser:
    parser = ArgumentParser(
        prog="suralis-sort", description="Analiza y organiza facturas de Suralis"
    )

    parser.add_argument("-V", "--version", action="version", version=VERSION)

    subp = parser.add_subparsers(dest="cmd")

    p_gui = subp.add_parser("gui", help="Abre la interfaz gráfica del programa")
    p_read = subp.add_parser("read", help="Lee una factura e imprime sus datos")

    p_read.add_argument("source", help="Archivo PDF de la factura")

    return parser


def main() -> int:
    parsed_args = get_argparser().parse_args()

    match parsed_args.cmd:
        case "read":
            source = parsed_args.source

            try:
                source: Path = Path(source)
            except ValueError:
                eprint("Ruta inválida.")
                return 1

            receipt = SuralisReceipt.read_pdf(source)

            print(f"N° cliente     : {receipt.client_number}")

            if receipt.previous_read is not None:
                print(f"Lectura previa : {receipt.previous_read.strftime('%d-%m-%Y')}")

            if receipt.actual_read is not None:
                print(f"Lectura actual : {receipt.actual_read.strftime('%d-%m-%Y')}")

            print(f"Consumo        : {receipt.used} m3")

            return 0

        case other:
            eprint(f"Unrecognized command: {other}")
            return 1

    return 0
