"""Entry point of the installed app: Markwise.exe opens the window. The command line stays with `pip install`.

`Markwise.exe --selftest <folder>` instead typesets an invented exam in that folder, loads what the window needs and
writes `selftest.txt` there, to check on another computer that the installed app can print and open its window,
without opening it.

Updating itself (src/markwise/updates.py) uses two more: `--install-zip <zip>` puts the release in the ZIP in place of
this program, as "Update now" does after the download, and `--finish-update <program folder> --after <pid> --from
<version>` is how the new program, started from `<folder>.neu`, takes the place of the old one.
"""

import sys
from pathlib import Path


def window_check() -> str:
    """Load what the window needs, without opening it: pythonnet under .NET Framework and the WinForms and WebView2
    assemblies. This is where a ZIP extracted with the mark of the web failed before Markwise.exe.config."""
    import webview.platforms.winforms as winforms

    if winforms.is_chromium:
        import webview.platforms.edgechromium  # noqa: F401 (loads the WebView2 assemblies)
        return "WebView2"
    return "no WebView2 runtime"


def selftest(folder: Path) -> None:
    import traceback

    report = folder / "selftest.txt"
    folder.mkdir(parents=True, exist_ok=True)
    try:
        from markwise import __version__, booklet, yamlio
        from markwise.exam import Exam
        from markwise.module import Module
        from markwise.pool import Pool, PoolSettings

        pool = Pool.create(folder / "pool", PoolSettings(name="Selftest", languages=["de"], concepts={"t": {"name": "T"}}))
        for n in range(1, 3):
            path = pool.path_for("t", f"t-{n:03d}")
            path.parent.mkdir(parents=True, exist_ok=True)
            yamlio.dump({"id": f"t-{n:03d}", "concept": "t", "type": "single", "level": "remember", "time_seconds": 60,
                         "status": "released", "public": False, "exam": True, "stem": {"de": f"Frage $x^{n}$?"},
                         "options": [{"id": c, "text": {"de": f"Antwort {c}"}, "correct": c == "a"} for c in "abcd"]},
                        path)
        module = Module.create(folder / "module", "Selbsttest", "ST", pools=[pool.root])
        exam = Exam.create(module, "Selbsttest", "2027-01-01", "de", "inline", author="")
        for n in range(1, 3):
            exam.add(module, pool.root, f"t-{n:03d}")
        exam.examiners = ["A", "B"]
        exam.shuffle, exam.seed = "groups", 1
        exam.save()
        printed = booklet.print_exam(exam, booklets=2)
        window = window_check()
        report.write_text(f"ok markwise {__version__}: {printed.booklets} booklets, {printed.pages_per_booklet} pages "
                          f"each, {', '.join(p.name for p in printed.files)}; window: {window}\n", encoding="utf-8")
    except Exception:  # noqa: BLE001 (the report is the point)
        report.write_text("failed\n" + traceback.format_exc(), encoding="utf-8")


def option(name: str) -> str:
    return sys.argv[sys.argv.index(name) + 1]


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--selftest":
        selftest(Path(sys.argv[2]))
    elif len(sys.argv) == 8 and sys.argv[1] == "--finish-update":
        from markwise import updates

        updates.finish(Path(sys.argv[2]), int(option("--after")), option("--from"))
    elif len(sys.argv) == 3 and sys.argv[1] == "--install-zip":
        from markwise import updates

        try:
            updates.install(Path(sys.argv[2]).resolve(), updates.program_folder())
        except updates.UpdateError as exc:
            updates.write_report({"from": "", "to": "", "ok": False, "error": str(exc)})
            sys.exit(1)
    else:
        from markwise.app import run

        run()
