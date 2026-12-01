"""Build the Markwise installer for another computer.

    python tools\\build_installer.py [--skip-frontend] [--no-setup] [--zip]

1. builds the interface (npm run build in frontend/), unless --skip-frontend;
2. builds the app with PyInstaller into dist\\Markwise (Markwise.exe and its libraries);
3. with --zip, adds "Bitte zuerst lesen.txt" and packs the folder into dist\\Markwise-<version>.zip, the asset of a
   release on GitHub (.github/workflows/release.yml does this for every tag);
4. compiles packaging\\markwise.iss with Inno Setup into dist\\Markwise-Setup-<version>.exe, unless --no-setup or
   Inno Setup is not installed (then dist\\Markwise can be copied as it is).

Needs `pip install -e .[build]` (PyInstaller) and, for the setup file, Inno Setup 6 (iscc.exe).
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from markwise import __version__  # noqa: E402

VERSION_INFO = """VSVersionInfo(
  ffi=FixedFileInfo(filevers=({v}, 0), prodvers=({v}, 0)),
  kids=[
    StringFileInfo([StringTable('040704b0', [
      StringStruct('CompanyName', 'Hochschule Osnabrück'),
      StringStruct('FileDescription', 'Markwise'),
      StringStruct('FileVersion', '{version}'),
      StringStruct('ProductName', 'Markwise'),
      StringStruct('ProductVersion', '{version}')])]),
    VarFileInfo([VarStruct('Translation', [0x0407, 1200])])
  ]
)
"""


def iscc() -> Path | None:
    found = shutil.which("iscc")
    if found:
        return Path(found)
    for base in (os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramFiles"), os.environ.get("LOCALAPPDATA")):
        if base:
            for candidate in (Path(base) / "Inno Setup 6" / "ISCC.exe", Path(base) / "Programs" / "Inno Setup 6" / "ISCC.exe"):
                if candidate.exists():
                    return candidate
    return None


def run(command: list[str], cwd: Path = ROOT) -> None:
    print("+", " ".join(command), flush=True)
    subprocess.run(command, cwd=cwd, check=True, shell=command[0] == "npm")


def pack(app: Path) -> Path:
    """Put the read-me into the app folder and pack the folder, as `Markwise\\…`, into Markwise-<version>.zip next to
    it: the release asset that the update check of Markwise looks for."""
    import zipfile

    text = (ROOT / "packaging" / "read-me-first.de.txt").read_text(encoding="utf-8").replace("{version}", __version__)
    (app / "Bitte zuerst lesen.txt").write_text(text, encoding="utf-8-sig")  # with BOM, so Notepad shows the umlauts
    target = app.parent / f"Markwise-{__version__}.zip"
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(app.rglob("*")):
            if path.is_file():
                archive.write(path, Path("Markwise") / path.relative_to(app))
    return target


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--skip-frontend", action="store_true", help="use the interface as last built")
    parser.add_argument("--no-setup", action="store_true", help="stop after PyInstaller")
    parser.add_argument("--zip", action="store_true",
                        help="also pack dist\\Markwise with its read-me into dist\\Markwise-<version>.zip")
    args = parser.parse_args()

    if not args.skip_frontend:
        run(["npm", "run", "build"], cwd=ROOT / "frontend")
    numbers = [int(part) for part in __version__.split(".")[:3]] + [0] * 3
    (ROOT / "packaging" / "version.txt").write_text(
        VERSION_INFO.format(v=", ".join(str(n) for n in numbers[:3]), version=__version__), encoding="utf-8")
    run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--distpath", str(ROOT / "dist"),
         "--workpath", str(ROOT / "build"), str(ROOT / "packaging" / "markwise.spec")])
    # next to the exe, where .NET looks for it; PyInstaller would put data files into _internal
    shutil.copy2(ROOT / "packaging" / "Markwise.exe.config", ROOT / "dist" / "Markwise" / "Markwise.exe.config")
    print(f"app built: {ROOT / 'dist' / 'Markwise' / 'Markwise.exe'}")
    if args.zip:
        print(f"zip built: {pack(ROOT / 'dist' / 'Markwise')}")
    if args.no_setup:
        return 0
    compiler = iscc()
    if compiler is None:
        print("Inno Setup 6 (iscc.exe) not found: no setup file. dist\\Markwise can be copied as it is.")
        return 0
    run([str(compiler), f"/DAppVersion={__version__}", str(ROOT / "packaging" / "markwise.iss")])
    print(f"installer built: {ROOT / 'dist' / f'Markwise-Setup-{__version__}.exe'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
