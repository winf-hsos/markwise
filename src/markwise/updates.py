"""Whether a newer Markwise has been released, and fetching it.

Markwise asks the public GitHub API for the releases of its repository. The request carries nothing about the
person or their exams, only what every web request carries (the address of the computer) and a User-Agent naming
Markwise and its version. Pre-releases count, since Markwise is published as one for now; drafts do not.

Replacing itself ("Update now") works without a helper script, since a script writing into program files is what
endpoint protection quarantines; only Markwise.exe is ever started, and Python does the rest:

1. `fetch` saves the ZIP into the temporary folder and checks its size and, where GitHub gives one, its SHA-256.
2. `stage` unpacks it next to the program folder, as `<folder>.neu`; nothing of the running program is touched.
   Unpacked by Python, the files carry no mark of the web, so Windows asks nothing when they start.
3. `check_staged` runs the new Markwise.exe with `--selftest`; a version that cannot print or open its window
   never takes the place of one that can.
4. `hand_over` starts the new Markwise.exe with `--finish-update`, and the running Markwise closes.
5. `finish`, in the new program, waits until the old one has ended, moves the contents of the program folder to
   `<folder>.alt`, copies itself into the program folder (its own folder it cannot rename while it runs), deletes
   `<folder>.alt` and starts the program again. If anything fails, the old contents are put back and started. The
   program folder itself is never renamed, since Windows refuses that while a console or another program has it as
   its working folder.
6. At the next start `clean_up` removes `<folder>.neu`, and `take_report` tells the interface how it went.

The folder keeps its name and place, so a Markwise pinned to the taskbar starts the new version. Settings, pools and
exams are not in the program folder and are not touched. Where the folder cannot be written to, `download` still
saves the ZIP into the Downloads folder with a text file of the steps to do it by hand.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
import zipfile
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
    digest: str = ""  # "sha256:<hex>" where GitHub gives one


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
                          int(asset.get("size") or 0), str(asset.get("digest") or ""))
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


# --- replacing the program folder (see the module's docstring) --------------------------------------------------------

EXE = "Markwise.exe"
REPORT = "update-report.json"
SELFTEST_TIMEOUT = 300  # seconds; typesetting the test exam takes well under a minute
WAIT_TIMEOUT = 120  # seconds the new program waits for the old one to end


def staged_folder(program: Path) -> Path:
    return program.with_name(program.name + ".neu")


def old_folder(program: Path) -> Path:
    return program.with_name(program.name + ".alt")


def fetch(release: dict, progress: Callable[[int, int], None] | None = None,
          opener: Callable = urllib.request.urlopen, folder: Path | None = None) -> Path:
    """Save the release's ZIP into the temporary folder, checked against its size and SHA-256."""
    folder = folder or Path(tempfile.gettempdir()) / "Markwise-update"
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / release["asset"]
    size = int(release.get("size") or 0)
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
        digest = str(release.get("digest") or "")
        if digest.startswith("sha256:") and _sha256(part) != digest.split(":", 1)[1].lower():
            raise UpdateError("update_incomplete", f"{part.name} does not match its SHA-256 on GitHub")
        os.replace(part, target)
    except OSError as exc:
        part.unlink(missing_ok=True)
        raise UpdateError("update_download", f"downloading {release['asset']} failed: {exc}") from None
    except UpdateError:
        part.unlink(missing_ok=True)
        raise
    return target


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as source:
        while chunk := source.read(CHUNK):
            digest.update(chunk)
    return digest.hexdigest()


def stage(zip_path: Path, program: Path) -> Path:
    """Unpack the ZIP of a release next to the program folder, as `<folder>.neu` with Markwise.exe at its top."""
    staged = staged_folder(program)
    unpacked = program.with_name(program.name + ".neu-entpacken")
    try:
        for folder in (staged, unpacked):
            if folder.exists():
                shutil.rmtree(folder)
        with zipfile.ZipFile(zip_path) as archive:  # extractall keeps every name inside `unpacked`
            archive.extractall(unpacked)
        top = next((p.parent for p in sorted(unpacked.rglob(EXE), key=lambda p: len(p.parts))), None)
        if top is None:
            raise UpdateError("update_broken", f"{zip_path.name} holds no {EXE}")
        os.replace(top, staged)
    except (OSError, zipfile.BadZipFile) as exc:
        shutil.rmtree(staged, ignore_errors=True)
        raise UpdateError("update_place", f"unpacking next to {program} failed: {exc}", folder=program.parent) from None
    finally:
        shutil.rmtree(unpacked, ignore_errors=True)
    return staged


def check_staged(staged: Path, run: Callable = subprocess.run) -> str:
    """Run the new program's self-test; its first line, which starts with "ok". Raises when it does not."""
    with tempfile.TemporaryDirectory(prefix="markwise-selftest-") as folder:
        try:
            run([str(staged / EXE), "--selftest", folder], timeout=SELFTEST_TIMEOUT, check=False,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            report = (Path(folder) / "selftest.txt").read_text(encoding="utf-8")
        except (OSError, subprocess.SubprocessError) as exc:
            raise UpdateError("update_selftest", f"the self-test of the new version did not run: {exc}") from None
    if not report.startswith("ok"):
        raise UpdateError("update_selftest", "the self-test of the new version failed:\n" + report[:2000])
    return report.splitlines()[0]


def hand_over(staged: Path, program: Path, current: str = __version__, pid: int | None = None,
              start: Callable = subprocess.Popen) -> None:
    """Start the new program to put itself in place of `program` once this process (`pid`) has ended."""
    flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    start([str(staged / EXE), "--finish-update", str(program), "--after", str(pid or os.getpid()), "--from", current],
          cwd=str(staged.parent), creationflags=flags, close_fds=True)


def install(zip_path: Path, program: Path, current: str = __version__, pid: int | None = None,
            phase: Callable[[str], None] | None = None, run: Callable = subprocess.run,
            start: Callable = subprocess.Popen) -> Path:
    """Unpack, test and hand over: everything the running program does. It should end right afterwards."""
    (phase or (lambda name: None))("unpack")
    staged = stage(zip_path, program)
    (phase or (lambda name: None))("check")
    try:
        check_staged(staged, run)
    except UpdateError:
        shutil.rmtree(staged, ignore_errors=True)
        raise
    (phase or (lambda name: None))("restart")
    hand_over(staged, program, current, pid, start)
    return staged


def _wait_for_end(pid: int, timeout: float) -> bool:
    """Whether the process `pid` has ended within `timeout` seconds."""
    if sys.platform == "win32":
        import ctypes
        synchronize = 0x00100000
        handle = ctypes.windll.kernel32.OpenProcess(synchronize, False, pid)
        if not handle:
            return True  # gone already
        try:
            return ctypes.windll.kernel32.WaitForSingleObject(handle, int(timeout * 1000)) == 0
        finally:
            ctypes.windll.kernel32.CloseHandle(handle)
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        try:
            os.kill(pid, 0)
        except OSError:
            return True
        time.sleep(0.2)
    return False


def _retry(action: Callable[[], object], tries: int = 20, pause: float = 0.5) -> None:
    """Virus scanners and the search index hold files open for a moment after a program ends."""
    for attempt in range(tries):
        try:
            action()
            return
        except OSError:
            if attempt == tries - 1:
                raise
            time.sleep(pause)


def write_report(report: dict, home: Path | None = None) -> None:
    from .settings import app_dir
    folder = home or app_dir()
    folder.mkdir(parents=True, exist_ok=True)
    (folder / REPORT).write_text(json.dumps(report, ensure_ascii=False), encoding="utf-8")


def take_report(home: Path | None = None) -> dict | None:
    """How the last update went, once: {from, to, ok, error}; None when there was none."""
    from .settings import app_dir
    path = (home or app_dir()) / REPORT
    try:
        report = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    path.unlink(missing_ok=True)
    return report


def finish(program: Path, after: int, previous: str, me: Path | None = None, start: Callable | None = None,
           home: Path | None = None, wait: float = WAIT_TIMEOUT) -> dict:
    """Put this program (the folder `me`, normally `<program>.neu`) in place of the contents of `program` once the
    process `after` has ended, and start it; on failure put the old contents back and start them. Returns the report
    it leaves.

    The folder itself stays where it is and is never renamed: Windows refuses that while any program has it as its
    working folder, a console opened there for instance. Only what is in it moves to `<program>.alt`."""
    me = me or Path(sys.executable).resolve().parent
    old = old_folder(program)
    start = start or (lambda exe: subprocess.Popen([str(exe)], cwd=str(exe.parent), close_fds=True,
                                                   creationflags=getattr(subprocess, "DETACHED_PROCESS", 0)))
    report = {"from": previous, "to": __version__, "ok": False, "error": ""}
    ended, moved, copying = False, [], False
    try:
        if not _wait_for_end(after, wait):
            raise UpdateError("update_busy", f"Markwise {previous} did not end within {wait:.0f} seconds")
        ended = True
        if old.exists():
            _retry(lambda: shutil.rmtree(old))
        old.mkdir()
        for child in sorted(program.iterdir()):
            _retry(lambda child=child: os.rename(child, old / child.name))
            moved.append(child.name)
        copying = True
        shutil.copytree(me, program, dirs_exist_ok=True)
        report["ok"] = True
    except (OSError, UpdateError) as exc:
        report["error"] = str(exc)
        try:
            if copying:  # everything old has moved out, so what is in the folder now is a part of the new version
                for child in list(program.iterdir()):
                    shutil.rmtree(child) if child.is_dir() and not child.is_symlink() else child.unlink()
            for name in moved:
                _retry(lambda name=name: os.rename(old / name, program / name))
            if old.exists():
                old.rmdir()
        except OSError as again:
            report["error"] += f"; putting the old version back failed as well: {again}"
    if report["ok"]:
        shutil.rmtree(old, ignore_errors=True)
    write_report(report, home)
    # Started again, the new version or the old one put back, only once the old program has ended: with it still
    # running, a second window would only confuse.
    if ended and (program / EXE).exists() and not os.environ.get("MARKWISE_UPDATE_NO_START"):
        start(program / EXE)
    return report


def command(argv: list[str]) -> int | None:
    """Carry out the update's own start parameters of Markwise.exe, as `hand_over` passes them; the exit code, or
    None when `argv` holds none of them.

    `--install-zip <zip>` puts the release in the ZIP in place of this program, as "Update now" does after the
    download; `--finish-update <program folder> --after <pid> --from <version>` is how the new program, started from
    `<folder>.neu`, takes the place of the old one."""
    args = argv[1:]
    if args[:1] == ["--finish-update"] and len(args) == 6 and args[2] == "--after" and args[4] == "--from":
        finish(Path(args[1]), int(args[3]), args[5])
        return 0
    if args[:1] == ["--install-zip"] and len(args) == 2:
        program = program_folder()
        try:
            if program is None:
                raise UpdateError("update_repo", "--install-zip works in the built program only")
            install(Path(args[1]).resolve(), program)
        except UpdateError as exc:
            write_report({"from": __version__, "to": "", "ok": False, "error": str(exc)})
            return 1
        return 0
    return None


def clean_up(program: Path | None = None, tries: int = 30) -> None:
    """Remove what an update left next to the program folder; the folder it came from may still be ending."""
    program = program or program_folder()
    if program is None:
        return
    for folder in (staged_folder(program), old_folder(program)):
        if folder.exists():
            try:
                _retry(lambda folder=folder: shutil.rmtree(folder), tries=tries, pause=1.0)
            except OSError:
                pass  # the next start tries again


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
