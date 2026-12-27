"""Client and meter numbers tab."""

import tkinter as tk
from tkinter import messagebox, ttk
from typing import TYPE_CHECKING

from suralis_sort.core.db import get_db
from suralis_sort.gui.tabs.base import Tab
from suralis_sort.gui.widgets import LogBox

if TYPE_CHECKING:
    from suralis_sort.gui.app import App


class ClientsMetersTab(Tab):
    def __init__(self, parent: tk.Misc, app: "App") -> None:
        super().__init__(parent, app, padding=12)
        self.units: dict[str, int] = {}

        cn = ttk.LabelFrame(self, text="Agregar número de cliente", padding=8)
        cn.pack(fill="x", pady=(0, 10))

        ttk.Label(cn, text="Número de cliente:").grid(row=0, column=0, sticky="w")
        self.cn_number = ttk.Entry(cn, width=30)
        self.cn_number.grid(row=0, column=1, padx=6, pady=3)

        ttk.Label(cn, text="Unidad:").grid(row=1, column=0, sticky="w")
        self.cn_unit = ttk.Combobox(cn, state="readonly", width=40)
        self.cn_unit.grid(row=1, column=1, padx=6, pady=3)

        ttk.Button(cn, text="Agregar", command=self.add_client).grid(
            row=2, column=1, sticky="e", pady=(4, 0)
        )

        mt = ttk.LabelFrame(self, text="Agregar medidor", padding=8)
        mt.pack(fill="x", pady=(0, 10))

        ttk.Label(mt, text="Número de medidor:").grid(row=0, column=0, sticky="w")
        self.mt_number = ttk.Entry(mt, width=30)
        self.mt_number.grid(row=0, column=1, padx=6, pady=3)

        ttk.Label(mt, text="Número de cliente:").grid(row=1, column=0, sticky="w")
        self.mt_client = ttk.Entry(mt, width=30)
        self.mt_client.grid(row=1, column=1, padx=6, pady=3)

        ttk.Button(mt, text="Agregar", command=self.add_meter).grid(
            row=2, column=1, sticky="e", pady=(4, 0)
        )

        self.log = LogBox(self, height=8)
        self.log.pack(fill="both", expand=True)

    def refresh(self) -> None:
        with get_db() as db:
            units = list(db.get_units())
        self.units = {u.name: u.id for u in units}
        self.cn_unit["values"] = [u.name for u in units]

    def add_client(self) -> None:
        number = self.cn_number.get().strip()
        unit_name = self.cn_unit.get()

        if not number or not unit_name:
            messagebox.showwarning(
                "Datos incompletos", "Ingresa el número de cliente y elige una unidad."
            )
            return

        with get_db() as db:
            unit = db.get_unit_by_id(self.units[unit_name])
            db.add_client_number(number, unit.id)

        self.log.write(f"Cliente N°{number} asociado a la siguiente unidad:", "ok")
        self.log.write(unit.as_text())
        self.cn_number.delete(0, "end")

    def add_meter(self) -> None:
        number = self.mt_number.get().strip()
        client = self.mt_client.get().strip()

        if not number or not client:
            messagebox.showwarning(
                "Datos incompletos",
                "Ingresa el número de medidor y el número de cliente.",
            )
            return

        with get_db() as db:
            db.add_meter_number(number, client)

        self.log.write(f"Medidor N°{number} asociado al cliente N°{client}", "ok")
        self.mt_number.delete(0, "end")
