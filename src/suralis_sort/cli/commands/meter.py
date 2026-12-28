"""`meter` command."""

from argparse import ArgumentParser, Namespace

from suralis_sort.cli.console import print
from suralis_sort.cli.parser import command
from suralis_sort.core.db import get_db


def _configure_meter(parser: ArgumentParser) -> None:
    subp_meters = parser.add_subparsers(dest="subcmd")

    p_meters_add = subp_meters.add_parser(
        "add",
        aliases=("a",),
        help="Agrega un medidor",
        description="Agrega un medidor a la base de datos",
    )

    p_meters_add.add_argument("-n", "--number", help="Número de medidor", required=True)

    p_meters_add.add_argument(
        "-c", "--client", help="Número de cliente del medidor", required=True
    )


def cmd_add(number: str, client_number: str) -> int:
    with get_db() as db:
        db.add_meter(number, client_number)

    print(f"Medidor N°{number} asociado al cliente N°{client_number}")
    return 0


@command(
    "meter",
    _configure_meter,
    aliases=("m",),
    help="Gestiona los medidores",
    description="Gestiona los medidores en la base de datos",
)
def main(argparser: ArgumentParser, parsed_args: Namespace) -> int:
    match parsed_args.subcmd:
        case "add" | "a":
            return cmd_add(parsed_args.number, parsed_args.client)

        case _:
            argparser.print_help()
            return 1
