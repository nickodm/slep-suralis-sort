"""Command line interface of suralis-sort."""

from suralis_sort.cli import commands  # noqa: F401 (registers the commands)
from suralis_sort.cli.console import econsole, eprint
from suralis_sort.cli.parser import get_argparser
from suralis_sort.core.errors import ConfigError, SuralisSortError
from suralis_sort.core.remote import GEConnectionError


def main() -> int:
    argparser = get_argparser()
    parsed_args = argparser.parse_args()

    handler = getattr(parsed_args, "handler", None)
    if handler is None:
        argparser.print_help()
        return 1

    return handler(argparser, parsed_args)


def run() -> int:
    try:
        return main()
    except ConfigError as e:
        eprint(f"Error en el archivo de configuración: {e}")
        return 1
    except GEConnectionError as e:
        eprint(f"Error de conexión: {e}")
        return 1
    except SuralisSortError as e:
        eprint(f"Error: {e}")
        return 1
    except Exception:
        econsole.print_exception()
        return 1
