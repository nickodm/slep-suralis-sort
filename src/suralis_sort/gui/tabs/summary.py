"""Summary by unit tab."""

import tkinter as tk
from tkinter import messagebox, ttk
from typing import TYPE_CHECKING

from suralis_sort.core.db import get_db
from suralis_sort.gui.tabs.base import Tab
from suralis_sort.gui.widgets import fill, make_tree, save_xlsx

if TYPE_CHECKING:
    from suralis_sort.gui.app import App


class SummaryTab(Tab):
    HEADERS = [
        "ID Unidad",
        "Nombre Unidad",
        "Dirección Unidad",
        "Cantidad Facturas",
        "Consumo Total (m3)",
    ]

    def __init__(self, parent: tk.Misc, app: "App") -> None:
        super().__init__(parent, app)

        bar = ttk.Frame(self)
        bar.pack(fill="x", pady=(0, 6))
        ttk.Button(bar, text="Exportar a Excel…", command=self.export).pack(side="left")

        self.tree = make_tree(
            self,
            [
                (self.HEADERS[0], 80),
                (self.HEADERS[1], 200),
                (self.HEADERS[2], 260),
                (self.HEADERS[3], 120),
                (self.HEADERS[4], 130),
            ],
        )

    def _rows(self) -> list:
        with get_db() as db:
            return list(db.get_receipt_count_by_unit())

    def refresh(self) -> None:
        fill(
            self.tree,
            [
                (
                    str(r.unit.id),
                    r.unit.name,
                    r.unit.address,
                    f"{r.count:n}",
                    f"{r.used:n}",
                )
                for r in self._rows()
            ],
        )

    def export(self) -> None:
        rows = [
            [r.unit.id, r.unit.name, r.unit.address, r.count, r.used]
            for r in self._rows()
        ]
        path = save_xlsx("Resumen", self.HEADERS, rows)
        if path:
            messagebox.showinfo("Exportar", f"Resumen exportado a {path}")
