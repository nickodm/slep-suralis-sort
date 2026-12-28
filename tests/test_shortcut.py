from pathlib import Path

import pytest

from suralis_sort.core import shortcut
from suralis_sort.core.errors import SuralisSortError


def test_linux(monkeypatch, tmp_path):
    monkeypatch.setattr(shortcut.sys, "platform", "linux")
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    monkeypatch.setattr(shortcut.shutil, "which", lambda *a, **k: "/a b/$x%/gui")

    path = shortcut.create_shortcut()

    assert path == tmp_path / ".local/share/applications/suralis-sort.desktop"
    assert 'Exec="/a b/\\\\$x%%/gui"\n' in path.read_text()


def test_windows(monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr(shortcut.sys, "platform", "win32")
    monkeypatch.setenv("APPDATA", str(tmp_path))
    monkeypatch.setattr(shortcut.shutil, "which", lambda *a, **k: "/bin/gui.exe")
    monkeypatch.setattr(shortcut.subprocess, "run", lambda *a, **k: calls.append(k))

    path = shortcut.create_shortcut()

    assert path == tmp_path / "Microsoft/Windows/Start Menu/Programs/Suralis Sort.lnk"
    assert calls[0]["env"]["SHORTCUT_PATH"] == str(path)
    assert calls[0]["env"]["SHORTCUT_TARGET"].endswith("gui.exe")


def test_missing_executable(monkeypatch):
    monkeypatch.setattr(shortcut.shutil, "which", lambda *a, **k: None)

    with pytest.raises(SuralisSortError):
        shortcut.create_shortcut()
