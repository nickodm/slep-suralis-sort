"""Main window: tabs, menu and error handling."""

import tkinter as tk
import traceback
from tkinter import messagebox, ttk

from suralis_sort import GITHUB
from suralis_sort.core.db.errors import SchemaVersionError
from suralis_sort.core.errors import ConfigError, SuralisSortError
from suralis_sort.core.shortcut import create_shortcut
from suralis_sort.gui.backup import export_data, import_data
from suralis_sort.gui.tabs.base import Tab
from suralis_sort.gui.tabs.clients_meters import ClientsMetersTab
from suralis_sort.gui.tabs.config import ConfigTab
from suralis_sort.gui.tabs.period import PeriodTab
from suralis_sort.gui.tabs.receipts import ReceiptsTab
from suralis_sort.gui.tabs.remote import RemoteTab
from suralis_sort.gui.tabs.summary import SummaryTab
from suralis_sort.gui.tabs.units import UnitsTab


class App(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        from suralis_sort import VERSION

        self.title(f"Suralis Sort {VERSION}")
        self.geometry("900x620")
        self.minsize(720, 480)

        nb = ttk.Notebook(self)
        nb.pack(fill="both", expand=True)

        self.tabs: list[Tab] = []
        for label, cls in (
            ("Facturas", ReceiptsTab),
            ("Resumen", SummaryTab),
            ("Por período", PeriodTab),
            ("Unidades", UnitsTab),
            ("Clientes y medidores", ClientsMetersTab),
            ("Gestiona Energía", RemoteTab),
            ("Configuración", ConfigTab),
        ):
            tab = cls(nb, self)
            nb.add(tab, text=label)
            self.tabs.append(tab)

        self._build_menu()
        self.refresh_all()

    def _build_menu(self) -> None:
        menubar = tk.Menu(self)

        file_menu = tk.Menu(menubar, tearoff=False)
        file_menu.add_command(
            label="Ir a Gestiona Energía", command=self.open_gestiona_energia
        )
        file_menu.add_separator()
        file_menu.add_command(label="Exportar…", command=export_data)
        file_menu.add_command(
            label="Importar…", command=lambda: import_data(self.refresh_all)
        )
        file_menu.add_separator()
        file_menu.add_command(label="Actualizar", command=self.refresh_all)
        file_menu.add_command(
            label="Crear acceso directo", command=self.create_shortcut
        )
        file_menu.add_separator()
        file_menu.add_command(label="Salir", command=self.destroy)
        menubar.add_cascade(label="Archivo", menu=file_menu)

        help_menu = tk.Menu(menubar, tearoff=False)
        help_menu.add_command(label="Reportar un error", command=self.open_issue_error)
        help_menu.add_command(
            label="Hacer una sugerencia", command=self.open_issue_suggestion
        )
        help_menu.add_separator()
        help_menu.add_command(label="GitHub", command=self.show_github)
        help_menu.add_separator()
        help_menu.add_command(label="Versión", command=self.show_version)
        menubar.add_cascade(label="Ayuda", menu=help_menu)

        self.config(menu=menubar)

    def create_shortcut(self) -> None:
        path = create_shortcut()
        messagebox.showinfo("Acceso directo", f"Acceso directo creado en {path}")

    def show_version(self) -> None:
        from suralis_sort import VERSION

        messagebox.showinfo("Versión", f"Suralis Sort versión {VERSION}")

    def show_github(self) -> None:
        import webbrowser

        webbrowser.open(GITHUB)

    def open_gestiona_energia(self) -> None:
        import webbrowser

        webbrowser.open("https://gestionaenergia.minenergia.cl")

    def open_issue_error(self) -> None:
        import webbrowser

        webbrowser.open(f"{GITHUB}/issues/new?template=error.yml")

    def open_issue_suggestion(self) -> None:
        import webbrowser

        webbrowser.open(f"{GITHUB}/issues/new?template=suggestion.yml")

    def refresh_all(self) -> None:
        for tab in self.tabs:
            try:
                tab.refresh()
            except SchemaVersionError as e:
                messagebox.showerror("Error", str(e))
                break  # Every tab would fail the same way.
            except SuralisSortError as e:
                messagebox.showerror("Error", str(e))

    def report_callback_exception(self, exc, val, tb) -> None:
        if isinstance(val, ConfigError):
            messagebox.showerror(
                "Error", f"Error en el archivo de configuración: {val}"
            )
        elif isinstance(val, SuralisSortError):
            messagebox.showerror("Error", str(val))
        else:
            messagebox.showerror(
                "Error inesperado", "".join(traceback.format_exception(exc, val, tb))
            )
