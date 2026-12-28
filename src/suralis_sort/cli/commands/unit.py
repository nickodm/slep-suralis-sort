"""`unit` command."""

from argparse import ArgumentParser, Namespace
from collections.abc import Iterable

from rich.table import Table

from suralis_sort.cli.console import print
from suralis_sort.cli.parser import command
from suralis_sort.core.db import get_db
from suralis_sort.core.models import Unit


def _configure_unit(parser: ArgumentParser) -> None:
    subp_units = parser.add_subparsers(dest="subcmd")

    subp_units.add_parser("list", aliases=("l",), help="Muestra todas las unidades")


def cmd_list() -> int:
    with get_db() as db:
        units = db.get_units()

    print_units(units)

    return 0


def print_units(units: Iterable[Unit]) -> None:
    table = Table()

    table.add_column("ID")
    table.add_column("Nombre")
    table.add_column("Dirección")

    for unit in units:
        table.add_row(str(unit.id), unit.name, unit.address)

    print(table)
    print(f"=== Total unidades: {table.row_count}")


@command("unit", _configure_unit, aliases=("u",), help="Gestiona las unidades")
def main(argparser: ArgumentParser, parsed_args: Namespace) -> int:
    match parsed_args.subcmd:
        case "list" | "l":
            return cmd_list()

        case _:
            argparser.print_help()
            return 1
