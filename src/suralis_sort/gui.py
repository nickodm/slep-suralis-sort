"""Interfaz gráfica (tkinter) de suralis-sort. Equivalente a `cli.py`."""

import locale
import tkinter as tk
import traceback
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from suralis_sort.core import saves
from suralis_sort.core.config import config_file_path, get_config
from suralis_sort.core.db import get_db
from suralis_sort.core.errors import (
    ConfigError,
    ReceiptOutOfRangeError,
    RepeatedReceiptError,
    SuralisSortError,
    UnitNotFoundError,
)
from suralis_sort.core.parser import read_dir_all, read_pdf_all

ALL_UNITS = "Todas"


def _setup_locale() -> None:
    try:
        locale.setlocale(locale.LC_ALL, "es_CL.UTF-8")
    except locale.Error:
        pass


def _make_tree(
    parent: tk.Misc, columns: list[tuple[str, int]], height: int = 15
) -> ttk.Treeview:
    """Crea un Treeview con scrollbar vertical dentro de un frame; devuelve el tree."""
    frame = ttk.Frame(parent)
    frame.pack(fill="both", expand=True)

    tree = ttk.Treeview(
        frame, columns=[c[0] for c in columns], show="headings", height=height
    )
    for name, width in columns:
        tree.heading(name, text=name)
        tree.column(name, width=width, anchor="w")

    scroll = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
    tree.configure(yscrollcommand=scroll.set)
    tree.pack(side="left", fill="both", expand=True)
    scroll.pack(side="right", fill="y")
    return tree


def _fill(tree: ttk.Treeview, rows: list[tuple]) -> None:
    tree.delete(*tree.get_children())
    for row in rows:
        tree.insert("", "end", values=row)


class LogBox(ttk.Frame):
    """Cuadro de texto de solo lectura para mensajes."""

    def __init__(self, parent: tk.Misc, height: int = 8) -> None:
        super().__init__(parent)
        self.text = tk.Text(self, height=height, state="disabled", wrap="word")
        scroll = ttk.Scrollbar(self, orient="vertical", command=self.text.yview)
        self.text.configure(yscrollcommand=scroll.set)
        self.text.tag_configure("error", foreground="#b00020")
        self.text.tag_configure("ok", foreground="#1b7f2a")
        self.text.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")

    def write(self, msg: str, tag: str | None = None) -> None:
        self.text.configure(state="normal")
        self.text.insert("end", msg + "\n", tag)
        self.text.see("end")
        self.text.configure(state="disabled")
        self.text.update_idletasks()

    def clear(self) -> None:
        self.text.configure(state="normal")
        self.text.delete("1.0", "end")
        self.text.configure(state="disabled")


class UnitsMixin:
    """Utilidades para mantener un mapa nombre -> unidad."""

    units: dict[str, int]

    def load_units(self) -> list:
        with get_db() as db:
            units = list(db.get_units())
        self.units = {u.name: u.id for u in units}
        return units


class ReceiptsTab(ttk.Frame, UnitsMixin):
    def __init__(self, parent: tk.Misc, app: "App") -> None:
        super().__init__(parent, padding=8)
        self.app = app
        self.units = {}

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
        ttk.Label(filt, text="Unidad:").pack(side="left")
        self.unit_var = tk.StringVar(value=ALL_UNITS)
        self.unit_combo = ttk.Combobox(
            filt, textvariable=self.unit_var, state="readonly", width=40
        )
        self.unit_combo.pack(side="left", padx=4)
        self.unit_combo.bind("<<ComboboxSelected>>", lambda _e: self.refresh())
        ttk.Button(filt, text="Actualizar", command=self.app.refresh_all).pack(
            side="left"
        )

        self.tree = _make_tree(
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
        units = self.load_units()
        names = [ALL_UNITS] + [u.name for u in units]
        self.unit_combo["values"] = names
        if self.unit_var.get() not in names:
            self.unit_var.set(ALL_UNITS)

        selected = self.unit_var.get()
        unit_arg = None if selected == ALL_UNITS else self.units[selected]

        with get_db() as db:
            receipts = list(db.get_receipts(unit_arg))

        _fill(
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
        added = all_ = out_of_range = repeated = no_unit = 0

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
            row_count = db.delete_all_receipts()
            file_count = saves.clear()

        msg = (
            f"Se han eliminado {row_count} facturas de la base de datos, "
            f"y {file_count} de los PDF guardados."
        )
        self.log.clear()
        self.log.write(msg)
        self.app.refresh_all()


class SummaryTab(ttk.Frame):
    def __init__(self, parent: tk.Misc, app: "App") -> None:
        super().__init__(parent, padding=8)
        self.tree = _make_tree(
            self,
            [
                ("ID Unidad", 80),
                ("Nombre Unidad", 200),
                ("Dirección Unidad", 260),
                ("Cantidad Facturas", 120),
                ("Consumo Total (m3)", 130),
            ],
        )

    def refresh(self) -> None:
        with get_db() as db:
            rows = [
                (
                    str(r.unit.id),
                    r.unit.name,
                    r.unit.address,
                    f"{r.count:n}",
                    f"{r.used:n}",
                )
                for r in db.get_receipt_count_by_unit()
            ]
        _fill(self.tree, rows)


class UnitsTab(ttk.Frame):
    def __init__(self, parent: tk.Misc, app: "App") -> None:
        super().__init__(parent, padding=8)
        self.tree = _make_tree(
            self, [("ID", 60), ("Nombre", 220), ("Dirección", 340)]
        )
        self.count_var = tk.StringVar()
        ttk.Label(self, textvariable=self.count_var).pack(anchor="w", pady=4)

    def refresh(self) -> None:
        with get_db() as db:
            units = list(db.get_units())
        _fill(self.tree, [(str(u.id), u.name, u.address) for u in units])
        self.count_var.set(f"Total unidades: {len(units)}")


class ClientsMetersTab(ttk.Frame, UnitsMixin):
    def __init__(self, parent: tk.Misc, app: "App") -> None:
        super().__init__(parent, padding=12)
        self.app = app
        self.units = {}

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
        units = self.load_units()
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


class ConfigTab(ttk.Frame):
    def __init__(self, parent: tk.Misc, app: "App") -> None:
        super().__init__(parent, padding=12)
        self.app = app

        self.info = tk.StringVar()
        ttk.Label(self, textvariable=self.info, justify="left").pack(anchor="w")

        bar = ttk.Frame(self)
        bar.pack(anchor="w", pady=10)
        ttk.Button(
            bar, text="Escribir valores predeterminados", command=self.write_defaults
        ).pack(side="left")
        ttk.Button(bar, text="Eliminar archivo de configuración", command=self.drop).pack(
            side="left", padx=6
        )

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
        self.log.write("Se ha escrito el archivo de configuración predeterminado.", "ok")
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


class App(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        from suralis_sort import VERSION

        self.title(f"Suralis Sort {VERSION}")
        self.geometry("900x620")
        self.minsize(720, 480)

        nb = ttk.Notebook(self)
        nb.pack(fill="both", expand=True)

        self.tabs: list = []
        for label, cls in (
            ("Facturas", ReceiptsTab),
            ("Resumen", SummaryTab),
            ("Unidades", UnitsTab),
            ("Clientes y medidores", ClientsMetersTab),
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
        file_menu.add_command(label="Actualizar", command=self.refresh_all)
        file_menu.add_separator()
        file_menu.add_command(label="Salir", command=self.destroy)
        menubar.add_cascade(label="Archivo", menu=file_menu)

        help_menu = tk.Menu(menubar, tearoff=False)
        help_menu.add_command(label="Versión", command=self.show_version)
        menubar.add_cascade(label="Ayuda", menu=help_menu)

        self.config(menu=menubar)

    def show_version(self) -> None:
        from suralis_sort import VERSION

        messagebox.showinfo("Versión", f"Suralis Sort versión {VERSION}")

    def refresh_all(self) -> None:
        for tab in self.tabs:
            try:
                tab.refresh()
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


if __name__ == "__main__":
    raise SystemExit(run())
