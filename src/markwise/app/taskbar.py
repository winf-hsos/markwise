"""How Windows pins the Markwise window to the taskbar.

Pinning a running window makes Windows write the pinned shortcut itself, from the window's process: for Markwise
run from Python that is `pythonw.exe` without arguments, with Python's icon, a pin that does not even start
Markwise. Windows takes name, icon and command line from the window instead when the window carries the
"relaunch" properties of the shell (System.AppUserModel.RelaunchCommand and its siblings). They are set here on the
window itself, in this process, through SHGetPropertyStoreForWindow; Markwise writes no shortcut and starts no
script for it.
"""

from __future__ import annotations

import ctypes
import os
import subprocess
import sys
import uuid
from ctypes import POINTER, Structure, WINFUNCTYPE, byref, c_long, c_ubyte, c_ulong, c_ushort, c_void_p, c_wchar_p
from pathlib import Path

NAME = "Markwise"
_FMTID = "9F4C2855-9F79-4B39-A8D0-E1D42DE1D5F3"  # the System.AppUserModel properties
_RELAUNCH_COMMAND, _RELAUNCH_ICON, _RELAUNCH_NAME, _ID = 2, 3, 4, 5
_IID_PROPERTY_STORE = "886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99"
_VT_LPWSTR = 31


def relaunch_command() -> str:
    """The command line that starts Markwise again: the program itself when frozen, else Python's windowless
    interpreter with the app module, so that no console opens."""
    if getattr(sys, "frozen", False):
        return subprocess.list2cmdline([sys.executable])
    python = Path(sys.executable)
    windowless = python.with_name("pythonw.exe")
    return subprocess.list2cmdline([str(windowless if windowless.exists() else python), "-m", "markwise.app"])


class _GUID(Structure):
    _fields_ = [("data1", c_ulong), ("data2", c_ushort), ("data3", c_ushort), ("data4", c_ubyte * 8)]

    @classmethod
    def of(cls, text: str) -> "_GUID":
        return cls.from_buffer_copy(uuid.UUID(text).bytes_le)


class _PROPERTYKEY(Structure):
    _fields_ = [("fmtid", _GUID), ("pid", c_ulong)]


class _PROPVARIANT(Structure):  # only the string case: 8 bytes of type and padding, then the pointer
    _fields_ = [("vt", c_ushort), ("reserved1", c_ushort), ("reserved2", c_ushort), ("reserved3", c_ushort),
                ("value", c_wchar_p), ("padding", c_void_p)]


def _windows_of_this_process(title: str) -> list[int]:
    user32 = ctypes.windll.user32
    found: list[int] = []
    pid = os.getpid()

    @WINFUNCTYPE(ctypes.c_bool, c_void_p, c_void_p)
    def visit(hwnd, _):
        owner = c_ulong()
        user32.GetWindowThreadProcessId(c_void_p(hwnd), byref(owner))
        if owner.value == pid:
            buffer = ctypes.create_unicode_buffer(256)
            user32.GetWindowTextW(c_void_p(hwnd), buffer, 256)
            if buffer.value == title:
                found.append(hwnd)
        return True

    user32.EnumWindows(visit, None)
    return found


def mark_window(app_id: str, icon: Path, title: str = NAME) -> bool:
    """Give the app window of this process the relaunch properties; False if it was not found or Windows refused."""
    if sys.platform != "win32":
        return False
    ctypes.windll.ole32.CoInitialize(None)
    shell32 = ctypes.windll.shell32
    shell32.SHGetPropertyStoreForWindow.argtypes = [c_void_p, POINTER(_GUID), POINTER(c_void_p)]
    shell32.SHGetPropertyStoreForWindow.restype = c_long
    marked = False
    for hwnd in _windows_of_this_process(title):
        store = c_void_p()
        if shell32.SHGetPropertyStoreForWindow(hwnd, byref(_GUID.of(_IID_PROPERTY_STORE)), byref(store)) != 0:
            continue
        table = ctypes.cast(ctypes.cast(store, POINTER(c_void_p))[0], POINTER(c_void_p))
        set_value = WINFUNCTYPE(c_long, c_void_p, POINTER(_PROPERTYKEY), POINTER(_PROPVARIANT))(table[6])
        release = WINFUNCTYPE(c_ulong, c_void_p)(table[2])
        try:
            # The relaunch properties first: Windows reads them when the ID arrives, and ignores them without it.
            values = [(_RELAUNCH_COMMAND, relaunch_command()), (_RELAUNCH_NAME, title),
                      (_RELAUNCH_ICON, f"{icon},0"), (_ID, app_id)]
            results = []
            for pid, text in values:
                variant = _PROPVARIANT(vt=_VT_LPWSTR, value=text)
                results.append(set_value(store, byref(_PROPERTYKEY(_GUID.of(_FMTID), pid)), byref(variant)))
            marked = marked or all(r == 0 for r in results)
        finally:
            release(store)
    return marked
