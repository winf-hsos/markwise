# PyInstaller build of the Markwise app as one folder: dist\Markwise\Markwise.exe with its libraries in _internal.
# Built by tools\build_installer.py; the folder is what the Inno Setup script packs into the installer.

from pathlib import Path

from PyInstaller.utils.hooks import collect_all, collect_data_files, collect_submodules

ROOT = Path(SPECPATH).parent  # noqa: F821 (set by PyInstaller)

datas = collect_data_files("markwise", includes=["app/static/**/*", "app/markwise.ico", "typst/**/*"])
binaries = []
hiddenimports = collect_submodules("markwise") + ["keyring.backends.Windows", "openpyxl"]
for package in ("webview", "typst", "segno"):
    d, b, h = collect_all(package)
    datas += d
    binaries += b
    hiddenimports += h

a = Analysis(  # noqa: F821
    [str(ROOT / "packaging" / "launcher.py")],
    pathex=[str(ROOT / "src")],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    excludes=["tkinter", "pytest", "matplotlib", "PyQt5", "PyQt6", "PySide2", "PySide6", "IPython"],
    noarchive=False,
)
pyz = PYZ(a.pure)  # noqa: F821
exe = EXE(  # noqa: F821
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Markwise",
    icon=str(ROOT / "src" / "markwise" / "app" / "markwise.ico"),
    console=False,
    upx=False,
    version=str(ROOT / "packaging" / "version.txt"),
)
coll = COLLECT(exe, a.binaries, a.datas, name="Markwise", upx=False)  # noqa: F821
