"""`client` command."""

from argparse import ArgumentParser, Namespace

from suralis_sort.cli.console import print
from suralis_sort.cli.parser import command, int_or_str
from suralis_sort.core.db import get_db


def _configure_client(parser: ArgumentParser) -> None:
    subp_clients = parser.add_subparsers(dest="subcmd")

    p_client_add = subp_clients.add_parser(
        "add",
        aliases=("a",),
        help="Agrega un número de cliente",
        description="Agrega un número de cliente a la base de datos.",
    )

    p_client_add.add_argument("-n", "--number", help="Número de cliente", required=True)

    p_client_add.add_argument(
        "-u",
        "--unit",
        help="Unidad del número de cliente",
        required=True,
        type=int_or_str,
    )


def cmd_add(number: str, unit_arg: int | str) -> int:
    with get_db() as db:
        if isinstance(unit_arg, int):
            unit = db.get_unit_by_id(unit_arg)
        else:
            unit = db.get_unit_by_name(unit_arg)

        db.add_client(number, unit.id)

    print(f"Cliente N°{number} asociado a la siguiente unidad:")
    print(unit.as_text())
    return 0


@command(
    "client",
    _configure_client,
    aliases=("c",),
    help="Gestiona números de cliente",
    description="Gestiona números de cliente",
)
def main(argparser: ArgumentParser, parsed_args: Namespace) -> int:
    match parsed_args.subcmd:
        case "add" | "a":
            return cmd_add(parsed_args.number, parsed_args.unit)

        case _:
            argparser.print_help()
            return 1
