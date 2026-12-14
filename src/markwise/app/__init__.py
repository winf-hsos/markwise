"""The app window: the Svelte interface in a Windows WebView2 window, talking to the core through pywebview."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from .. import settings as user_settings
from .api import Api

STATIC = Path(__file__).parent / "static"
ICON = Path(__file__).parent / "markwise.ico"
DEV_URL = "http://localhost:5173"
APP_ID = "HochschuleOsnabrueck.Markwise"
# pywebview serves the interface on 127.0.0.1:42001 for every app that keeps Local Storage. With another pywebview
# app running (FLEX3 Light, 2026-12-14), Markwise's server could not start, and the window asked the other app for
# index.html: "404 Not Found". Markwise takes a port of its own; Local Storage belongs to the port, so it stays
# fixed as long as the port is free.
HTTP_PORT = 42817
PORT_TRIES = 10


def free_port(first: int = HTTP_PORT, tries: int = PORT_TRIES) -> int:
    """The first free port from `first` on; one the system picks when all `tries` are taken, for example by
    further Markwise windows, which then remember nothing from earlier starts."""
    import socket
    for port in range(first, first + tries):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
            try:
                probe.bind(("127.0.0.1", port))
            except OSError:
                continue
            return port
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def drop_page_cache(storage: Path) -> None:
    """Forget the pages WebView2 keeps from earlier starts. pywebview serves the interface on a fixed local port,
    and its "do not cache" header gets lost, so after an update the window could still show the old interface.
    The interface lies on this computer, so the cache gains nothing; what the pages remember (Local Storage)
    stays. A cache still in use by another window is left alone."""
    import shutil
    profile = storage / "EBWebView" / "Default"
    for name in ("Cache", "Code Cache"):
        shutil.rmtree(profile / name, ignore_errors=True)


def _mark_for_taskbar() -> None:
    """Pinned from the taskbar, the window should come back as Markwise, with its icon, and not as Python."""
    from .taskbar import mark_window
    try:
        mark_window(APP_ID, ICON)
    except Exception:  # never worth a window that does not open
        pass


def run(dev: bool = False, debug: bool = False) -> None:
    import webview  # imported here so that the command line works without a window toolkit

    index = STATIC / "index.html"
    if not dev and not index.exists():
        raise FileNotFoundError(f"the interface is not built: {index} is missing (run npm run build in frontend/)")
    if sys.platform == "win32":
        # Group the window under its own taskbar entry with the Markwise icon instead of Python's.
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)

    api = Api()
    api._window = webview.create_window(
        "Markwise", DEV_URL if dev else str(index), js_api=api,
        width=1320, height=860, min_size=(960, 640), background_color="#FFFFFF",
    )
    if sys.platform == "win32":
        api._window.events.shown += _mark_for_taskbar
    storage = user_settings.app_dir() / "webview"
    storage.mkdir(parents=True, exist_ok=True)
    drop_page_cache(storage)
    import threading
    from .. import updates
    threading.Thread(target=updates.clean_up, daemon=True).start()  # what the last update left next to the folder
    webview.start(debug=debug, private_mode=False, storage_path=str(storage), icon=str(ICON),
                  http_port=None if dev else free_port())
    if api._restarting:
        # The new version waits for this process to end; a thread still running (a preview, a scan) must not
        # keep it waiting.
        import os
        os._exit(0)


def start_menu_folder() -> Path:
    import os
    return Path(os.environ["APPDATA"]) / "Microsoft" / "Windows" / "Start Menu" / "Programs"


def create_shortcut(folder: Path | None = None) -> Path:
    """A Start menu entry that opens the window without a console: pythonw.exe -m markwise.app, or Markwise.exe in
    the installed app."""
    if sys.platform != "win32":
        raise OSError("the shortcut is for Windows only")
    folder = folder or start_menu_folder()
    folder.mkdir(parents=True, exist_ok=True)
    link = folder / "Markwise.lnk"
    frozen = getattr(sys, "frozen", False)
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    target = Path(sys.executable) if frozen or not pythonw.exists() else pythonw

    def ps(value: str) -> str:
        return "'" + value.replace("'", "''") + "'"

    script = (
        "$s = (New-Object -ComObject WScript.Shell).CreateShortcut(" + ps(str(link)) + ");"
        "$s.TargetPath = " + ps(str(target)) + ";"
        "$s.Arguments = " + ("''" if frozen else "'-m markwise.app'") + ";"
        "$s.WorkingDirectory = " + ps(str(Path.home())) + ";"
        "$s.IconLocation = " + ps(str(ICON)) + ";"
        "$s.Description = 'Markwise: Papierklausuren';"
        "$s.Save()"
    )
    subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script], check=True,
                   capture_output=True, text=True)
    return link
