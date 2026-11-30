"""The command line Windows keeps when the Markwise window is pinned to the taskbar."""

from __future__ import annotations

import sys

from markwise.app import taskbar


def test_run_from_python_the_pin_starts_the_app_without_a_console(monkeypatch, tmp_path):
    python = tmp_path / "Python Env" / "python.exe"
    python.parent.mkdir()
    python.write_bytes(b"")
    (python.parent / "pythonw.exe").write_bytes(b"")
    monkeypatch.setattr(sys, "executable", str(python))
    monkeypatch.delattr(sys, "frozen", raising=False)
    assert taskbar.relaunch_command() == f'"{python.parent / "pythonw.exe"}" -m markwise.app'


def test_the_frozen_app_pins_itself(monkeypatch, tmp_path):
    exe = tmp_path / "Markwise" / "Markwise.exe"
    monkeypatch.setattr(sys, "executable", str(exe))
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    assert taskbar.relaunch_command() == str(exe)
