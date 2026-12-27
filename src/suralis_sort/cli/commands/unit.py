"""`unit` command."""

from argparse import ArgumentParser, Namespace

from rich.table import Table

from suralis_sort.cli.console import print
from suralis_sort.cli.parser import command
from suralis_sort.core.db import get_db


def _configure_unit(parser: ArgumentParser) -> None:
    subp_units = parser.add_subparsers(dest="subcmd")

    subp_units.add_parser("list", help="Muestra todas las unidades")


def cmd_list() -> int:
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


@command("unit", _configure_unit, help="Gestiona las unidades")
def main(argparser: ArgumentParser, parsed_args: Namespace) -> int:
    match parsed_args.subcmd:
        case "list":
            return cmd_list()

        case _:
            argparser.print_help()
            return 1
