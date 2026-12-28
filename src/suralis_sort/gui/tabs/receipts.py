"""Receipts tab."""

import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from typing import TYPE_CHECKING

from suralis_sort.core import saves
from suralis_sort.core.db import get_db
from suralis_sort.core.db.errors import (
    MeterNotFoundError,
    ReceiptOutOfRangeError,
    RepeatedReceiptError,
    UnitNotFoundError,
)
from suralis_sort.core.errors import SuralisSortError
from suralis_sort.core.parser import read_dir_all, read_pdf_all
from suralis_sort.gui.tabs.base import Tab
from suralis_sort.gui.widgets import LogBox, UnitFilter, fill, make_tree

if TYPE_CHECKING:
    from suralis_sort.gui.app import App


class ReceiptsTab(Tab):
    def __init__(self, parent: tk.Misc, app: "App") -> None:
        super().__init__(parent, app)
        bar = ttk.Frame(self)
        bar.pack(fill="x", pady=(0, 6))

        ttk.Button(bar, text="Agregar PDF…", command=self.add_pdf).pack(side="left")
        ttk.Button(bar, text="Agregar carpeta…", command=self.add_dir).pack(
            side="left", padx=4
        )
        ttk.Button(bar, text="Leer PDF…", command=self.read_pdf).pack(side="left")
        ttk.Button(bar, text="Eliminar todas…", command=self.drop).pack(side="right")

        filt = ttk.Frame(self)
        filt.pack(fill="x", pady=(0, 6))
        self.unit_filter = UnitFilter(filt, self.refresh)
        self.unit_filter.pack(side="left")
        ttk.Button(filt, text="Actualizar", command=self.app.refresh_all).pack(
            side="left"
        )

        self.tree = make_tree(
            self,
            [
                ("N° Factura", 110),
                ("N° Cliente", 110),
                ("Lectura Anterior", 120),
                ("Lectura Actual", 120),
                ("Consumo (m3)", 100),
                ("Total a Pagar", 110),
            ],
        )
        self.count_var = tk.StringVar()
        ttk.Label(self, textvariable=self.count_var).pack(anchor="w", pady=4)

        self.log = LogBox(self, height=7)
        self.log.pack(fill="both", expand=False)

    def refresh(self) -> None:
        self.unit_filter.reload()

        with get_db() as db:
            receipts = list(db.get_receipts(self.unit_filter.unit_id))

        fill(
            self.tree,
            [
                (
                    r.receipt_number,
                    r.client_number,
                    r.previous_read.strftime("%d-%m-%Y"),
                    r.actual_read.strftime("%d-%m-%Y"),
                    f"{r.used:n}",
                    f"{r.total_account:n}",
                )
                for r in receipts
            ],
        )
        self.count_var.set(f"Total de facturas registradas: {len(receipts)}")

    def add_pdf(self) -> None:
        path = filedialog.askopenfilename(
            title="Selecciona un PDF", filetypes=[("PDF", "*.pdf")]
        )
        if path:
            self._add(lambda: read_pdf_all(Path(path)))

    def add_dir(self) -> None:
        path = filedialog.askdirectory(title="Selecciona una carpeta")
        if path:
            self._add(lambda: read_dir_all(Path(path)))

    def _add(self, make_receipts) -> None:
        self.log.clear()
        added = all_ = out_of_range = repeated = no_unit = no_meter = 0

        self.app.config(cursor="watch")
        self.app.update_idletasks()
        try:
            with get_db() as db:
                for receipt in make_receipts():
                    all_ += 1
                    try:
                        db.add_receipt(receipt)
                        unit = db.get_receipt_unit(receipt)
                        if unit is None:
                            raise UnitNotFoundError(receipt)
                    except UnitNotFoundError as e:
                        self.log.write(f"Boleta {receipt.receipt_number}: {e}", "error")
                        no_unit += 1
                        continue
                    except MeterNotFoundError as e:
                        no_meter += 1
                        self.log.write(str(e), "error")
                        continue
                    except RepeatedReceiptError as e:
                        repeated += 1
                        self.log.write(str(e), "error")
                        continue
                    except ReceiptOutOfRangeError as e:
                        out_of_range += 1
                        self.log.write(str(e), "error")
                        continue
                    except SuralisSortError as e:
                        self.log.write(str(e), "error")
                        continue

                    saves.save_receipt(receipt, unit)
                    self.log.write(
                        f"Boleta N°{receipt.receipt_number} de {unit.name} guardada.",
                        "ok",
                    )
                    added += 1
        finally:
            self.app.config(cursor="")

        self.log.write(
            "======= RESUMEN =======\n"
            f"Agregadas      : {added}\n"
            f"Repetidas      : {repeated}\n"
            f"Fuera de rango : {out_of_range}\n"
            f"Sin unidad     : {no_unit}\n"
            f"Sin medidor    : {no_meter}\n"
            f"Total          : {all_}"
        )
        self.app.refresh_all()

    def read_pdf(self) -> None:
        path = filedialog.askopenfilename(
            title="Selecciona un PDF", filetypes=[("PDF", "*.pdf")]
        )
        if not path:
            return

        receipts = list(read_pdf_all(Path(path)))
        if not receipts:
            messagebox.showinfo("Leer PDF", "No se encontraron facturas en el PDF.")
            return

        with get_db() as db:
            parts = []
            for i, receipt in enumerate(receipts, 1):
                unit = db.get_receipt_unit(receipt)
                text = f"==[{i:>2}]=====================\n{receipt.as_text()}"
                if unit is not None:
                    text += f'Esta boleta pertenece a la unidad "{unit.name}".\n'
                parts.append(text)

        win = tk.Toplevel(self)
        win.title(f"Factura(s) de {Path(path).name}")
        box = tk.Text(win, width=70, height=24, font=("Consolas", 10))
        box.insert("1.0", "\n".join(parts))
        box.configure(state="disabled")
        box.pack(fill="both", expand=True)

    def drop(self) -> None:
        if not messagebox.askyesno(
            "Eliminar facturas",
            "¿Estás seguro/a de que quieres ELIMINAR TODAS LAS FACTURAS?\n"
            "NO SE PUEDE DESHACER.",
            icon="warning",
            default="no",
        ):
            self.log.write("No se han aplicado cambios.")
            return

        with get_db() as db:
            row_count = db.delete_receipts_all()
            file_count = saves.clear()

        msg = (
            f"Se han eliminado {row_count} facturas de la base de datos, "
            f"y {file_count} de los PDF guardados."
        )
        self.log.clear()
        self.log.write(msg)
        self.app.refresh_all()
