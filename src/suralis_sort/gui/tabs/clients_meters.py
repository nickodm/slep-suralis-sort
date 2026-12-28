"""Client and meter numbers tab."""

import tkinter as tk
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from typing import TYPE_CHECKING

from suralis_sort.core.client_sheet import import_sheet, write_sheet
from suralis_sort.core.db import get_db
from suralis_sort.core.models import Client, Meter
from suralis_sort.gui.tabs.base import Tab
from suralis_sort.gui.widgets import LogBox, fill, make_tree

if TYPE_CHECKING:
    from suralis_sort.gui.app import App


def _selected(tree: ttk.Treeview) -> list[str] | None:
    """Values of the selected row, as text."""
    selection = tree.selection()
    if not selection:
        messagebox.showwarning("Sin selección", "Selecciona una fila de la tabla.")
        return None
    # `item(...)["values"]` would turn the numbers into int.
    return [tree.set(selection[0], c) for c in tree["columns"]]


def _set(entry: ttk.Entry, value: str) -> None:
    entry.delete(0, "end")
    entry.insert(0, value)


def _buttons(parent: tk.Misc, add: Callable, update: Callable, delete: Callable) -> None:
    bar = ttk.Frame(parent)
    bar.grid(row=2, column=0, columnspan=2, sticky="e", pady=(4, 0))
    for text, action in (
        ("Agregar", add),
        ("Guardar cambios", update),
        ("Eliminar", delete),
    ):
        ttk.Button(bar, text=text, command=action).pack(side="left", padx=(4, 0))


class ClientsMetersTab(Tab):
    def __init__(self, parent: tk.Misc, app: "App") -> None:
        super().__init__(parent, app, padding=12)
        self.units: dict[str, int] = {}

        bar = ttk.Frame(self)
        bar.pack(fill="x", pady=(0, 6))
        for text, action in (
            ("Importar Excel…", self.import_excel),
            ("Exportar a Excel…", self.export_excel),
            ("Guardar plantilla…", self.save_template),
        ):
            ttk.Button(bar, text=text, command=action).pack(side="left", padx=(0, 4))

        nb = ttk.Notebook(self)
        nb.pack(fill="both", expand=True, pady=(0, 8))

        cn = ttk.Frame(nb, padding=8)
        nb.add(cn, text="Clientes")
        self.cn_tree = make_tree(
            cn,
            [("N° Cliente", 120), ("Unidad", 320), ("Medidores", 90)],
            height=8,
        )
        self.cn_tree.bind("<<TreeviewSelect>>", self._on_client_selected)

        form = ttk.Frame(cn)
        form.pack(fill="x", pady=(6, 0))
        ttk.Label(form, text="Número de cliente:").grid(row=0, column=0, sticky="w")
        self.cn_number = ttk.Entry(form, width=30)
        self.cn_number.grid(row=0, column=1, sticky="w", padx=6, pady=3)
        ttk.Label(form, text="Unidad:").grid(row=1, column=0, sticky="w")
        self.cn_unit = ttk.Combobox(form, state="readonly", width=40)
        self.cn_unit.grid(row=1, column=1, padx=6, pady=3)
        _buttons(form, self.add_client, self.update_client, self.delete_client)

        mt = ttk.Frame(nb, padding=8)
        nb.add(mt, text="Medidores")
        self.mt_tree = make_tree(
            mt,
            [("N° Medidor", 120), ("N° Cliente", 120), ("Unidad", 320)],
            height=8,
        )
        self.mt_tree.bind("<<TreeviewSelect>>", self._on_meter_selected)

        form = ttk.Frame(mt)
        form.pack(fill="x", pady=(6, 0))
        ttk.Label(form, text="Número de medidor:").grid(row=0, column=0, sticky="w")
        self.mt_number = ttk.Entry(form, width=30)
        self.mt_number.grid(row=0, column=1, padx=6, pady=3)
        ttk.Label(form, text="Número de cliente:").grid(row=1, column=0, sticky="w")
        self.mt_client = ttk.Entry(form, width=30)
        self.mt_client.grid(row=1, column=1, padx=6, pady=3)
        _buttons(form, self.add_meter, self.update_meter, self.delete_meter)

        self.log = LogBox(self, height=4)
        self.log.pack(fill="x")

    def refresh(self) -> None:
        with get_db() as db:
            units = list(db.get_units())
            clients = list(db.get_clients())
            meters = list(db.get_meters())
        self.units = {u.name: u.id for u in units}
        self.cn_unit["values"] = [u.name for u in units]

        unit_names = {u.id: u.name for u in units}
        by_id = {c.id: c for c in clients}
        counts = Counter(m.client_id for m in meters)
        fill(
            self.cn_tree,
            [(c.number, unit_names[c.unit_id], counts[c.id]) for c in clients],
        )
        fill(
            self.mt_tree,
            [
                (m.number, c.number, unit_names[c.unit_id])
                for m in meters
                for c in [by_id[m.client_id]]
            ],
        )

    def export_excel(self) -> None:
        self._write_excel("clientes.xlsx", template=False)

    def save_template(self) -> None:
        self._write_excel("plantilla-clientes.xlsx", template=True)

    def _write_excel(self, name: str, template: bool) -> None:
        path = filedialog.asksaveasfilename(
            initialfile=name,
            defaultextension=".xlsx",
            filetypes=[("Excel", "*.xlsx")],
        )
        if not path:
            return

        with get_db() as db:
            write_sheet(db, Path(path), template)

        self.log.write(f"Archivo guardado en {path}", "ok")

    def import_excel(self) -> None:
        path = filedialog.askopenfilename(filetypes=[("Excel", "*.xlsx")])
        if not path:
            return

        with get_db() as db:
            report = import_sheet(db, Path(path))

        self.log.write(report.as_text(), "error" if report.problems else "ok")
        self.app.refresh_all()

    def _on_client_selected(self, _event: tk.Event) -> None:
        if not self.cn_tree.selection():
            return
        number, unit_name, _ = _selected(self.cn_tree)
        _set(self.cn_number, number)
        self.cn_unit.set(unit_name)

    def _on_meter_selected(self, _event: tk.Event) -> None:
        if not self.mt_tree.selection():
            return
        number, client, _ = _selected(self.mt_tree)
        _set(self.mt_number, number)
        _set(self.mt_client, client)

    def _done(self, message: str, *entries: ttk.Entry) -> None:
        for entry in entries:
            entry.delete(0, "end")
        self.log.write(message, "ok")
        self.app.refresh_all()

    def _client_form(self) -> tuple[str, str] | None:
        number = self.cn_number.get().strip()
        unit_name = self.cn_unit.get()

        if not number or not unit_name:
            messagebox.showwarning(
                "Datos incompletos", "Ingresa el número de cliente y elige una unidad."
            )
            return None

        return number, unit_name

    def add_client(self) -> None:
        if (form := self._client_form()) is None:
            return
        number, unit_name = form

        with get_db() as db:
            db.add_client(Client(number, self.units[unit_name]))

        self._done(f"Cliente N°{number} asociado a {unit_name}.", self.cn_number)

    def update_client(self) -> None:
        if (row := _selected(self.cn_tree)) is None:
            return
        if (form := self._client_form()) is None:
            return
        old_number, old_unit, _ = row
        number, unit_name = form

        with get_db() as db:
            client = db.get_client_by_number(old_number)
            client.number = number
            # Unit names may repeat: only move the client if the choice changed.
            if unit_name != old_unit:
                client.unit_id = self.units[unit_name]
            db.update_client(client)

        self._done(f"Cliente N°{old_number} actualizado.", self.cn_number)

    def delete_client(self) -> None:
        if (row := _selected(self.cn_tree)) is None:
            return
        number = row[0]

        if not messagebox.askyesno(
            "Eliminar cliente", f"¿Eliminar el cliente N°{number}?", default="no"
        ):
            return

        with get_db() as db:
            db.delete_client(db.get_client_by_number(number))

        self._done(f"Cliente N°{number} eliminado.", self.cn_number)

    def _meter_form(self) -> tuple[str, str] | None:
        number = self.mt_number.get().strip()
        client = self.mt_client.get().strip()

        if not number or not client:
            messagebox.showwarning(
                "Datos incompletos",
                "Ingresa el número de medidor y el número de cliente.",
            )
            return None

        return number, client

    def add_meter(self) -> None:
        if (form := self._meter_form()) is None:
            return
        number, client = form

        with get_db() as db:
            db.add_meter(Meter(number, db.get_client_by_number(client).id))

        self._done(f"Medidor N°{number} asociado al cliente N°{client}", self.mt_number)

    def update_meter(self) -> None:
        if (row := _selected(self.mt_tree)) is None:
            return
        if (form := self._meter_form()) is None:
            return
        old_number, old_client, _ = row

        with get_db() as db:
            meter = db.get_meter(old_number, db.get_client_by_number(old_client))
            meter.number = form[0]
            meter.client_id = db.get_client_by_number(form[1]).id
            db.update_meter(meter)

        self._done(
            f"Medidor N°{old_number} actualizado.", self.mt_number, self.mt_client
        )

    def delete_meter(self) -> None:
        if (row := _selected(self.mt_tree)) is None:
            return
        number, client, _ = row

        if not messagebox.askyesno(
            "Eliminar medidor",
            f"¿Eliminar el medidor N°{number} del cliente N°{client}?",
            default="no",
        ):
            return

        with get_db() as db:
            owner = db.get_client_by_number(client)
            db.delete_meter(db.get_meter(number, owner))

        self._done(
            f"Medidor N°{number} eliminado.", self.mt_number, self.mt_client
        )
