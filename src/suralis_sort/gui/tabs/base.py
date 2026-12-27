"""Base class for the tabs."""

import tkinter as tk
from abc import ABC, abstractmethod
from tkinter import ttk
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from suralis_sort.gui.app import App


class Tab(ttk.Frame, ABC):
    def __init__(self, parent: tk.Misc, app: "App", padding: int = 8) -> None:
        super().__init__(parent, padding=padding)
        self.app = app

    @abstractmethod
    def refresh(self) -> None:
        """Reloads the data shown by the tab."""
