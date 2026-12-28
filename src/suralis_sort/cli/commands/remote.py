from argparse import ArgumentParser, Namespace
from datetime import date
from getpass import getpass

from rich.prompt import Prompt

from suralis_sort.cli.commands.unit import print_units
from suralis_sort.cli.console import eprint, print
from suralis_sort.cli.parser import command, int_or_str
from suralis_sort.core.db import get_db
from suralis_sort.core.remote import (
    GEConnection,
    PROTECTED_YEARS,
    check_receipts,
    is_protected,
    pending_consumptions,
    push_all,
    pull_units,
)

PLATFORM_NAME = "Gestiona Energía"


def _configure(parser: ArgumentParser) -> None:
    subp = parser.add_subparsers(dest="subcmd")

    ##### LOGIN #####

    p_login = subp.add_parser(
        "login", help="Inicia sesión", description=f"Inicia sesión en {PLATFORM_NAME}"
    )

    p_login.add_argument("email", help="Correo electrónico para iniciar sesión")

    ##### LOGOUT #####

    subp.add_parser(
        "logout", help="Cierra sesión", description=f"Cierra sesión en {PLATFORM_NAME}"
    )

    ##### STATUS #####

    subp.add_parser(
        "status",
        aliases=("s",),
        help="Muestra el estado de la conexión",
        description=f"Muestra el estado de la conexión con {PLATFORM_NAME}",
    )

    ##### UNIT #####

    p_unit = subp.add_parser(
        "unit",
        aliases=("u",),
        help="Gestiona unidades",
        description=f"Gestiona unidades en {PLATFORM_NAME}",
    )

    subp_unit = p_unit.add_subparsers(dest="subcmd2", metavar="subcommand")

    subp_unit.add_parser(
        "pull",
        aliases=("p",),
        help="Carga las unidades registradas a la base de datos",
        description=f"Carga las unidades registradas en {PLATFORM_NAME} a la base de datos",
    )

    subp_unit.add_parser(
        "list",
        aliases=("l",),
        help="Lista las unidades registradas",
        description=f"Lista las unidades registradas en {PLATFORM_NAME}",
    )

    ##### CONSUMPTION #####

    p_c = subp.add_parser(
        "consumptions",
        aliases=("c",),
        help="Gestiona los consumos de agua",
        description=f"Gestiona los consumos de agua en {PLATFORM_NAME}",
    )

    subp_c = p_c.add_subparsers(dest="subcmd2")

    ## PUSH ##

    p_c_push = subp_c.add_parser(
        "push",
        aliases=("p",),
        help="Sube los consumos pendientes a la plataforma",
        description=f"Sube a {PLATFORM_NAME} los consumos de las facturas que "
        "aún no están subidas. Nunca sube un consumo que ya exista (misma "
        "unidad, cantidad y mes).",
    )

    p_c_push_scope = p_c_push.add_mutually_exclusive_group(required=True)
    p_c_push_scope.add_argument(
        "-u",
        "--unit",
        help="ID o nombre de la unidad cuyos consumos pendientes se suben",
        type=int_or_str,
    )
    p_c_push_scope.add_argument(
        "-a",
        "--all-pending",
        help="Sube todas las facturas pendientes",
        action="store_true",
    )
    p_c_push.add_argument(
        "-n",
        "--dry-run",
        help="Muestra qué se subiría, sin subir nada",
        action="store_true",
    )
    p_c_push.add_argument(
        "-y", "--yes", help="No pide confirmación", action="store_true"
    )

    ## LIST ##

    p_c_list = subp_c.add_parser(
        "list",
        aliases=("l",),
        help="Lista los consumos registrados",
        description=f"Lista los consumos registrados en {PLATFORM_NAME}",
    )

    p_c_list.add_argument("-u", "--unit", help="ID de la unidad", type=int)
    p_c_list.add_argument(
        "-y",
        "--year",
        help="Año de gestión (por defecto, el año en curso)",
        type=int,
        default=date.today().year,
    )

    p_c_check = subp_c.add_parser(
        "check",
        aliases=("k",),
        help="Verifica si las facturas ya están subidas",
        description=f"Indica, por cada factura de la base de datos, si su consumo "
        f"ya está subido a {PLATFORM_NAME} (misma unidad, cantidad y mes de "
        "lectura final). Las facturas de una unidad con el mismo período se "
        "suman, como al subirlas.",
    )

    p_c_check.add_argument(
        "-u",
        "--unit",
        help="ID o nombre de la unidad para filtrar las facturas",
        type=int_or_str,
    )

    p_c_check.add_argument(
        "-p",
        "--pending",
        help="Muestra solo las facturas que no están subidas",
        action="store_true",
    )


def cmd_login(email: str | None) -> int:
    if not email:
        eprint("Correo electrónico inválido.")
        return 1

    passwd = getpass("Contraseña: ")

    if not passwd:
        eprint("Contraseña inválida.")
        return 1

    conn = GEConnection()

    success: bool = conn.login(email, passwd)

    if success:
        print("Inicio de sesión exitoso.")
        return 0
    else:
        eprint("Correo electrónico o contraseña incorrectos.")
        return 1


def cmd_logout() -> int:
    conn = GEConnection()
    res = conn.logout()

    if res:
        print("Sesión cerrada.")
        return 0
    else:
        eprint("No había ninguna sesión iniciada.")
        return 1


def cmd_status() -> int:
    conn = GEConnection()
    email = conn.read_email()

    if not email:
        eprint("No se ha iniciado sesión.")
        return 1

    if conn.is_logged_in():
        print(f"Sesión iniciada con [blue]{email}[/].")
        return 0
    else:
        eprint(f"Sesión de [blue]{email}[/] expirada, inicie sesión nuevamente.")
        return 1


def cmd_unit(subcmd2: str) -> int:
    match subcmd2:
        case "pull" | "p":
            conn = GEConnection()

            with get_db() as db:
                counter = pull_units(conn, db)

            print(f"Se agregaron {counter} unidades a la base de datos.")

            return 0

        case "list" | "l":
            conn = GEConnection()

            with get_db() as db:
                communes = db.get_communes()

            print_units(conn.get_units(communes))

            return 0

        case _:
            return 1


def cmd_consumption(subcmd2: str, parsed_args: Namespace) -> int:
    match subcmd2:
        case "push" | "p":
            return _push_consumptions(
                parsed_args.unit, parsed_args.dry_run, parsed_args.yes
            )

        case "list" | "l":
            unit: int = parsed_args.unit
            year: int = parsed_args.year

            if year < 2000 or year > 2100:
                eprint("Invalid year.")
                return 1

            conn = GEConnection()
            consumptions = conn.get_consumptions(unit, year)

            for c in consumptions:
                print(c)

            return 0

        case "check" | "k":
            return _check_receipts(parsed_args.unit, parsed_args.pending)

        case _:
            return 1


def _ask(question: str) -> bool | None:
    """Ask a yes/no question. None when there is no way to answer."""
    try:
        return Prompt.ask(question, choices=["y", "n"]) == "y"
    except EOFError:
        return None


def _push_consumptions(unit_arg: int | str | None, dry_run: bool, yes: bool) -> int:
    """Upload the consumptions of the receipts that are not uploaded yet."""
    conn = GEConnection()

    with get_db() as db:
        consumptions = pending_consumptions(check_receipts(conn, db, unit_arg))

    if not consumptions:
        print("No hay consumos pendientes.")
        return 0

    for c in consumptions:
        note = " [yellow](pedirá confirmación)[/]" if is_protected(c) else ""
        print(
            f"Unidad {c.unit_id}: {c.initial_read_date:%d-%m-%Y} a "
            f"{c.final_read_date:%d-%m-%Y}, {c.quantity:n} m3{note}"
        )

    if dry_run:
        print(f"{len(consumptions)} consumos se subirían (no se subió nada).")
        return 0

    # Protected years are asked apart, even with --yes.
    protected = [c for c in consumptions if is_protected(c)]

    if protected:
        years = ", ".join(str(y) for y in sorted(PROTECTED_YEARS))
        answer = _ask(
            f"Hay {len(protected)} consumos de {years}. ¿Subirlos también?"
        )
        if answer is None:
            eprint("No hay entrada interactiva para confirmar los consumos de "
                   f"{years}; se omiten.")
        if not answer:
            consumptions = [c for c in consumptions if not is_protected(c)]
            print(f"Se omiten {len(protected)} consumos de {years}.")

    if not consumptions:
        print("No se ha subido nada.")
        return 0

    if not yes:
        answer = _ask(f"¿Subir {len(consumptions)} consumos a {PLATFORM_NAME}?")

        if answer is None:
            eprint("No hay entrada interactiva para confirmar. Usa --yes (-y).")
            return 1

        if not answer:
            print("No se ha subido nada.")
            return 0

    counts = {"pushed": 0, "skipped": 0, "failed": 0}

    for res in push_all(conn, consumptions):
        c = res.consumption
        label = f"Unidad {c.unit_id} ({c.final_read_date:%m-%Y})"
        counts[res.status] += 1

        if res.status == "pushed":
            print(f"{label}: [green]subido[/]")
        else:
            eprint(f"{label}: {res.message}.")

    print(
        f"Subidos: {counts['pushed']} · Omitidos: {counts['skipped']} · "
        f"Fallidos: {counts['failed']}"
    )
    return 0 if counts["failed"] == 0 else 1


def _check_receipts(unit_arg: int | str | None, only_pending: bool) -> int:
    """Print, for each receipt, whether its consumption is uploaded."""
    conn = GEConnection()

    with get_db() as db:
        checks = check_receipts(conn, db, unit_arg)

    pending = 0

    for check in checks:
        receipt, unit = check.receipt, check.unit
        label = f"Factura N°{receipt.receipt_number}"

        if unit is None:
            eprint(f"{label}: sin unidad asociada.")
            continue

        month = receipt.actual_read.strftime("%m-%Y")
        if check.uploaded:
            if not only_pending:
                print(f"{label} ({unit.name}, {month}): [green]subida[/]")
        else:
            print(f"{label} ({unit.name}, {month}): [red]no subida[/]")
            pending += 1

    print(f"Facturas no subidas: {pending} de {len(checks)}")
    return 0


@command(
    "remote",
    _configure,
    help=f"Gestiona una conexión remota a {PLATFORM_NAME}",
    description=f"Gestiona una conexión remota a la plataforma {PLATFORM_NAME}",
)
def main(argparser: ArgumentParser, parsed_args: Namespace) -> int:
    match parsed_args.subcmd:
        case "login":
            email: str | None = parsed_args.email
            return cmd_login(email)

        case "logout":
            return cmd_logout()

        case "status" | "s":
            return cmd_status()

        case "unit" | "u":
            return cmd_unit(parsed_args.subcmd2)

        case "consumptions" | "c":
            return cmd_consumption(parsed_args.subcmd2, parsed_args)

        case _:
            argparser.print_help()
            return 1
