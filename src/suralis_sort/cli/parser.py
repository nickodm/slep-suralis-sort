"""Argument parser and command registry."""

from argparse import ArgumentParser, Namespace
from collections.abc import Callable

Configure = Callable[[ArgumentParser], None]
Handler = Callable[[ArgumentParser, Namespace], int]

_commands: list[tuple[str, Configure, Handler, dict[str, object]]] = []


def command(name: str, configure: Configure, **kwargs: object):
    """Registers the decorated function as the handler of a command.

    Args:
        name: Name of the command.
        configure: Adds the arguments of the command to its parser.
        **kwargs: Passed on to `add_parser`.
    """

    def decorator(handler: Handler) -> Handler:
        _commands.append((name, configure, handler, kwargs))
        return handler

    return decorator


def int_or_str(val: str) -> int | str:
    try:
        return int(val)
    except ValueError:
        return val


def get_argparser() -> ArgumentParser:
    parser = ArgumentParser(
        prog="suralis-sort", description="Analiza y organiza facturas de Suralis"
    )

    from suralis_sort import VERSION

    parser.add_argument("-V", "--version", action="version", version=VERSION)

    subp = parser.add_subparsers(dest="cmd")

    for name, configure, handler, kwargs in _commands:
        sub = subp.add_parser(name, **kwargs)
        configure(sub)
        sub.set_defaults(handler=handler)

    return parser
