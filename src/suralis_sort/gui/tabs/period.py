"""Summary by period tab."""

import tkinter as tk
from tkinter import messagebox, ttk
from typing import TYPE_CHECKING

from suralis_sort.core.db import get_db
from suralis_sort.gui.tabs.base import Tab
from suralis_sort.gui.widgets import UnitFilter, fill, make_tree, save_xlsx

if TYPE_CHECKING:
    from suralis_sort.gui.app import App


class PeriodTab(Tab):
    HEADERS = [
        "ID Unidad",
        "Nombre Unidad",
        "Lectura Anterior",
        "Lectura Actual",
        "Cantidad Facturas",
        "Consumo Total (m3)",
        "Total a Pagar",
    ]

    def __init__(self, parent: tk.Misc, app: "App") -> None:
        super().__init__(parent, app)
        bar = ttk.Frame(self)
        bar.pack(fill="x", pady=(0, 6))
        self.unit_filter = UnitFilter(bar, self.refresh)
        self.unit_filter.pack(side="left")
        ttk.Button(bar, text="Exportar a Excel…", command=self.export).pack(
            side="right"
        )

        self.tree = make_tree(self, [(h, 120) for h in self.HEADERS])

    def _rows(self) -> list:
        with get_db() as db:
            return list(db.get_receipts_by_period(self.unit_filter.unit_id))

    def refresh(self) -> None:
        self.unit_filter.reload()

        fill(
            self.tree,
            [
                (
                    str(r.unit.id),
                    r.unit.name,
                    r.previous_read.strftime("%d-%m-%Y"),
                    r.actual_read.strftime("%d-%m-%Y"),
                    f"{r.count:n}",
                    f"{r.used:n}",
                    f"{r.total_account:n}",
                )
                for r in self._rows()
            ],
        )

    def export(self) -> None:
        rows = [
            [
                r.unit.id,
                r.unit.name,
                r.previous_read.date(),
                r.actual_read.date(),
                r.count,
                r.used,
                r.total_account,
            ]
            for r in self._rows()
        ]
        path = save_xlsx(
            "Resumen por período",
            self.HEADERS,
            rows,
            date_columns=("Lectura Anterior", "Lectura Actual"),
        )
        if path:
            messagebox.showinfo("Exportar", f"Resumen exportado a {path}")
