"""Start menu shortcut to the GUI."""

import os
import re
import shutil
import subprocess
import sys
import sysconfig
from pathlib import Path

from suralis_sort.core.errors import SuralisSortError

_POWERSHELL = (
    "$ErrorActionPreference = 'Stop';"
    "$s = (New-Object -ComObject WScript.Shell).CreateShortcut($env:SHORTCUT_PATH);"
    "$s.TargetPath = $env:SHORTCUT_TARGET;"
    "$s.Save()"
)


def create_shortcut() -> Path:
    """Creates (or replaces) the start menu shortcut and returns its path."""
    name = "suralis-sort-gui"
    exe = shutil.which(name) or shutil.which(name, path=sysconfig.get_path("scripts"))

    if exe is None:
        raise SuralisSortError(f"No se encontró el ejecutable {name}.")

    exe = os.path.abspath(exe)

    try:
        if sys.platform == "win32":
            appdata = Path(os.environ["APPDATA"])
            path = appdata / "Microsoft/Windows/Start Menu/Programs/Suralis Sort.lnk"
            path.parent.mkdir(parents=True, exist_ok=True)
            # The paths go in the environment so PowerShell never parses them.
            subprocess.run(
                ["powershell", "-NoProfile", "-NonInteractive", "-Command", _POWERSHELL],
                env={**os.environ, "SHORTCUT_PATH": str(path), "SHORTCUT_TARGET": exe},
                check=True,
                capture_output=True,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        elif sys.platform == "linux":
            path = Path.home() / ".local/share/applications/suralis-sort.desktop"
            path.parent.mkdir(parents=True, exist_ok=True)
            # Escaping of the Exec key, as in the Desktop Entry Specification.
            arg = re.sub(r'(["`$\\])', r"\\\1", exe)
            arg = arg.replace("\\", "\\\\").replace("%", "%%")
            path.write_text(
                "[Desktop Entry]\n"
                "Type=Application\n"
                "Name=Suralis Sort\n"
                "Comment=Gestor de facturas de agua de Suralis\n"
                f'Exec="{arg}"\n'
                "Terminal=false\n"
                "Categories=Office;\n",
                encoding="utf-8",
            )
        else:
            raise SuralisSortError("Solo se admiten Windows y Linux.")
    except (OSError, subprocess.CalledProcessError) as e:
        raise SuralisSortError(f"No se pudo crear el acceso directo: {e}") from e

    return path
