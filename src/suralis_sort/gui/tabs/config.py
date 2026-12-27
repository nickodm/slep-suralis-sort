"""Configuration tab."""

import tkinter as tk
from tkinter import messagebox, ttk
from typing import TYPE_CHECKING

from suralis_sort.core.config import config_file_path, get_config
from suralis_sort.gui.tabs.base import Tab
from suralis_sort.gui.widgets import LogBox

if TYPE_CHECKING:
    from suralis_sort.gui.app import App


class ConfigTab(Tab):
    def __init__(self, parent: tk.Misc, app: "App") -> None:
        super().__init__(parent, app, padding=12)

        self.info = tk.StringVar()
        ttk.Label(self, textvariable=self.info, justify="left").pack(anchor="w")

        bar = ttk.Frame(self)
        bar.pack(anchor="w", pady=10)
        ttk.Button(
            bar, text="Escribir valores predeterminados", command=self.write_defaults
        ).pack(side="left")
        ttk.Button(
            bar, text="Eliminar archivo de configuración", command=self.drop
        ).pack(side="left", padx=6)

        self.log = LogBox(self, height=5)
        self.log.pack(fill="both", expand=True)

    def refresh(self) -> None:
        conf = get_config()
        fmt = lambda d: d.strftime("%d-%m-%Y") if d else "(sin definir)"
        self.info.set(
            f"Archivo de configuración: {config_file_path}\n"
            f"Carpeta de boletas: {conf.saves_dir}\n"
            f"Base de datos: {conf.db_path}\n"
            f"Fecha inicial: {fmt(conf.initial_date)}\n"
            f"Fecha final: {fmt(conf.final_date)}"
        )

    def write_defaults(self) -> None:
        if config_file_path.exists() and not messagebox.askyesno(
            "Configuración",
            "Ya existe un archivo de configuración. ¿Sobrescribirlo con los valores predeterminados?",
            default="no",
        ):
            return
        get_config(read=False).write()
        self.log.write(
            "Se ha escrito el archivo de configuración predeterminado.", "ok"
        )
        self.app.refresh_all()

    def drop(self) -> None:
        if not messagebox.askyesno(
            "Configuración",
            "¿Eliminar el archivo de configuración?",
            default="no",
        ):
            return
        config_file_path.unlink(missing_ok=True)
        self.log.write("Se ha eliminado el archivo de configuración.", "ok")
        self.app.refresh_all()
