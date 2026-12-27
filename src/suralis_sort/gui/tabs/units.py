"""Units tab."""

import tkinter as tk
from tkinter import ttk
from typing import TYPE_CHECKING

from suralis_sort.core.db import get_db
from suralis_sort.gui.tabs.base import Tab
from suralis_sort.gui.widgets import fill, make_tree

if TYPE_CHECKING:
    from suralis_sort.gui.app import App


class UnitsTab(Tab):
    def __init__(self, parent: tk.Misc, app: "App") -> None:
        super().__init__(parent, app)
        self.tree = make_tree(self, [("ID", 60), ("Nombre", 220), ("Dirección", 340)])
        self.count_var = tk.StringVar()
        ttk.Label(self, textvariable=self.count_var).pack(anchor="w", pady=4)

    def refresh(self) -> None:
        with get_db() as db:
            units = list(db.get_units())
        fill(self.tree, [(str(u.id), u.name, u.address) for u in units])
        self.count_var.set(f"Total unidades: {len(units)}")
