"""One module per command. Importing them registers the commands."""

# The import order is the order of the commands in the help.
# isort: skip_file
# ruff: noqa: F401
from suralis_sort.cli.commands import (
    receipt,
    unit,
    client,
    meter,
    data,
    config,
    remote,
    shortcut,
)
