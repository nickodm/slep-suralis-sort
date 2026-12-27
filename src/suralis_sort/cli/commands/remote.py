from argparse import ArgumentParser, Namespace

from suralis_sort.cli.console import print
from suralis_sort.cli.parser import command
from suralis_sort.core.remote import GEConnection

PLATFORM_NAME = "Gestiona Energía"


def _configure(parser: ArgumentParser) -> None:
    subp = parser.add_subparsers(dest="subcmd")

    ##### UNIT #####

    p_unit = subp.add_parser(
        "unit",
        help="Gestiona unidades",
        description=f"Gestiona unidades en {PLATFORM_NAME}",
    )

    subp_unit = p_unit.add_subparsers(dest="subcmd2", metavar="subcommand")

    subp_unit.add_parser(
        "list",
        help="Lista las unidades registradas",
        description=f"Lista las unidades registradas en {PLATFORM_NAME}",
    )


def cmd_unit(subcmd2: str) -> int:
    match subcmd2:
        case "list":
            conn = GEConnection()

            count = 0
            for unit in conn.get_units():
                print(unit)
                count += 1

            print(f"Total: {count}")

            return 0

        case _:
            return 1


@command(
    "remote",
    _configure,
    help=f"Gestiona una conexión remota a {PLATFORM_NAME}",
    description=f"Gestiona una conexión remota a la plataforma {PLATFORM_NAME}",
)
def main(argparser: ArgumentParser, parsed_args: Namespace) -> int:
    match parsed_args.subcmd:
        case "unit":
            return cmd_unit(parsed_args.subcmd2)

        case _:
            argparser.print_help()
            return 1
