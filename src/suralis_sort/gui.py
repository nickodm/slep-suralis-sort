"""Interfaz gráfica (tkinter) de suralis-sort. Equivalente a `cli.py`."""

import gc
import locale
import tkinter as tk
import traceback
import zipfile
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from suralis_sort import GITHUB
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


def _save_xlsx(
    title: str,
    headers: list[str],
    rows: list[list],
    date_columns: tuple[str, ...] = (),
) -> Path | None:
    """Pide una ruta y guarda las filas en un archivo Excel. Devuelve la ruta."""
    path = filedialog.asksaveasfilename(
        title="Exportar a Excel",
        defaultextension=".xlsx",
        filetypes=[("Excel", "*.xlsx")],
    )
    if not path:
        return None

    from openpyxl import Workbook

    wb = Workbook()
    ws = wb.active
    ws.title = title
    ws.append(headers)
    for row in rows:
        ws.append(row)

    for column in ws.columns:
        if column[0].value in date_columns:
            for cell in column[1:]:
                cell.number_format = "DD-MM-YYYY"
        ws.column_dimensions[column[0].column_letter].width = (
            max(len(str(c.value or "")) for c in column) + 2
        )

    try:
        wb.save(path)
    except OSError as e:
        messagebox.showerror("Error", f"No se pudo escribir el archivo: {e}")
        return None
    return Path(path)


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
    HEADERS = [
        "ID Unidad",
        "Nombre Unidad",
        "Dirección Unidad",
        "Cantidad Facturas",
        "Consumo Total (m3)",
    ]

    def __init__(self, parent: tk.Misc, app: "App") -> None:
        super().__init__(parent, padding=8)
        self.app = app

        bar = ttk.Frame(self)
        bar.pack(fill="x", pady=(0, 6))
        ttk.Button(bar, text="Exportar a Excel…", command=self.export).pack(
            side="left"
        )

        self.tree = _make_tree(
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
        _fill(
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
        path = _save_xlsx("Resumen", self.HEADERS, rows)
        if path:
            messagebox.showinfo("Exportar", f"Resumen exportado a {path}")


class PeriodTab(ttk.Frame, UnitsMixin):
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
        super().__init__(parent, padding=8)
        self.app = app
        self.units = {}

        bar = ttk.Frame(self)
        bar.pack(fill="x", pady=(0, 6))
        ttk.Label(bar, text="Unidad:").pack(side="left")
        self.unit_var = tk.StringVar(value=ALL_UNITS)
        self.unit_combo = ttk.Combobox(
            bar, textvariable=self.unit_var, state="readonly", width=40
        )
        self.unit_combo.pack(side="left", padx=4)
        self.unit_combo.bind("<<ComboboxSelected>>", lambda _e: self.refresh())
        ttk.Button(bar, text="Exportar a Excel…", command=self.export).pack(
            side="right"
        )

        self.tree = _make_tree(self, [(h, 120) for h in self.HEADERS])

    def _rows(self) -> list:
        selected = self.unit_var.get()
        unit_arg = None if selected == ALL_UNITS else self.units[selected]
        with get_db() as db:
            return list(db.get_receipts_by_period(unit_arg))

    def refresh(self) -> None:
        names = [ALL_UNITS] + [u.name for u in self.load_units()]
        self.unit_combo["values"] = names
        if self.unit_var.get() not in names:
            self.unit_var.set(ALL_UNITS)

        _fill(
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
        path = _save_xlsx(
            "Resumen por período",
            self.HEADERS,
            rows,
            date_columns=("Lectura Anterior", "Lectura Actual"),
        )
        if path:
            messagebox.showinfo("Exportar", f"Resumen exportado a {path}")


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
            ("Por período", PeriodTab),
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
        file_menu.add_command(
            label="Ir a Gestiona Energía", command=self.open_gestiona_energia
        )
        file_menu.add_separator()
        file_menu.add_command(label="Exportar…", command=self.export_data)
        file_menu.add_command(label="Importar…", command=self.import_data)
        file_menu.add_separator()
        file_menu.add_command(label="Actualizar", command=self.refresh_all)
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

    def export_data(self) -> None:
        conf = get_config()

        if not conf.db_path.exists() and not conf.saves_dir.exists():
            messagebox.showwarning(
                "Exportar",
                "No hay nada que exportar: no existe la base de datos ni boletas.",
            )
            return

        path = filedialog.asksaveasfilename(
            title="Exportar base de datos y boletas",
            initialfile="suralis-sort-export.zip",
            defaultextension=".zip",
            filetypes=[("ZIP", "*.zip")],
        )
        if not path:
            return

        pdf_count = 0
        try:
            with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
                if conf.db_path.exists():
                    zf.write(conf.db_path, "database.sqlite3")

                if conf.saves_dir.exists():
                    for file in sorted(conf.saves_dir.rglob("*")):
                        if file.is_file():
                            zf.write(
                                file, Path("saves") / file.relative_to(conf.saves_dir)
                            )
                            pdf_count += 1
        except OSError as e:
            messagebox.showerror("Error", f"No se pudo escribir el archivo: {e}")
            return

        messagebox.showinfo(
            "Exportar",
            f"Exportados la base de datos y {pdf_count} archivos de boletas a {path}",
        )

    def import_data(self) -> None:
        path = filedialog.askopenfilename(
            title="Importar base de datos y boletas",
            filetypes=[("ZIP", "*.zip")],
        )
        if not path:
            return

        conf = get_config()

        try:
            zf = zipfile.ZipFile(path)
        except (zipfile.BadZipFile, OSError):
            messagebox.showerror("Error", "El archivo no es un ZIP válido.")
            return

        with zf:
            if "database.sqlite3" not in zf.namelist():
                messagebox.showerror(
                    "Error", "El ZIP no contiene una base de datos (database.sqlite3)."
                )
                return

            saves_root = conf.saves_dir.resolve()
            pdfs: list[tuple[zipfile.ZipInfo, Path]] = []

            for info in zf.infolist():
                if info.is_dir() or not info.filename.startswith("saves/"):
                    continue

                dest = (conf.saves_dir / info.filename.removeprefix("saves/")).resolve()

                if not dest.is_relative_to(saves_root):
                    messagebox.showerror(
                        "Error", f"Ruta insegura en el ZIP: {info.filename}"
                    )
                    return

                pdfs.append((info, dest))

            if conf.db_path.exists() and not messagebox.askyesno(
                "Importar",
                "Esto REEMPLAZARÁ la base de datos actual. ¿Continuar?",
                icon="warning",
                default="no",
            ):
                return

            # Libera conexiones abiertas para poder reemplazar el archivo (Windows).
            gc.collect()

            try:
                conf.db_path.parent.mkdir(parents=True, exist_ok=True)
                conf.db_path.write_bytes(zf.read("database.sqlite3"))

                for info, dest in pdfs:
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    dest.write_bytes(zf.read(info))
            except OSError as e:
                messagebox.showerror("Error", f"No se pudo importar: {e}")
                return

        self.refresh_all()
        messagebox.showinfo(
            "Importar",
            f"Importados la base de datos y {len(pdfs)} archivos de boletas.",
        )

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
