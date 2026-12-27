"""`config` command."""

from argparse import ArgumentParser, Namespace

from suralis_sort.cli.console import print
from suralis_sort.cli.parser import command
from suralis_sort.core.config import config_file_path, get_config


def _configure_config(parser: ArgumentParser) -> None:
    subp_config = parser.add_subparsers(dest="subcmd")

    subp_config.add_parser(
        "write-defaults",
        help="Escribe el archivo de ajustes con los valores predeterminados",
        description="Escribe el archivo de ajustes con los valores predeterminados",
    )

    subp_config.add_parser(
        "get-path",
        help="Muestra la ruta absoluta del archivo de configuración.",
        description="Muestra la ruta absoluta del archivo de configuración.",
    )

    subp_config.add_parser(
        "drop",
        help="Elimina el archivo de configuración",
        description="Elimina el archivo de configuración",
    )


def cmd_write_defaults() -> int:
    conf = get_config(read=False)
    conf.write()
    print("Se ha escrito el archivo de configuración predeterminado.")
    return 0


def cmd_get_path() -> int:
    print(config_file_path)
    return 0


def cmd_drop() -> int:
    config_file_path.unlink(missing_ok=True)
    print("Se ha eliminado el archivo de configuración.")
    return 0


@command("config", _configure_config, help="Configuración del programa")
def main(argparser: ArgumentParser, parsed_args: Namespace) -> int:
    match parsed_args.subcmd:
        case "write-defaults":
            return cmd_write_defaults()

        case "get-path":
            return cmd_get_path()

        case "drop":
            return cmd_drop()

        case _:
            argparser.print_help()
            return 1
