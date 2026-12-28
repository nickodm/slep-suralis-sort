"""`meter` command."""

from argparse import ArgumentParser, Namespace

from rich.table import Table

from suralis_sort.cli.console import print
from suralis_sort.cli.parser import command
from suralis_sort.core.db import get_db
from suralis_sort.core.models import Meter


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

    subp_meters.add_parser("list", aliases=("l",), help="Muestra los medidores")

    p_update = subp_meters.add_parser(
        "update",
        aliases=("u",),
        help="Modifica un medidor",
        description="Cambia el número o el cliente de un medidor.",
    )
    p_delete = subp_meters.add_parser(
        "delete",
        aliases=("d",),
        help="Elimina un medidor",
        description="Elimina un medidor que no tenga facturas.",
    )
    for p in (p_update, p_delete):
        p.add_argument("-n", "--number", help="Número de medidor", required=True)
        p.add_argument(
            "-c", "--client", help="Número de cliente del medidor", required=True
        )
    p_update.add_argument("-N", "--new-number", help="Número de medidor nuevo")
    p_update.add_argument("-C", "--new-client", help="Número de cliente nuevo")


def cmd_add(number: str, client_number: str) -> int:
    with get_db() as db:
        client = db.get_client_by_number(client_number)
        db.add_meter(Meter(number, client.id))

    print(f"Medidor N°{number} asociado al cliente N°{client_number}")
    return 0


def cmd_list() -> int:
    with get_db() as db:
        units = {u.id: u.name for u in db.get_units()}
        clients = {c.id: c for c in db.get_clients()}
        meters = list(db.get_meters())

    table = Table("N° medidor", "N° cliente", "Unidad")
    for meter in meters:
        client = clients[meter.client_id]
        table.add_row(meter.number, client.number, units[client.unit_id])

    print(table)
    print(f"=== Total medidores: {table.row_count}")
    return 0


def cmd_update(
    argparser: ArgumentParser,
    number: str,
    client_number: str,
    new_number: str | None,
    new_client: str | None,
) -> int:
    if new_number is None and new_client is None:
        argparser.error("indica --new-number o --new-client")

    with get_db() as db:
        meter = db.get_meter(number, db.get_client_by_number(client_number))
        if new_number is not None:
            meter.number = new_number
        if new_client is not None:
            meter.client_id = db.get_client_by_number(new_client).id
        db.update_meter(meter)

    print(f"Medidor N°{number} actualizado.")
    return 0


def cmd_delete(number: str, client_number: str) -> int:
    with get_db() as db:
        client = db.get_client_by_number(client_number)
        db.delete_meter(db.get_meter(number, client))

    print(f"Medidor N°{number} eliminado.")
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

        case "list" | "l":
            return cmd_list()

        case "update" | "u":
            return cmd_update(
                argparser,
                parsed_args.number,
                parsed_args.client,
                parsed_args.new_number,
                parsed_args.new_client,
            )

        case "delete" | "d":
            return cmd_delete(parsed_args.number, parsed_args.client)

        case _:
            argparser.print_help()
            return 1
