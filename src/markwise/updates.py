"""Whether a newer Markwise has been released, and fetching it.

Markwise asks the public GitHub API for the releases of its repository. The request carries nothing about the
person or their exams, only what every web request carries (the address of the computer) and a User-Agent naming
Markwise and its version. Pre-releases count, since Markwise is published as one for now; drafts do not.

Markwise does not replace itself: a running program cannot overwrite its own files without a helper script, and
such a script writing into program files is what endpoint protection quarantines. `download` saves the ZIP of the
release into the Downloads folder and writes next to it a text file with the steps, with the folders of this
computer filled in, so that the steps are at hand after Markwise is closed.
"""

from __future__ import annotations

import json
import os
import re
import sys
import urllib.request
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Callable

from . import __version__

REPOSITORY = "winf-hsos/markwise"
RELEASES = f"https://api.github.com/repos/{REPOSITORY}/releases?per_page=20"
RELEASE_PAGES = f"https://github.com/{REPOSITORY}/releases"
TIMEOUT = 10  # seconds; without a connection the check simply finds nothing
CHUNK = 1 << 20
ZIP = re.compile(r"^Markwise-[\w.\-]+\.zip$", re.IGNORECASE)


class UpdateError(Exception):
    def __init__(self, code: str, message: str, **params):
        super().__init__(message)
        self.code, self.params = code, params


@dataclass
class Release:
    version: str
    tag: str
    name: str
    notes: str
    url: str  # the release page
    published: str
    prerelease: bool
    asset: str  # the file name of the ZIP
    asset_url: str
    size: int

    def to_dict(self) -> dict:
        return asdict(self)


def parse_version(text: str) -> tuple[int, ...] | None:
    """(0, 2, 0) for "v0.2.0" or "0.2.0"; None for anything else. A suffix such as "-beta" is left out."""
    found = re.match(r"^v?(\d+(?:\.\d+)*)", (text or "").strip())
    return tuple(int(n) for n in found.group(1).split(".")) if found else None


def _request(url: str) -> urllib.request.Request:
    return urllib.request.Request(url, headers={"User-Agent": f"Markwise/{__version__} (update check)",
                                                "Accept": "application/vnd.github+json"})


def fetch_releases() -> list[dict]:
    with urllib.request.urlopen(_request(RELEASES), timeout=TIMEOUT) as response:  # noqa: S310 (fixed https URL)
        return json.loads(response.read().decode("utf-8"))


def latest(releases: list[dict]) -> Release | None:
    """The release with the highest version that offers a Markwise ZIP; drafts are left out."""
    best: tuple[tuple[int, ...], Release] | None = None
    for raw in releases:
        version = parse_version(raw.get("tag_name", ""))
        asset = next((a for a in raw.get("assets", []) if ZIP.match(a.get("name", ""))), None)
        if raw.get("draft") or version is None or asset is None:
            continue
        release = Release(".".join(map(str, version)), raw.get("tag_name", ""), raw.get("name") or raw.get("tag_name", ""),
                          raw.get("body") or "", raw.get("html_url") or RELEASE_PAGES, raw.get("published_at") or "",
                          bool(raw.get("prerelease")), asset["name"], asset["browser_download_url"],
                          int(asset.get("size") or 0))
        if best is None or version > best[0]:
            best = (version, release)
    return best[1] if best else None


def check(current: str = __version__, fetch: Callable[[], list[dict]] | None = None) -> dict:
    """{current, latest, newer, error}: `error` is "offline" when GitHub could not be reached."""
    try:
        found = latest((fetch or fetch_releases)())
    except (OSError, ValueError) as exc:  # no connection, a proxy that refuses, an answer that is not JSON
        return {"current": current, "latest": None, "newer": False, "error": "offline", "detail": str(exc)[:200]}
    mine = parse_version(current) or (0,)
    newer = bool(found and (parse_version(found.version) or (0,)) > mine)
    return {"current": current, "latest": found.to_dict() if found else None, "newer": newer, "error": None}


# --- where things are ----------------------------------------------------------------------------


def program_folder() -> Path | None:
    """The folder of Markwise.exe when Markwise runs as the built program; None when it runs from the repository."""
    return Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else None


def downloads_folder() -> Path:
    """The person's Downloads folder, wherever Windows keeps it."""
    if sys.platform == "win32":
        try:
            import ctypes
            from ctypes import wintypes

            class GUID(ctypes.Structure):
                _fields_ = [("Data1", wintypes.DWORD), ("Data2", wintypes.WORD), ("Data3", wintypes.WORD),
                            ("Data4", ctypes.c_ubyte * 8)]

            downloads = GUID(0x374DE290, 0x123F, 0x4565, (ctypes.c_ubyte * 8)(0x91, 0x64, 0x39, 0xC4, 0x92, 0x5E, 0x46, 0x7B))
            path = ctypes.c_wchar_p()
            if ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(downloads), 0, None, ctypes.byref(path)) == 0:
                try:
                    return Path(path.value)
                finally:
                    ctypes.windll.ole32.CoTaskMemFree(path)
        except (OSError, AttributeError):
            pass
    return Path.home() / "Downloads"


# --- fetching ------------------------------------------------------------------------------------


def download(release: dict, folder: Path | None = None, progress: Callable[[int, int], None] | None = None,
             opener: Callable = urllib.request.urlopen, lang: str = "de") -> Path:
    """Save the release's ZIP into `folder` (the Downloads folder by default) and the steps next to it; the path of
    the ZIP. A ZIP that is there already with the right size is kept."""
    folder = folder or downloads_folder()
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / release["asset"]
    size = int(release.get("size") or 0)
    if not (target.exists() and size and target.stat().st_size == size):
        part = target.with_name(target.name + ".part")
        try:
            with opener(_request(release["asset_url"]), timeout=TIMEOUT) as response, open(part, "wb") as out:
                total = int(response.headers.get("Content-Length") or size or 0)
                done = 0
                while chunk := response.read(CHUNK):
                    out.write(chunk)
                    done += len(chunk)
                    if progress:
                        progress(done, total)
            if size and part.stat().st_size != size:
                raise UpdateError("update_incomplete", f"{part.name} has {part.stat().st_size} bytes, not {size}")
            os.replace(part, target)
        except OSError as exc:
            part.unlink(missing_ok=True)
            raise UpdateError("update_download", f"downloading {release['asset']} failed: {exc}") from None
        except UpdateError:
            part.unlink(missing_ok=True)
            raise
    steps_file(release, target, lang).write_text(steps(release, target, lang), encoding="utf-8-sig")
    return target


def steps_file(release: dict, zip_path: Path, lang: str = "de") -> Path:
    name = (f"Markwise {release['version']} - so aktualisieren.txt" if lang == "de"
            else f"Markwise {release['version']} - how to update.txt")
    return zip_path.with_name(name)


def steps(release: dict, zip_path: Path, lang: str = "de") -> str:
    """The steps to replace the program folder, with this computer's folders filled in."""
    program = program_folder()
    place = program.parent if program else None
    old = program.with_name(program.name + (" alt" if lang == "de" else " old")) if program else None
    if lang == "de":
        where = (f"Dein Markwise liegt in:\n   {program}\n" if program
                 else "Markwise läuft hier aus dem Repository; dort wird mit git pull aktualisiert.\n")
        return "\n".join([
            f"Markwise {release['version']} installieren", "",
            where,
            "1. Markwise schließen.", "",
            f"2. Den bisherigen Programmordner umbenennen, zum Beispiel in\n   {old or 'Markwise alt'}\n"
            "   (im Explorer: Rechtsklick auf den Ordner, „Umbenennen“).", "",
            f"3. Die heruntergeladene Datei\n   {zip_path}\n   mit Rechtsklick und „Alle extrahieren …“ entpacken. "
            f"Als Ziel\n   {place or '(den Ordner, in dem Markwise bisher lag)'}\n   eintragen. Dort entsteht wieder ein "
            "Ordner „Markwise“ mit Markwise.exe.", "",
            "4. Markwise.exe im neuen Ordner starten. Ein an die Taskleiste angeheftetes Markwise startet die neue "
            "Fassung, weil der Ordner gleich heißt. Meldet Windows „Der Computer wurde durch Windows geschützt“, "
            "auf „Weitere Informationen“ und dann „Trotzdem ausführen“ klicken.", "",
            "5. Läuft alles, den alten Ordner aus Schritt 2 löschen.", "",
            "Einstellungen, Fragenpools, Module und Klausuren bleiben dabei unberührt: sie liegen nicht im "
            "Programmordner, sondern in %APPDATA%\\Markwise und in den Ordnern, in denen du sie angelegt hast.", "",
            f"Was neu ist: {release['url']}", ""])
    where = (f"Your Markwise is in:\n   {program}\n" if program
             else "Markwise runs from the repository here; update it there with git pull.\n")
    return "\n".join([
        f"Installing Markwise {release['version']}", "",
        where,
        "1. Close Markwise.", "",
        f"2. Rename the current program folder, for example to\n   {old or 'Markwise old'}\n"
        "   (in Explorer: right-click the folder, “Rename”).", "",
        f"3. Unpack the downloaded file\n   {zip_path}\n   with a right-click and “Extract All …”. "
        f"Enter\n   {place or '(the folder Markwise was in so far)'}\n   as the destination. A folder “Markwise” "
        "with Markwise.exe appears there again.", "",
        "4. Start Markwise.exe in the new folder. A Markwise pinned to the taskbar starts the new version, since the "
        "folder has the same name. If Windows says “Windows protected your PC”, click “More info” and then "
        "“Run anyway”.", "",
        "5. When everything works, delete the old folder from step 2.", "",
        "Settings, question pools, modules and exams are not touched: they are not in the program folder but in "
        "%APPDATA%\\Markwise and in the folders where you created them.", "",
        f"What is new: {release['url']}", ""])
