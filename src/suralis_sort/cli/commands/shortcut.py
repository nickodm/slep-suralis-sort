"""`shortcut` command."""

from argparse import ArgumentParser, Namespace

from suralis_sort.cli.console import print
from suralis_sort.cli.parser import command
from suralis_sort.core.shortcut import create_shortcut


@command(
    "shortcut",
    lambda parser: None,
    help="Crea un acceso directo de la interfaz gráfica en el menú de inicio",
    description="Crea un acceso directo de la interfaz gráfica en el menú de inicio.",
)
def main(argparser: ArgumentParser, parsed_args: Namespace) -> int:
    path = create_shortcut()
    print(f"Acceso directo creado en {path}", markup=False, soft_wrap=True)
    return 0
