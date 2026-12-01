"""A preview of an exam in the browser: a small page on 127.0.0.1 that shows one sample booklet, or the answer key,
typeset afresh each time it is refreshed, and marks its refresh button when the exam or its questions changed since.

The pages are shown as images that Markwise renders itself, not as a PDF in the browser: a browser that hands PDFs to
an extension or another program (Acrobat, say) would otherwise show an empty frame. The PDF is one click away.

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
from dataclasses import dataclass, field
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from .. import booklet, settings as user_settings
from ..exam import Exam
from ..module import Module

LOCAL_HOSTS = ("127.0.0.1", "localhost")
ZOOM = 2.0  # page images at 144 dpi: sharp on a high-resolution screen, about 100 to 200 KB a page

TEXTS = {
    "de": {
        "preview": "Vorschau", "booklet": "Heft", "key": "Lösungsschlüssel", "refresh": "Aktualisieren",
        "auto": "Automatisch", "changed": "Die Klausur hat sich geändert.", "typesetting": "Wird gesetzt …",
        "pdf": "Als PDF öffnen", "pages": "{n} Seiten",
        "hint": "Ein Musterheft ohne Namen, die Fragen ungemischt in der Reihenfolge der Klausur. Der letzte Druck "
                "bleibt unberührt.",
        "gone": "Diese Klausur gibt es unter dieser Adresse nicht mehr. Öffne die Vorschau in Markwise neu.",
        "failed": "Die Vorschau ließ sich nicht setzen",
        "booklet_empty": "Die Klausur hat noch keine Fragen.",
        "errors": "Die Klausur hat noch {n} Fehler; sie stehen in Markwise an den Fragen. Die Vorschau zeigt sie "
                  "trotzdem, drucken lässt sie sich erst ohne.",
    },
    "en": {
        "preview": "Preview", "booklet": "Booklet", "key": "Answer key", "refresh": "Refresh",
        "auto": "Automatically", "changed": "The exam has changed.", "typesetting": "Typesetting …",
        "pdf": "Open as PDF", "pages": "{n} pages",
        "hint": "A sample booklet without a name, the questions unshuffled in the order of the exam. The last print "
                "stays as it is.",
        "gone": "This exam is no longer at this address. Open the preview from Markwise again.",
        "failed": "The preview could not be typeset",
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


@dataclass
class Rendered:
    """The last typesetting of one part of one exam, and the page images made from it so far."""
    pdf: bytes
    number: int  # counts the typesettings, so that the page images of an earlier one are not taken from the cache
    images: dict[int, bytes] = field(default_factory=dict)

    @property
    def pages(self) -> int:
        import pymupdf
        with pymupdf.open(stream=self.pdf, filetype="pdf") as doc:
            return doc.page_count

    def image(self, page: int) -> bytes:
        if page not in self.images:
            import pymupdf
            with pymupdf.open(stream=self.pdf, filetype="pdf") as doc:
                if not 1 <= page <= doc.page_count:
                    raise IndexError(page)
                self.images[page] = doc[page - 1].get_pixmap(matrix=pymupdf.Matrix(ZOOM, ZOOM)).tobytes("png")
        return self.images[page]


class PreviewServer:
    """Starts on the first preview and keeps running with the app; each exam gets its own address."""

    def __init__(self) -> None:
        self._server: ThreadingHTTPServer | None = None
        self._exams: dict[str, str] = {}  # token -> exam folder
        self._rendered: dict[tuple[str, str], Rendered] = {}  # (token, part) -> last typesetting
        self._count = 0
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

    def render(self, token: str, part: str) -> Rendered:
        """Typeset the part afresh and keep it for its page images and the PDF."""
        with self._lock:
            pdf = booklet.preview_exam(Exam.open(self._exams[token]), part=part,
                                       stamp=datetime.now().strftime("%d.%m.%Y %H:%M:%S"))
            self._count += 1
            self._rendered[(token, part)] = Rendered(pdf, self._count)
            return self._rendered[(token, part)]

    def rendered(self, token: str, part: str) -> Rendered:
        return self._rendered.get((token, part)) or self.render(token, part)

    def stop(self) -> None:
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()
            self._server = None


def _page(exam: Exam, words: dict) -> str:
    title = html.escape(exam.title)
    data = json.dumps({k: words[k] for k in ("errors", "failed", "pages")}, ensure_ascii=False)
    return f"""<!doctype html>
<html lang="{'de' if words is TEXTS['de'] else 'en'}"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{words['preview']}: {title}</title>
<style>
  :root {{ --accent: #009ee3; --accent-strong: #0079ae; --accent-soft: #e5f5fc; --ink: #1b1f27; --muted: #646b78;
    --line: #e4e7eb; --surface: #eef0f3; --warn: #9a6700; --warn-soft: #fff4d6; --red: #b42318; }}
  * {{ box-sizing: border-box; }}
  html, body {{ height: 100%; margin: 0; }}
  body {{ display: grid; grid-template-rows: auto auto 1fr; font: 14px/1.4 "Segoe UI", system-ui, sans-serif;
    color: var(--ink); background: var(--surface); }}
  header {{ display: flex; align-items: center; gap: 10px 12px; flex-wrap: wrap; padding: 10px 16px; background: #fff;
    border-bottom: 1px solid var(--line); }}
  .brand {{ font-weight: 600; color: var(--accent-strong); }}
  .title {{ font-weight: 600; }}
  .spacer {{ flex: 1 1 0; }}
  .seg {{ display: inline-flex; border: 1px solid var(--line); border-radius: 7px; overflow: hidden; }}
  .seg button {{ border: 0; background: #fff; padding: 6px 12px; font: inherit; cursor: pointer; color: var(--muted); }}
  .seg button.on {{ background: var(--accent-soft); color: var(--accent-strong); font-weight: 600; }}
  .refresh {{ border: 1px solid var(--line); background: #fff; border-radius: 7px; padding: 6px 14px; font: inherit;
    cursor: pointer; }}
  .refresh.changed {{ background: var(--accent); border-color: var(--accent); color: #fff; font-weight: 600; }}
  .changed-note {{ color: var(--warn); background: var(--warn-soft); border-radius: 6px; padding: 3px 8px;
    font-size: 12.5px; display: none; }}
  .changed-note.on {{ display: inline; }}
  label {{ display: inline-flex; align-items: center; gap: 6px; color: var(--muted); font-size: 13px; }}
  a.pdf {{ color: var(--accent-strong); font-size: 13px; }}
  .count {{ color: var(--muted); font-size: 13px; }}
  .hint {{ padding: 6px 16px; color: var(--muted); font-size: 12.5px; background: #fff; border-bottom: 1px solid var(--line); }}
  .hint .errors {{ display: none; color: var(--warn); }}
  .hint .errors.on {{ display: inline; }}
  main {{ overflow: auto; position: relative; }}
  .sheets {{ display: grid; justify-items: center; gap: 18px; padding: 22px 16px 40px; }}
  .sheets img {{ width: min(100%, 860px); height: auto; background: #fff; box-shadow: 0 1px 4px rgba(0,0,0,.18); }}
  .failure {{ max-width: 760px; margin: 40px auto; padding: 0 16px; }}
  .failure h3 {{ color: var(--red); }}
  .busy {{ position: fixed; top: 64px; left: 50%; transform: translateX(-50%); background: var(--ink); color: #fff;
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
  <span class="spacer"></span>
  <span class="count" id="count"></span>
  <a class="pdf" id="pdf" href="booklet.pdf" target="_blank" rel="noopener">{words['pdf']}</a>
</header>
<div class="hint">{words['hint']} <span class="errors" id="errors"></span></div>
<main id="main">
  <div class="busy" id="busy">{words['typesetting']}</div>
  <div class="sheets" id="sheets"></div>
</main>
<script>
  const words = {data};
  const $ = (id) => document.getElementById(id);
  const main = $("main"), sheets = $("sheets"), busy = $("busy"), button = $("refresh"), note = $("note");
  const auto = $("auto"), errors = $("errors");
  let part = "booklet", shown = null, latest = null, loading = false;
  // F5 reloads the whole page: the place scrolled to is kept for this tab and taken up again.
  let restore = 0;
  try {{ restore = Number(sessionStorage.getItem("markwise-preview-top") || 0); }} catch (e) {{}}
  main.addEventListener("scroll", () => {{
    try {{ sessionStorage.setItem("markwise-preview-top", String(main.scrollTop)); }} catch (e) {{}}
  }});
  try {{ auto.checked = localStorage.getItem("markwise-preview-auto") === "1"; }} catch (e) {{}}
  auto.addEventListener("change", () => {{
    try {{ localStorage.setItem("markwise-preview-auto", auto.checked ? "1" : "0"); }} catch (e) {{}}
    if (auto.checked && latest !== shown) load();
  }});
  function state(s) {{
    errors.textContent = words.errors.replace("{{n}}", s.errors);
    errors.classList.toggle("on", s.errors > 0);
    return s.version;
  }}
  function mark() {{
    const changed = latest !== null && shown !== null && latest !== shown;
    button.classList.toggle("changed", changed);
    note.classList.toggle("on", changed);
  }}
  // Typeset again and swap the page images in, keeping the place the reader scrolled to.
  async function load(keep = true) {{
    if (loading) return;
    loading = true;
    busy.classList.add("on");
    const top = keep ? main.scrollTop : 0;
    try {{
      const answer = await fetch(`render?part=${{part}}`, {{ cache: "no-store" }});
      const r = await answer.json();
      if (r.failed) {{
        sheets.innerHTML = "";
        const box = document.createElement("div");
        box.className = "failure";
        box.innerHTML = "<h3></h3><p></p>";
        box.querySelector("h3").textContent = words.failed;
        box.querySelector("p").textContent = r.failed;
        sheets.append(box);
        $("count").textContent = "";
      }} else {{
        const images = await Promise.all(Array.from({{ length: r.pages }}, (_, i) => new Promise((done) => {{
          const img = new Image();
          img.alt = `${{i + 1}}`;
          img.onload = img.onerror = () => done(img);
          img.src = `page/${{part}}/${{i + 1}}.png?r=${{r.number}}`;
        }})));
        sheets.replaceChildren(...images);
        $("count").textContent = words.pages.replace("{{n}}", r.pages);
      }}
      shown = latest = state(r);
      $("pdf").href = `${{part}}.pdf?r=${{r.number}}`;
      main.scrollTop = restore || top;
      restore = 0;
    }} catch (e) {{
      // the next refresh tries again
    }} finally {{
      busy.classList.remove("on");
      loading = false;
      mark();
    }}
  }}
  button.addEventListener("click", () => load());
  for (const b of document.querySelectorAll(".seg button")) {{
    b.addEventListener("click", () => {{
      if (b.dataset.part === part) return;
      part = b.dataset.part;
      for (const other of document.querySelectorAll(".seg button")) other.classList.toggle("on", other === b);
      load(false);
    }});
  }}
  setInterval(async () => {{
    if (loading) return;
    try {{
      const answer = await fetch("state", {{ cache: "no-store" }});
      if (answer.ok) latest = state(await answer.json());
    }} catch (e) {{ return; }}
    if (auto.checked && latest !== shown) load(); else mark();
  }}, 2000);
  load(false);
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

        def _json(self, data: dict) -> None:
            self._send(200, json.dumps(data, ensure_ascii=False).encode("utf-8"), "application/json")

        def do_GET(self) -> None:  # noqa: N802 (name given by http.server)
            host = (self.headers.get("Host") or "").rsplit(":", 1)[0]
            url = urlsplit(self.path)
            parts = url.path.split("/")  # "", "preview", token, …
            if host not in LOCAL_HOSTS or len(parts) < 4 or parts[0] or parts[1] != "preview":
                self._send(404, b"not found", "text/plain")
                return
            words = _texts()
            token, rest = parts[2], parts[3:]
            exam_path = server.exam_of(token)
            if exam_path is None:
                self._send(404, _message(html.escape(words["gone"])).encode("utf-8"), "text/html; charset=utf-8")
                return
            try:
                if rest == [""]:
                    self._send(200, _page(Exam.open(exam_path), words).encode("utf-8"), "text/html; charset=utf-8")
                elif rest == ["state"]:
                    self._json({"version": exam_version(exam_path), "errors": exam_errors(exam_path)})
                elif rest == ["render"]:
                    part = (parse_qs(url.query).get("part") or ["booklet"])[0]
                    if part not in booklet.PREVIEW_PARTS:
                        raise LookupError(part)
                    version, errors = exam_version(exam_path), exam_errors(exam_path)
                    try:
                        rendered = server.render(token, part)
                        self._json({"pages": rendered.pages, "number": rendered.number, "version": version,
                                    "errors": errors})
                    except booklet.BookletError as exc:
                        self._json({"failed": words.get(exc.code, str(exc)), "version": version, "errors": errors})
                    except Exception as exc:  # noqa: BLE001 (shown on the page, which is all the person sees)
                        self._json({"failed": str(exc), "version": version, "errors": errors})
                elif len(rest) == 3 and rest[0] == "page" and rest[1] in booklet.PREVIEW_PARTS \
                        and rest[2].endswith(".png") and rest[2][:-4].isdigit():
                    image = server.rendered(token, rest[1]).image(int(rest[2][:-4]))
                    self._send(200, image, "image/png")
                elif len(rest) == 1 and rest[0] in (f"{p}.pdf" for p in booklet.PREVIEW_PARTS):
                    part = rest[0][:-4]
                    self._send(200, server.rendered(token, part).pdf, "application/pdf", f"{words[part]}.pdf")
                else:
                    self._send(404, b"not found", "text/plain")
            except (LookupError, IndexError):
                self._send(404, b"not found", "text/plain")
            except Exception as exc:  # noqa: BLE001
                body = _message(f"<h3>{html.escape(words['failed'])}</h3><p>{html.escape(str(exc))}</p>")
                self._send(500, body.encode("utf-8"), "text/html; charset=utf-8")

        def log_message(self, format, *args) -> None:  # noqa: A002
            pass

    return Handler
