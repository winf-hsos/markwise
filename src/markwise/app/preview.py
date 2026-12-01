"""A preview of an exam in the browser: a small page on 127.0.0.1 that shows one sample booklet, or the answer key,
typeset afresh each time it is loaded, and marks its refresh button when the exam or its questions changed since.

The exam is not yet public while it is being written, so the server answers only on 127.0.0.1, only for requests that
name a local host (against DNS rebinding), and only under an address with a random token per exam, which no other web
page can guess. It reads exams; it changes nothing.
"""

from __future__ import annotations

import hashlib
import html
import json
import secrets
import threading
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .. import booklet, settings as user_settings
from ..exam import Exam
from ..module import Module

LOCAL_HOSTS = ("127.0.0.1", "localhost")

TEXTS = {
    "de": {
        "preview": "Vorschau", "booklet": "Heft", "key": "Lösungsschlüssel", "refresh": "Aktualisieren",
        "auto": "Automatisch", "changed": "Die Klausur hat sich geändert.", "typesetting": "Wird gesetzt …",
        "hint": "Ein Musterheft ohne Namen, die Fragen ungemischt in der Reihenfolge der Klausur. Der letzte Druck "
                "bleibt unberührt.",
        "gone": "Diese Klausur gibt es unter dieser Adresse nicht mehr. Öffne die Vorschau in Markwise neu.",
        "failed": "Die Vorschau ließ sich nicht setzen",
        "booklet_errors": "Die Klausur hat noch Fehler; sie stehen in Markwise an den Fragen. Sind sie behoben, "
                          "zeigt die Vorschau das Heft.",
        "booklet_empty": "Die Klausur hat noch keine Fragen.",
        "errors": "Die Klausur hat noch {n} Fehler; sie stehen in Markwise an den Fragen. Die Vorschau zeigt sie "
                  "trotzdem, drucken lässt sie sich erst ohne.",
    },
    "en": {
        "preview": "Preview", "booklet": "Booklet", "key": "Answer key", "refresh": "Refresh",
        "auto": "Automatically", "changed": "The exam has changed.", "typesetting": "Typesetting …",
        "hint": "A sample booklet without a name, the questions unshuffled in the order of the exam. The last print "
                "stays as it is.",
        "gone": "This exam is no longer at this address. Open the preview from Markwise again.",
        "failed": "The preview could not be typeset",
        "booklet_errors": "The exam still has errors, which Markwise shows at the questions. Once they are fixed, the "
                          "preview shows the booklet.",
        "booklet_empty": "The exam has no questions yet.",
        "errors": "The exam still has {n} errors, which Markwise shows at the questions. The preview shows it anyway; "
                  "it can be printed only without them.",
    },
}


def _texts() -> dict:
    lang = user_settings.load().language
    return TEXTS[lang if lang in TEXTS else "de"]


def exam_errors(exam_path: str | Path) -> int:
    """How many errors keep the exam from being printed."""
    exam = Exam.open(exam_path)
    return sum(1 for f in exam.check(Module.around(exam.root)) if f.severity == "error")


def exam_version(exam_path: str | Path) -> str:
    """A short fingerprint of everything the preview is made from: the exam's file, and the questions, figures and
    settings of the pools it draws from. It changes when any of them is saved."""
    exam = Exam.open(exam_path)
    files = [exam.file]
    try:
        module = Module.around(exam.root)
        roots = {exam.open_pool(module, entry.pool).root for entry in exam.questions}
    except (FileNotFoundError, KeyError, ValueError):
        roots = set()
    for root in sorted(roots):
        files.append(root / "pool.toml")
        files += sorted(root.glob("questions/*/*.yaml")) + sorted(root.glob("images/*"))
    digest = hashlib.sha1()
    for path in files:
        try:
            stat = path.stat()
        except OSError:
            continue
        digest.update(f"{path}|{stat.st_mtime_ns}|{stat.st_size}\n".encode("utf-8"))
    return digest.hexdigest()[:16]


class PreviewServer:
    """Starts on the first preview and keeps running with the app; each exam gets its own address."""

    def __init__(self) -> None:
        self._server: ThreadingHTTPServer | None = None
        self._exams: dict[str, str] = {}  # token -> exam folder
        self._lock = threading.Lock()  # one typesetting at a time
        self._started = threading.Lock()

    def url_for(self, exam_path: str) -> str:
        with self._started:
            if self._server is None:
                self._server = ThreadingHTTPServer(("127.0.0.1", 0), _handler(self))
                self._server.daemon_threads = True
                threading.Thread(target=self._server.serve_forever, name="markwise-preview", daemon=True).start()
        key = str(Path(exam_path))
        token = next((t for t, p in self._exams.items() if p == key), None) or secrets.token_urlsafe(16)
        self._exams[token] = key
        return f"http://127.0.0.1:{self._server.server_address[1]}/preview/{token}/"

    def moved(self, old: str, new: str) -> None:
        """An exam folder was renamed: its preview keeps its address."""
        for token, path in list(self._exams.items()):
            if path == str(Path(old)):
                self._exams[token] = str(Path(new))

    def exam_of(self, token: str) -> str | None:
        path = self._exams.get(token)
        return path if path and Path(path).is_dir() else None

    def pdf(self, exam_path: str, part: str) -> bytes:
        with self._lock:
            return booklet.preview_exam(Exam.open(exam_path), part=part,
                                        stamp=datetime.now().strftime("%d.%m.%Y %H:%M:%S"))

    def stop(self) -> None:
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()
            self._server = None


def _page(exam: Exam, words: dict) -> str:
    title = html.escape(exam.title)
    data = json.dumps({"errors": words["errors"]})
    return f"""<!doctype html>
<html lang="{'de' if words is TEXTS['de'] else 'en'}"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{words['preview']}: {title}</title>
<style>
  :root {{ --accent: #009ee3; --accent-strong: #0079ae; --accent-soft: #e5f5fc; --ink: #1b1f27; --muted: #646b78;
    --line: #e4e7eb; --surface: #f5f6f8; --warn: #9a6700; --warn-soft: #fff4d6; }}
  * {{ box-sizing: border-box; }}
  html, body {{ height: 100%; margin: 0; }}
  body {{ display: grid; grid-template-rows: auto auto 1fr; font: 14px/1.4 "Segoe UI", system-ui, sans-serif;
    color: var(--ink); background: var(--surface); }}
  header {{ display: flex; align-items: center; gap: 12px; flex-wrap: wrap; padding: 10px 16px; background: #fff;
    border-bottom: 1px solid var(--line); }}
  .brand {{ font-weight: 600; color: var(--accent-strong); }}
  .title {{ font-weight: 600; }}
  .hint {{ color: var(--muted); font-size: 12.5px; flex: 1 1 260px; }}
  .seg {{ display: inline-flex; border: 1px solid var(--line); border-radius: 7px; overflow: hidden; }}
  .seg button {{ border: 0; background: #fff; padding: 6px 12px; font: inherit; cursor: pointer; color: var(--muted); }}
  .seg button.on {{ background: var(--accent-soft); color: var(--accent-strong); font-weight: 600; }}
  .refresh {{ border: 1px solid var(--line); background: #fff; border-radius: 7px; padding: 6px 14px; font: inherit;
    cursor: pointer; }}
  .refresh.changed {{ background: var(--accent); border-color: var(--accent); color: #fff; font-weight: 600; }}
  .changed-note {{ color: var(--warn); background: var(--warn-soft); border-radius: 6px; padding: 3px 8px;
    font-size: 12.5px; display: none; }}
  .changed-note.on {{ display: inline; }}
  .errors {{ display: none; padding: 7px 16px; background: var(--warn-soft); color: var(--warn); font-size: 13px;
    border-bottom: 1px solid var(--line); }}
  .errors.on {{ display: block; }}
  label {{ display: inline-flex; align-items: center; gap: 6px; color: var(--muted); font-size: 13px; }}
  main {{ position: relative; }}
  iframe {{ position: absolute; inset: 0; width: 100%; height: 100%; border: 0; background: #fff; }}
  .busy {{ position: absolute; top: 12px; left: 50%; transform: translateX(-50%); background: var(--ink); color: #fff;
    padding: 6px 14px; border-radius: 999px; font-size: 13px; display: none; z-index: 1; }}
  .busy.on {{ display: block; }}
</style></head>
<body>
<header>
  <span class="brand">Markwise · {words['preview']}</span>
  <span class="title">{title}</span>
  <div class="seg" role="group">
    <button type="button" data-part="booklet" class="on">{words['booklet']}</button>
    <button type="button" data-part="key">{words['key']}</button>
  </div>
  <button type="button" class="refresh" id="refresh" title="F5">{words['refresh']}</button>
  <span class="changed-note" id="note">{words['changed']}</span>
  <label><input type="checkbox" id="auto">{words['auto']}</label>
  <span class="hint">{words['hint']}</span>
</header>
<div class="errors" id="errors"></div>
<main>
  <div class="busy" id="busy">{words['typesetting']}</div>
  <iframe id="pdf" title="{words['preview']}"></iframe>
</main>
<script>
  const words = {data};
  const frame = document.getElementById("pdf"), busy = document.getElementById("busy");
  const button = document.getElementById("refresh"), note = document.getElementById("note");
  const auto = document.getElementById("auto"), errors = document.getElementById("errors");
  let part = "booklet", shown = null, latest = null;
  try {{ auto.checked = localStorage.getItem("markwise-preview-auto") === "1"; }} catch (e) {{}}
  auto.addEventListener("change", () => {{
    try {{ localStorage.setItem("markwise-preview-auto", auto.checked ? "1" : "0"); }} catch (e) {{}}
    if (auto.checked && latest !== shown) load();
  }});
  async function version() {{
    const answer = await fetch("state", {{ cache: "no-store" }});
    if (!answer.ok) return null;
    const state = await answer.json();
    errors.textContent = words.errors.replace("{{n}}", state.errors);
    errors.classList.toggle("on", state.errors > 0);
    return state.version;
  }}
  async function load() {{
    busy.classList.add("on");
    shown = latest = await version().catch(() => latest);
    mark();
    frame.src = `${{part}}.pdf?v=${{Date.now()}}`;
  }}
  function mark() {{
    const changed = latest !== null && shown !== null && latest !== shown;
    button.classList.toggle("changed", changed);
    note.classList.toggle("on", changed);
  }}
  frame.addEventListener("load", () => busy.classList.remove("on"));
  button.addEventListener("click", load);
  for (const b of document.querySelectorAll(".seg button")) {{
    b.addEventListener("click", () => {{
      part = b.dataset.part;
      for (const other of document.querySelectorAll(".seg button")) other.classList.toggle("on", other === b);
      load();
    }});
  }}
  setInterval(async () => {{
    if (busy.classList.contains("on")) return;
    latest = await version().catch(() => latest);
    if (auto.checked && latest !== shown) load(); else mark();
  }}, 2000);
  load();
</script>
</body></html>
"""


def _message(text: str) -> str:
    return (f"<!doctype html><html><head><meta charset=\"utf-8\"><title>Markwise</title></head>"
            f"<body style=\"font: 15px/1.5 'Segoe UI', system-ui, sans-serif; margin: 40px; color: #1b1f27\">"
            f"{text}</body></html>")


def _handler(server: PreviewServer):
    class Handler(BaseHTTPRequestHandler):
        def _send(self, status: int, body: bytes, kind: str, name: str = "") -> None:
            self.send_response(status)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            if name:
                self.send_header("Content-Disposition", f"inline; filename=\"{name}\"")
            self.end_headers()
            self.wfile.write(body)

        def _html(self, status: int, text: str) -> None:
            self._send(status, text.encode("utf-8"), "text/html; charset=utf-8")

        def do_GET(self) -> None:  # noqa: N802 (name given by http.server)
            host = (self.headers.get("Host") or "").rsplit(":", 1)[0]
            parts = self.path.split("?", 1)[0].split("/")  # "", "preview", token, file
            if host not in LOCAL_HOSTS or len(parts) != 4 or parts[1] != "preview":
                self._send(404, b"not found", "text/plain")
                return
            words = _texts()
            exam_path = server.exam_of(parts[2])
            if exam_path is None:
                self._html(404, _message(html.escape(words["gone"])))
                return
            name = parts[3]
            try:
                if name == "":
                    self._html(200, _page(Exam.open(exam_path), words))
                elif name == "state":
                    body = json.dumps({"version": exam_version(exam_path),
                                       "errors": exam_errors(exam_path)}).encode("utf-8")
                    self._send(200, body, "application/json")
                elif name in ("booklet.pdf", "key.pdf"):
                    part = name.removesuffix(".pdf")
                    self._send(200, server.pdf(exam_path, part), "application/pdf", f"{words[part]}.pdf")
                else:
                    self._send(404, b"not found", "text/plain")
            except booklet.BookletError as exc:
                self._html(200, _message(f"<h3>{html.escape(words['failed'])}</h3>"
                                         f"<p>{html.escape(words.get(exc.code, str(exc)))}</p>"))
            except Exception as exc:  # noqa: BLE001 (shown on the page, which is all the person sees)
                self._html(500, _message(f"<h3>{html.escape(words['failed'])}</h3><p>{html.escape(str(exc))}</p>"))

        def log_message(self, format, *args) -> None:  # noqa: A002
            pass

    return Handler
