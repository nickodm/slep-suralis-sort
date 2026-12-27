"""Tkinter GUI for suralis-sort. Counterpart of `cli.py`."""

import locale
from tkinter import messagebox

from suralis_sort.core.errors import ConfigError, SuralisSortError
from suralis_sort.gui.app import App


def _setup_locale() -> None:
    try:
        locale.setlocale(locale.LC_ALL, "es_CL.UTF-8")
    except locale.Error:
        pass


def run() -> int:
    _setup_locale()
    try:
        app = App()
    except ConfigError as e:
        messagebox.showerror("Error", f"Error en el archivo de configuración: {e}")
        return 1
    except SuralisSortError as e:
        messagebox.showerror("Error", str(e))
        return 1

    app.mainloop()
    return 0
