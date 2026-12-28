"""`client` command."""

from argparse import ArgumentParser, Namespace
from collections import Counter
from pathlib import Path

from rich.table import Table

from suralis_sort.cli.console import print
from suralis_sort.cli.parser import command, int_or_str
from suralis_sort.core.client_sheet import import_sheet, write_sheet
from suralis_sort.core.db import Database, get_db
from suralis_sort.core.models import Client, Unit


def _configure_client(parser: ArgumentParser) -> None:
    subp_clients = parser.add_subparsers(dest="subcmd")

    p_add = subp_clients.add_parser(
        "add",
        aliases=("a",),
        help="Agrega un número de cliente",
        description="Agrega un número de cliente a la base de datos.",
    )
    p_add.add_argument("-n", "--number", help="Número de cliente", required=True)
    p_add.add_argument(
        "-u",
        "--unit",
        help="Unidad del número de cliente",
        required=True,
        type=int_or_str,
    )

    subp_clients.add_parser("list", aliases=("l",), help="Muestra los clientes")

    p_update = subp_clients.add_parser(
        "update",
        aliases=("u",),
        help="Modifica un número de cliente",
        description="Cambia el número o la unidad de un cliente.",
    )
    p_update.add_argument("-n", "--number", help="Número actual", required=True)
    p_update.add_argument("-N", "--new-number", help="Número nuevo")
    p_update.add_argument("-u", "--unit", help="Unidad nueva", type=int_or_str)

    p_delete = subp_clients.add_parser(
        "delete",
        aliases=("d",),
        help="Elimina un número de cliente",
        description="Elimina un cliente que no tenga medidores.",
    )
    p_delete.add_argument("-n", "--number", help="Número de cliente", required=True)

    for name, help_ in (
        ("export", "Exporta clientes y medidores a Excel"),
        ("template", "Genera una plantilla de Excel para rellenar"),
    ):
        p_sheet = subp_clients.add_parser(name, help=help_, description=help_)
        p_sheet.add_argument(
            "-o", "--output", help="Archivo .xlsx", required=True, type=Path
        )

    p_import = subp_clients.add_parser(
        "import",
        help="Importa clientes y medidores desde Excel",
        description="Agrega los clientes y medidores que faltan. No borra ni modifica.",
    )
    p_import.add_argument("file", help="Archivo .xlsx", type=Path)


def _find_unit(db: Database, unit_arg: int | str) -> Unit:
    if isinstance(unit_arg, int):
        return db.get_unit_by_id(unit_arg)
    return db.get_unit_by_name(unit_arg)


def cmd_add(number: str, unit_arg: int | str) -> int:
    with get_db() as db:
        unit = _find_unit(db, unit_arg)
        db.add_client(Client(number, unit.id))

    print(f"Cliente N°{number} asociado a la siguiente unidad:")
    print(unit.as_text())
    return 0


def cmd_list() -> int:
    with get_db() as db:
        units = {u.id: u.name for u in db.get_units()}
        clients = list(db.get_clients())
        meters = Counter(m.client_id for m in db.get_meters())

    table = Table("N° cliente", "Unidad", "Medidores")
    for client in clients:
        table.add_row(client.number, units[client.unit_id], str(meters[client.id]))

    print(table)
    print(f"=== Total clientes: {table.row_count}")
    return 0


def cmd_update(
    argparser: ArgumentParser,
    number: str,
    new_number: str | None,
    unit_arg: int | str | None,
) -> int:
    if new_number is None and unit_arg is None:
        argparser.error("indica --new-number o --unit")

    with get_db() as db:
        client = db.get_client_by_number(number)
        if new_number is not None:
            client.number = new_number
        if unit_arg is not None:
            client.unit_id = _find_unit(db, unit_arg).id
        db.update_client(client)

    print(f"Cliente N°{number} actualizado.")
    return 0


def cmd_delete(number: str) -> int:
    with get_db() as db:
        db.delete_client(db.get_client_by_number(number))

    print(f"Cliente N°{number} eliminado.")
    return 0


def cmd_export(output: Path, template: bool) -> int:
    with get_db() as db:
        rows = write_sheet(db, output, template)

    detail = "Plantilla guardada" if template else f"{rows} filas exportadas"
    print(f"{detail} en {output}", markup=False)
    return 0


def cmd_import(file: Path) -> int:
    with get_db() as db:
        report = import_sheet(db, file)

    print(report.as_text(), markup=False)
    return 1 if report.problems else 0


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

        case "list" | "l":
            return cmd_list()

        case "update" | "u":
            return cmd_update(
                argparser,
                parsed_args.number,
                parsed_args.new_number,
                parsed_args.unit,
            )

        case "delete" | "d":
            return cmd_delete(parsed_args.number)

        case "export" | "template":
            return cmd_export(parsed_args.output, parsed_args.subcmd == "template")

        case "import":
            return cmd_import(parsed_args.file)

        case _:
            argparser.print_help()
            return 1
