"""Widgets and helpers shared across the GUI."""

import tkinter as tk
from collections.abc import Callable
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from typing import cast

from suralis_sort.core.db import get_db

ALL_UNITS = "Todas"


def make_tree(
    parent: tk.Misc, columns: list[tuple[str, int]], height: int = 15
) -> ttk.Treeview:
    """Creates a Treeview with a vertical scrollbar, packed inside its own frame.

    Args:
        parent: Widget that contains the frame.
        columns: A (heading, width in pixels) pair for each column.
        height: Number of visible rows.

    Returns:
        The Treeview, already packed.
    """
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


def fill(tree: ttk.Treeview, rows: list[tuple]) -> None:
    tree.delete(*tree.get_children())
    for row in rows:
        tree.insert("", "end", values=row)


def save_xlsx(
    title: str,
    headers: list[str],
    rows: list[list],
    date_columns: tuple[str, ...] = (),
) -> Path | None:
    """Asks for a path and saves the rows to an Excel file.

    Args:
        title: Name of the worksheet.
        headers: Column titles.
        rows: Cell values, one list per row.
        date_columns: Headers of the columns to format as dates.

    Returns:
        The path of the saved file, or None if the user cancelled or the file
        could not be written.
    """
    path = filedialog.asksaveasfilename(
        title="Exportar a Excel",
        defaultextension=".xlsx",
        filetypes=[("Excel", "*.xlsx")],
    )
    if not path:
        return None

    from openpyxl import Workbook
    from openpyxl.utils import get_column_letter
    from openpyxl.worksheet.worksheet import Worksheet

    wb = Workbook()
    ws = cast(Worksheet, wb.active)
    ws.title = title
    ws.append(headers)
    for row in rows:
        ws.append(row)

    for i, column in enumerate(ws.columns, 1):
        if column[0].value in date_columns:
            for cell in column[1:]:
                cell.number_format = "DD-MM-YYYY"
        ws.column_dimensions[get_column_letter(i)].width = (
            max(len(str(c.value or "")) for c in column) + 2
        )

    try:
        wb.save(path)
    except OSError as e:
        messagebox.showerror("Error", f"No se pudo escribir el archivo: {e}")
        return None
    return Path(path)


class LogBox(ttk.Frame):
    """Read-only text box for messages."""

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


class UnitFilter(ttk.Frame):
    """Unit selector, with an option to choose all units."""

    def __init__(self, parent: tk.Misc, on_change: Callable[[], None]) -> None:
        super().__init__(parent)
        self.units: dict[str, int] = {}
        ttk.Label(self, text="Unidad:").pack(side="left")
        self.var = tk.StringVar(value=ALL_UNITS)
        self.combo = ttk.Combobox(
            self, textvariable=self.var, state="readonly", width=40
        )
        self.combo.pack(side="left", padx=4)
        self.combo.bind("<<ComboboxSelected>>", lambda _e: on_change())

    def reload(self) -> None:
        with get_db() as db:
            self.units = {u.name: u.id for u in db.get_units()}
        names = [ALL_UNITS, *self.units]
        self.combo["values"] = names
        if self.var.get() not in names:
            self.var.set(ALL_UNITS)

    @property
    def unit_id(self) -> int | None:
        """ID of the selected unit, or None if all units are selected."""
        selected = self.var.get()
        return None if selected == ALL_UNITS else self.units[selected]
