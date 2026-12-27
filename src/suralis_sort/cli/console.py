"""Shared rich consoles."""

from rich.console import Console

console = Console()
print = console.print

econsole = Console(stderr=True, style="red")
eprint = econsole.print
