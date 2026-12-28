"""Export and import of the database and receipts."""

import gc
import zipfile
from collections.abc import Callable
from pathlib import Path
from tkinter import filedialog, messagebox

from suralis_sort.core.config import get_config
from suralis_sort.core.db import check_backup


def export_data() -> None:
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
                        zf.write(file, Path("saves") / file.relative_to(conf.saves_dir))
                        pdf_count += 1
    except OSError as e:
        messagebox.showerror("Error", f"No se pudo escribir el archivo: {e}")
        return

    messagebox.showinfo(
        "Exportar",
        f"Exportados la base de datos y {pdf_count} archivos de boletas a {path}",
    )


def import_data(on_done: Callable[[], None]) -> None:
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

        check_backup(zf.read("database.sqlite3"))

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

    on_done()
    messagebox.showinfo(
        "Importar",
        f"Importados la base de datos y {len(pdfs)} archivos de boletas.",
    )
