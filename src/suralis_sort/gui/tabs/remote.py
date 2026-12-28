"""Gestiona Energía tab. Counterpart of the `remote` command."""

import tkinter as tk
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date, datetime
from tkinter import messagebox, ttk
from typing import TYPE_CHECKING

import requests
from keyring.errors import KeyringError

from suralis_sort.core.db import get_db
from suralis_sort.core.remote import (
    GEConnection,
    GEConnectionError,
    PROTECTED_YEARS,
    ReceiptCheck,
    check_receipts,
    is_protected,
    pending_consumptions,
    pull_units,
    push_all,
)
from suralis_sort.gui.tabs.base import Tab
from suralis_sort.gui.widgets import fill, make_tree

if TYPE_CHECKING:
    from suralis_sort.gui.app import App


def _format_date(value: datetime | None) -> str:
    return "Sin fecha" if value is None else value.strftime("%d-%m-%Y")


SHOW_ALL = "Todas"
SHOW_PENDING = "Pendientes"
SHOW_UPLOADED = "Subidas"
SHOW_NO_UNIT = "Sin unidad"


class RemoteTab(Tab):
    def __init__(self, parent: tk.Misc, app: "App") -> None:
        super().__init__(parent, app, padding=12)
        self.units: dict[str, int] = {}
        self.checks: list[ReceiptCheck] = []

        session = ttk.LabelFrame(self, text="Sesión", padding=8)
        session.pack(fill="x", pady=(0, 8))
        self.status_var = tk.StringVar()
        ttk.Label(session, textvariable=self.status_var).grid(
            row=0, column=0, columnspan=3, sticky="w", pady=(0, 4)
        )
        ttk.Label(session, text="Correo:").grid(row=1, column=0, sticky="w")
        self.email = ttk.Entry(session, width=35)
        self.email.grid(row=1, column=1, padx=6, pady=2)
        ttk.Label(session, text="Contraseña:").grid(row=2, column=0, sticky="w")
        self.password = ttk.Entry(session, width=35, show="•")
        self.password.grid(row=2, column=1, padx=6, pady=2)
        self.password.bind("<Return>", lambda _e: self.login())
        ttk.Button(session, text="Iniciar sesión", command=self.login).grid(
            row=1, column=2, sticky="ew"
        )
        ttk.Button(session, text="Cerrar sesión", command=self.logout).grid(
            row=2, column=2, sticky="ew"
        )

        units = ttk.LabelFrame(self, text="Unidades", padding=8)
        units.pack(fill="x", pady=(0, 8))
        ttk.Button(units, text="Ver en la plataforma…", command=self.list_units).pack(
            side="left"
        )
        ttk.Button(units, text="Cargar a la base de datos", command=self.pull).pack(
            side="left", padx=4
        )

        cons = ttk.LabelFrame(self, text="Consumos", padding=8)
        cons.pack(fill="both", expand=True, pady=(0, 8))
        bar = ttk.Frame(cons)
        bar.pack(fill="x", pady=(0, 6))
        ttk.Label(bar, text="Unidad:").pack(side="left")
        self.unit = ttk.Combobox(bar, state="readonly", width=45)
        self.unit.pack(side="left", padx=4)
        ttk.Label(bar, text="Año:").pack(side="left")
        self.year = ttk.Spinbox(bar, from_=2000, to=2100, width=6)
        self.year.set(date.today().year)
        self.year.pack(side="left", padx=4)
        ttk.Button(bar, text="Consultar", command=self.consult).pack(side="left")

        self.tree = make_tree(
            cons,
            [("Lectura Inicial", 150), ("Lectura Final", 150), ("Consumo (m3)", 120)],
            height=6,
        )

        rec = ttk.LabelFrame(self, text="Verificar facturas", padding=8)
        rec.pack(fill="both", expand=True)
        rbar = ttk.Frame(rec)
        rbar.pack(fill="x", pady=(0, 6))
        ttk.Button(rbar, text="Verificar", command=self.check).pack(side="left")
        ttk.Button(rbar, text="Subir pendientes…", command=self.push).pack(
            side="left", padx=4
        )
        ttk.Label(rbar, text="Unidad:").pack(side="left", padx=(12, 0))
        self.check_unit = ttk.Combobox(rbar, state="readonly", width=35)
        self.check_unit.pack(side="left", padx=4)
        ttk.Label(rbar, text="Mostrar:").pack(side="left")
        self.show = ttk.Combobox(
            rbar,
            state="readonly",
            width=12,
            values=[SHOW_ALL, SHOW_PENDING, SHOW_UPLOADED, SHOW_NO_UNIT],
        )
        self.show.set(SHOW_PENDING)
        self.show.pack(side="left", padx=4)
        self.show.bind("<<ComboboxSelected>>", lambda _e: self._show_checks())

        self.check_tree = make_tree(
            rec,
            [
                ("N° Factura", 100),
                ("Unidad", 220),
                ("Lectura Anterior", 110),
                ("Lectura Actual", 110),
                ("Consumo (m3)", 90),
                ("Estado", 90),
            ],
            height=8,
        )
        self.check_tree.tag_configure("pending", background="#fde2e2", foreground="#9b1c1c")
        self.check_tree.tag_configure("uploaded", background="#e1f4e4", foreground="#1b6b2a")
        self.check_tree.tag_configure("no_unit", background="#eeeeee", foreground="#666666")
        self.check_var = tk.StringVar()
        ttk.Label(rec, textvariable=self.check_var).pack(anchor="w", pady=(4, 0))

    def refresh(self) -> None:
        with get_db() as db:
            # Unit names may repeat, so the ID is part of the label.
            self.units = {f"{u.id} - {u.name}": u.id for u in db.get_units()}
        self.unit["values"] = list(self.units)
        self.check_unit["values"] = [SHOW_ALL, *self.units]
        if self.check_unit.get() not in self.check_unit["values"]:
            self.check_unit.set(SHOW_ALL)
        self._show_status()

    def _show_status(self) -> None:
        conn = GEConnection()
        try:
            email = conn.read_email()
            if not email:
                status = "No se ha iniciado sesión."
            elif conn.is_logged_in():
                status = f"Sesión iniciada con {email}."
            else:
                status = f"Sesión de {email} expirada, inicia sesión nuevamente."
        except KeyringError:
            status = "No se pudo acceder al llavero del sistema."
        self.status_var.set(status)

    @contextmanager
    def _connecting(self) -> Iterator[GEConnection]:
        # shortcut: requests block the window, use a thread if they get slow.
        self.app.config(cursor="watch")
        self.app.update_idletasks()
        try:
            yield GEConnection()
        except requests.RequestException as e:
            raise GEConnectionError(f"Error de conexión: {e}") from e
        except KeyringError as e:
            raise GEConnectionError(f"Error en el llavero del sistema: {e}") from e
        finally:
            self.app.config(cursor="")

    def login(self) -> None:
        email = self.email.get().strip()
        password = self.password.get()

        if not email or not password:
            messagebox.showwarning(
                "Datos incompletos", "Ingresa tu correo y contraseña."
            )
            return

        with self._connecting() as conn:
            success = conn.login(email, password)

        self.password.delete(0, "end")
        if not success:
            messagebox.showerror("Error", "Correo electrónico o contraseña incorrectos.")
        self._show_status()

    def logout(self) -> None:
        with self._connecting() as conn:
            closed = conn.logout()

        if not closed:
            messagebox.showinfo("Cerrar sesión", "No había ninguna sesión iniciada.")
        self._show_status()

    def list_units(self) -> None:
        with self._connecting() as conn, get_db() as db:
            units = list(conn.get_units(db.get_communes()))

        win = tk.Toplevel(self)
        win.title(f"Unidades en Gestiona Energía ({len(units)})")
        tree = make_tree(win, [("ID", 70), ("Nombre", 300), ("Dirección", 380)])
        fill(tree, [(u.id, u.name, u.address) for u in units])

    def pull(self) -> None:
        with self._connecting() as conn, get_db() as db:
            count = pull_units(conn, db)

        self.app.refresh_all()
        messagebox.showinfo(
            "Unidades", f"Se agregaron o actualizaron {count} unidades."
        )

    def consult(self) -> None:
        unit = self.unit.get()
        year = self.year.get().strip()

        if not unit or not year.isdigit() or not 2000 <= int(year) <= 2100:
            messagebox.showwarning(
                "Datos incompletos", "Elige una unidad e ingresa un año válido."
            )
            return

        fill(self.tree, [])
        with self._connecting() as conn:
            consumptions = list(conn.get_consumptions(self.units[unit], int(year)))

        fill(
            self.tree,
            [
                (
                    _format_date(c.initial_read_date),
                    _format_date(c.final_read_date),
                    f"{c.quantity:n}",
                )
                for c in consumptions
            ],
        )
        if not consumptions:
            messagebox.showinfo("Consumos", "No hay consumos registrados.")

    def check(self) -> None:
        selected = self.check_unit.get()
        unit_id = self.units.get(selected)  # None for "Todas"

        with self._connecting() as conn, get_db() as db:
            self.checks = check_receipts(conn, db, unit_id)

        self._show_checks()

    def push(self) -> None:
        unit = self.check_unit.get()
        unit_id = self.units.get(unit)  # None for "Todas"
        scope = f"la unidad «{unit}»" if unit_id is not None else "todas las unidades"

        with self._connecting() as conn, get_db() as db:
            self.checks = check_receipts(conn, db, unit_id)
            consumptions = pending_consumptions(self.checks)

        self._show_checks()

        if not consumptions:
            messagebox.showinfo("Subir pendientes", "No hay consumos pendientes.")
            return

        if not messagebox.askyesno(
            "Subir pendientes",
            f"Se subirán {len(consumptions)} consumos de {scope} a la plataforma. "
            "Esto no se puede deshacer desde la app.\n\n¿Continuar?",
        ):
            return

        # Protected years are asked apart.
        protected = [c for c in consumptions if is_protected(c)]
        if protected:
            years = ", ".join(str(y) for y in sorted(PROTECTED_YEARS))
            if not messagebox.askyesno(
                "Consumos protegidos",
                f"{len(protected)} de los consumos son de {years}.\n\n"
                "¿Subirlos también? Si respondes que no, se omiten.",
                default="no",
            ):
                consumptions = [c for c in consumptions if not is_protected(c)]
                if not consumptions:
                    return

        counts = {"pushed": 0, "skipped": 0, "failed": 0}
        problems: list[str] = []

        with self._connecting() as conn:
            for res in push_all(conn, consumptions):
                counts[res.status] += 1
                if res.status != "pushed":
                    c = res.consumption
                    problems.append(
                        f"Unidad {c.unit_id} ({c.final_read_date:%m-%Y}): {res.message}"
                    )

        summary = (
            f"Subidos: {counts['pushed']} · Omitidos: {counts['skipped']} · "
            f"Fallidos: {counts['failed']}"
        )
        if problems:
            messagebox.showwarning("Subir pendientes", summary + "\n\n" + "\n".join(problems))
        else:
            messagebox.showinfo("Subir pendientes", summary)

        # Refresh the table with what the platform has now.
        with self._connecting() as conn, get_db() as db:
            self.checks = check_receipts(conn, db, unit_id)
        self._show_checks()

    def _show_checks(self) -> None:
        pending = sum(1 for c in self.checks if c.unit and not c.uploaded)
        uploaded = sum(1 for c in self.checks if c.uploaded)
        no_unit = sum(1 for c in self.checks if c.unit is None)

        wanted = self.show.get()
        rows = []

        for c in self.checks:
            if c.unit is None:
                tag, state = "no_unit", "Sin unidad"
            elif c.uploaded:
                tag, state = "uploaded", "Subida"
            else:
                tag, state = "pending", "Pendiente"

            if wanted != SHOW_ALL and wanted != {
                "pending": SHOW_PENDING,
                "uploaded": SHOW_UPLOADED,
                "no_unit": SHOW_NO_UNIT,
            }[tag]:
                continue

            r = c.receipt
            rows.append(
                (
                    (
                        r.receipt_number,
                        c.unit.name if c.unit else "—",
                        _format_date(r.previous_read),
                        _format_date(r.actual_read),
                        f"{r.used:n}",
                        state,
                    ),
                    tag,
                )
            )

        self.check_tree.delete(*self.check_tree.get_children())
        for values, tag in rows:
            self.check_tree.insert("", "end", values=values, tags=(tag,))

        self.check_var.set(
            f"Pendientes: {pending} · Subidas: {uploaded} · Sin unidad: {no_unit}"
            f" · Mostrando: {len(rows)}"
        )
