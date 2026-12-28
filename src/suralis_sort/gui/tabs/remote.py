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
from suralis_sort.core.remote import GEConnection, GEConnectionError, pull_units
from suralis_sort.gui.tabs.base import Tab
from suralis_sort.gui.widgets import fill, make_tree

if TYPE_CHECKING:
    from suralis_sort.gui.app import App


def _format_date(value: datetime | None) -> str:
    return "Sin fecha" if value is None else value.strftime("%d-%m-%Y")


class RemoteTab(Tab):
    def __init__(self, parent: tk.Misc, app: "App") -> None:
        super().__init__(parent, app, padding=12)
        self.units: dict[str, int] = {}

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
        cons.pack(fill="both", expand=True)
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

    def refresh(self) -> None:
        with get_db() as db:
            # Unit names may repeat, so the ID is part of the label.
            self.units = {f"{u.id} - {u.name}": u.id for u in db.get_units()}
        self.unit["values"] = list(self.units)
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
