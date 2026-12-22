"""Reading the scanned booklets of an exam, and the doubtful cases.

The examiner drops one or more PDFs from the copier into the exam. Each PDF is copied into the exam's folder
`Scans`, and each of its pages is read once: the page code says which page of which booklet it is, and the boxes of
exactly that page, as `layout.json` of the last print lists them, are measured. What was read goes into
`Scans/readings.json`; a further PDF (a second batch, a page scanned again) adds its pages.

From the readings, :func:`summary` puts every booklet together: the options ticked for each question (by the
question's own option identifiers, whatever the shuffled booklet printed), its student number, and what needs a
person's look. Only uncertain marks become doubtful cases: a box that is half filled, blackened or very faint, a
student number that cannot be read, a point strip with no box or several boxes ticked. Each case comes with an
image crop in `Scans/crops`, and the examiner's decision goes into `Scans/decisions.json`, which re-reading leaves
alone; every decision is also appended to `Scans/decisions.log`. Problems that no decision can solve (a page that
belongs to no booklet, to another exam, or was scanned twice, a booklet with pages missing) are listed apart.

Each page is also kept as it was read, straightened and upright, in `Scans/pages`, so that a person can look
through a booklet with what was read drawn on it (:func:`booklet_view`), and correct a box that was read clearly
but wrongly: such a correction is a decision like any other.

Scans, crops and decisions hold personal data and stay in the exam folder, as the scans themselves do.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import shutil
from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np
import pymupdf

from . import participants as participant_list
from .booklet import ANSWER_LINE_MM, FILES, LAYOUT_FILE, PARAMS, SCAN_BOTTOM, SCAN_TOP, STRIP_GAP, exam_code, items_of, page_layout
from .exam import Exam
from .module import Module
from .scan.model import DOUBTFUL, TICKED, PageResult
from .scan.reader import CANVAS_MARGIN_MM, CANVAS_PX_PER_MM, RENDER_DPI, pdf_page_images, read_page_image

FOLDER = "Scans"
READINGS = "readings.json"
DECISIONS = "decisions.json"
LOG = "decisions.log"
CROPS = "crops"
PAGES = "pages"  # each page as read, straightened and upright, to look through the booklets
VIEW_PX_PER_MM = 5.0  # the pages to look at: sharp enough for handwriting, small enough to page through quickly
VERSION = 1

TICKED_STATE, EMPTY_STATE = "ticked", "empty"
LABEL_CREDIT = {"r": 1.0, "h": 0.5, "w": 0.0}  # the examiner's box ticked for a marker: right, half, wrong


class ScanError(Exception):
    def __init__(self, code: str, message: str, **params):
        super().__init__(message)
        self.code = code
        self.params = {k: str(v) for k, v in params.items()}


def folder_of(exam: Exam) -> Path:
    return exam.root / FOLDER


def layout_file(exam: Exam) -> Path:
    files = FILES[exam.language if exam.language in FILES else "de"]
    return exam.root / files["folder"] / LAYOUT_FILE


def _now() -> str:
    return dt.datetime.now().isoformat(timespec="seconds")


def _load(path: Path, default):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


def _save(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(path)


def readings(exam: Exam) -> dict:
    return _load(folder_of(exam) / READINGS, {"version": VERSION, "sources": [], "pages": []})


def decisions(exam: Exam) -> dict:
    return _load(folder_of(exam) / DECISIONS, {})


# --- reading ------------------------------------------------------------------------------------


def _digest(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _copy_in(folder: Path, source: Path) -> tuple[Path, str]:
    """The PDF in the exam's scan folder: copied there unless it already is; the same file twice is refused."""
    digest = _digest(source)
    for known in readings_sources(folder):
        if known.get("sha256") == digest:
            raise ScanError("scan_known", f"{source.name} has been read already as {known['file']}", file=known["file"])
    if source.resolve().parent == folder.resolve():
        return source, digest
    target = folder / source.name
    n = 2
    while target.exists():
        target = folder / f"{source.stem} ({n}){source.suffix}"
        n += 1
    shutil.copy2(source, target)
    return target, digest


def readings_sources(folder: Path) -> list[dict]:
    return _load(folder / READINGS, {"sources": []}).get("sources", [])


def _box_bounds(boxes) -> tuple[float, float, float, float]:
    xs0 = [b.x - b.size / 2 for b in boxes]
    ys0 = [b.y - b.size / 2 for b in boxes]
    xs1 = [b.x + b.size / 2 for b in boxes]
    ys1 = [b.y + b.size / 2 for b in boxes]
    return min(xs0), min(ys0), max(xs1), max(ys1)


def _crop(canvas: np.ndarray, bounds, marks, path: Path, pad: tuple[float, float, float, float] = (5, 5, 5, 5)) -> None:
    """Save the region around a group of boxes (padded left, top, right, bottom in mm), with a blue frame around
    each box that needs a look."""
    ppm = CANVAS_PX_PER_MM

    def px(v: float) -> int:
        return int(round((v + CANVAS_MARGIN_MM) * ppm))

    x0, y0, x1, y1 = bounds
    h, w = canvas.shape
    left, top = max(px(x0 - pad[0]), 0), max(px(y0 - pad[1]), 0)
    right, bottom = min(px(x1 + pad[2]), w), min(px(y1 + pad[3]), h)
    image = cv2.cvtColor(canvas[top:bottom, left:right], cv2.COLOR_GRAY2BGR)
    for mx, my, size in marks:
        half = size / 2 + 0.9
        cv2.rectangle(image, (px(mx - half) - left, px(my - half) - top), (px(mx + half) - left, px(my + half) - top),
                      (227, 158, 0), 2)  # #009ee3 in BGR
    path.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(path), image)


# The body of a booklet page in the reader's mark system (page coordinates less the top-left mark's centre), and
# how far a point strip reaches above its boxes: the label above the boxes and the strip's inset.
_ORIGIN = PARAMS.mark_centres_page[0]
BODY_LEFT, BODY_RIGHT = 22 - _ORIGIN[0], PARAMS.page_width - 22 - _ORIGIN[0]
BODY_TOP, BODY_BOTTOM = SCAN_TOP - _ORIGIN[1], PARAMS.page_height - SCAN_BOTTOM - _ORIGIN[1]
STRIP_ABOVE = 7.5
NAME_RIGHT = 160 - _ORIGIN[0]  # the right end of the name line on a booklet's first page


def _area_top(strip_specs, lines: int) -> float:
    """Where the answer lines above a point strip begin, in the mark system; above BODY_TOP when the answer began
    on the page before."""
    return min(s.y - s.size / 2 for s in strip_specs) - STRIP_ABOVE - STRIP_GAP - lines * ANSWER_LINE_MM


def _strips(layout_boxes) -> dict[int, list]:
    strips: dict[int, list] = {}
    for spec in layout_boxes:
        if spec.kind == "points":
            strips.setdefault(spec.question, []).append(spec)
    return strips


def _page_record(result: PageResult, source: str, booklet_info: dict | None, crops: Path, layout_boxes,
                 lines: dict[int, int] | None = None, next_boxes=()) -> dict:
    qr = result.qr or {}
    record = {
        "source": source, "index": result.page_index, "exam": qr.get("exam"), "booklet": qr.get("bk"),
        "page": int(qr["page"]) if qr.get("page", "").isdigit() else None,
        "variant": (booklet_info["variant"] if booklet_info  # older prints also have it in their QR code
                    else int(qr["var"]) if qr.get("var", "").lstrip("-").isdigit() else None),
        "problems": [{"code": p.code, "message": p.message} for p in result.problems if p.code != "student_number_empty"
                     and p.code not in ("student_number_unclear", "student_number_short")],
        "student_number": result.student_number,
        "boxes": {b.id: {"kind": b.kind, "state": b.state, "reason": b.reason, "fill": b.fill_ratio,
                         "question": b.question, "option": b.option, "digit_position": b.digit_position,
                         "digit": b.digit} for b in result.boxes},
        "crops": {},
    }
    if result.image is None or not result.boxes or booklet_info is None:
        return record
    found = {b.id: b for b in result.boxes}
    stem = f"{record['booklet']}-{record['page']}"
    # Answers and point strips: one crop per question that has a doubtful box (or a strip that needs a look).
    groups: dict[tuple[str, int], list] = {}
    for spec in layout_boxes:
        if spec.kind in ("answer", "points"):
            groups.setdefault((spec.kind, spec.question), []).append(spec)
    for (kind, number), specs in groups.items():
        readings_ = [found[s.id] for s in specs if s.id in found]
        doubtful = [b for b in readings_ if b.state == DOUBTFUL]
        # as `summary` judges a strip: exactly one of the whole points ticked, the half point aside; a strip with
        # only "½" ticked is a case too and needs its crop (booklet 020 of the AAI mock exam, 2026-12-21)
        strip_unclear = kind == "points" and sum(b.state == TICKED and b.option != "h" for b in readings_) != 1
        if not doubtful and not strip_unclear:
            continue
        name = f"{stem}-{'q' if kind == 'answer' else 'p'}{number}.png"
        marks = [(b.x, b.y, s.size) for s, b in zip(specs, readings_) if b.state == DOUBTFUL]
        if kind == "answer":
            # wide enough to the right for the options' text, which may matter to judge a correction
            _crop(result.image, _box_bounds(specs), marks, crops / name, pad=(8, 8, 90, 4))
        else:
            # the handwritten answer above the strip as well, so that it can be marked on the screen (Nicolas,
            # 2026-12-21); from the top of the page when the answer began on the page before
            x0, _, _, y1 = _box_bounds(specs)
            top = max(_area_top(specs, (lines or {}).get(number, 8)) - 2, BODY_TOP - 2)
            _crop(result.image, (BODY_LEFT, top, BODY_RIGHT, y1), marks, crops / name, pad=(2, 0, 2, 3))
        record["crops"][f"{kind}:{number}"] = f"{CROPS}/{name}"
    # An answer that begins at the foot of this page and ends above a point strip on the next: its first lines.
    for number, specs in _strips(next_boxes).items():
        overhang = BODY_TOP - _area_top(specs, (lines or {}).get(number, 8))
        if overhang <= 0:
            continue
        name = f"{stem}-p{number}-before.png"
        # Typst may leave up to a line free at the foot of the page, so one more line, and the end of the question
        _crop(result.image, (BODY_LEFT, BODY_BOTTOM - overhang - ANSWER_LINE_MM - 4, BODY_RIGHT, BODY_BOTTOM), [],
              crops / name, pad=(2, 0, 2, 2))
        record["crops"][f"continued:{number}"] = f"{CROPS}/{name}"
    # Labelling questions: one crop per marker whose row is not exactly one clear tick, with the written term.
    rows: dict[tuple[int, str], list] = {}
    for spec in layout_boxes:
        if spec.kind == "label":
            rows.setdefault((spec.question, str(spec.option).split(":")[0]), []).append(spec)
    for (number, lid), specs in rows.items():
        readings_ = [found[s.id] for s in specs if s.id in found]
        if sum(b.state == TICKED for b in readings_) == 1 and not any(b.state == DOUBTFUL for b in readings_):
            continue
        name = f"{stem}-l{number}-{lid}.png"
        marks = [(b.x, b.y, s.size) for s, b in zip(specs, readings_)]
        _crop(result.image, _box_bounds(specs), marks, crops / name, pad=(178, 4.5, 4, 3))  # with the line to the left
        record["crops"][f"label:{number}:{lid}"] = f"{CROPS}/{name}"
    student = [s for s in layout_boxes if s.kind == "student"]
    if student and not booklet_info.get("personal") and (not result.student_number or "?" in result.student_number):
        name = f"{stem}-student.png"
        marks = [(found[s.id].x, found[s.id].y, s.size) for s in student if found[s.id].state == DOUBTFUL]
        # with the written digits above the grid and the name line to its right, which tells whose booklet it is
        # when the number is missing (Nicolas, 2026-12-21)
        x0, y0, x1, y1 = _box_bounds(student)
        _crop(result.image, (x0, y0, max(x1, NAME_RIGHT), y1), marks, crops / name, pad=(12, 22, 6, 4))
        record["crops"]["student"] = f"{CROPS}/{name}"
    return record


def read_scan(exam: Exam, pdf: Path | str, progress=None) -> dict:
    """Copy a scanned PDF into the exam and read its pages; returns the summary afterwards."""
    pdf = Path(pdf)
    if not pdf.is_file():
        raise ScanError("scan_missing", f"{pdf} does not exist", path=pdf)
    lf = layout_file(exam)
    if not lf.exists():
        raise ScanError("scan_not_printed", "the exam has not been printed yet, so there is nothing to read against")
    layout = json.loads(lf.read_text(encoding="utf-8"))
    if layout.get("version", 1) < 2:
        raise ScanError("scan_old_print", "print the exam again: this print predates booklets that can be read")
    booklets, code, frame, layout_for = _reader(exam, lf, layout)
    folder = folder_of(exam)
    folder.mkdir(exist_ok=True)
    stored, digest = _copy_in(folder, pdf)
    lines = _answer_lines(exam, layout)

    data = readings(exam)
    pages = []
    with pymupdf.open(stored) as doc:
        count = doc.page_count
    for index, gray in enumerate(pdf_page_images(stored)):  # one page at a time: 300 dpi pages are large
        if progress:
            progress(index + 1, count)
        chosen = {}

        def remember(qr, _chosen=chosen):
            _chosen["layout"] = layout_for(qr)
            return _chosen["layout"]

        result = read_page_image(gray, frame, index, dpi=RENDER_DPI, keep_image=True, layout_for=remember,
                                 exams=(code,))
        info = booklets.get((result.qr or {}).get("bk")) if (result.qr or {}).get("exam") == code else None
        boxes = chosen["layout"].boxes if chosen.get("layout") else []
        after = []
        if info is not None and int(result.qr["page"]) < layout["pages_per_booklet"]:
            after = page_layout(lf, int(result.qr["page"]) + 1, info["variant"], student=False).boxes
        record = _page_record(result, stored.name, info, folder / CROPS, boxes,
                              lines.get(info["variant"]) if info else None, after)
        if info is not None and result.image is not None:
            record["view"] = _save_view(result.image, folder, stored.name, index)
        pages.append(record)
    data["sources"].append({"file": stored.name, "sha256": digest, "pages": count, "read_at": _now()})
    data["pages"].extend(pages)
    data["exam"] = code
    _save(folder / READINGS, data)
    return summary(exam)


def _reader(exam: Exam, lf: Path, layout: dict):
    """What reading a page of this print needs: the booklets by number, the exam's code, the frame of every page
    (marks and sizes, no boxes) and the boxes of the page a page code names."""
    booklets = {b["booklet"]: b for b in layout["booklets"]}
    code = layout.get("exam") or exam_code(exam)
    frame = page_layout(lf, 0, layout["booklets"][0]["variant"], student=False)

    def layout_for(qr):
        if not qr or qr.get("exam") != code or qr.get("bk") not in booklets or not qr.get("page", "").isdigit():
            return None
        info = booklets[qr["bk"]]
        return page_layout(lf, int(qr["page"]), info["variant"], student=not info["personal"])

    return booklets, code, frame, layout_for


def _save_view(canvas: np.ndarray, folder: Path, source: str, index: int) -> str:
    """The straightened page, smaller, as a JPEG in `Scans/pages`; its path relative to the scan folder."""
    scale = VIEW_PX_PER_MM / CANVAS_PX_PER_MM
    small = cv2.resize(canvas, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    name = f"{Path(source).stem}-{index + 1:04d}.jpg"
    (folder / PAGES).mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(folder / PAGES / name), small, [cv2.IMWRITE_JPEG_QUALITY, 80])
    return f"{PAGES}/{name}"


def page_view(exam: Exam, booklet: str, page: int) -> Path:
    """The image of a booklet page as it was read, straightened and upright. Pages read before the images were
    kept (before 2026-12-21) are read once more from their PDF, which takes a moment, and then kept as well."""
    folder = folder_of(exam)
    data = readings(exam)
    rec = next((r for r in data["pages"] if r.get("booklet") == booklet and r.get("page") == page
                and r.get("exam") == data.get("exam")), None)
    if rec is None:
        raise ScanError("scan_page_unknown", f"page {page} of booklet {booklet} has not been read",
                        booklet=booklet, page=page)
    if rec.get("view") and (folder / rec["view"]).is_file():
        return folder / rec["view"]
    lf = layout_file(exam)
    layout = json.loads(lf.read_text(encoding="utf-8"))
    _, code, frame, layout_for = _reader(exam, lf, layout)
    with pymupdf.open(folder / rec["source"]) as doc:
        pix = doc[rec["index"]].get_pixmap(dpi=RENDER_DPI, colorspace=pymupdf.csGRAY, alpha=False)
        gray = np.frombuffer(pix.samples, np.uint8).reshape(pix.h, pix.stride)[:, : pix.w].copy()
    result = read_page_image(gray, frame, rec["index"], dpi=RENDER_DPI, keep_image=True, layout_for=layout_for,
                             exams=(code,))
    if result.image is None:
        raise ScanError("scan_page_unreadable", "the page can no longer be straightened", booklet=booklet, page=page)
    view = _save_view(result.image, folder, rec["source"], rec["index"])
    # note it in the readings, as they are now (another page may have been noted meanwhile)
    data = readings(exam)
    for r in data["pages"]:
        if r["source"] == rec["source"] and r["index"] == rec["index"]:
            r["view"] = view
    _save(folder / READINGS, data)
    return folder / view


def _answer_lines(exam: Exam, layout: dict) -> dict[int, dict[int, int]]:
    """Per variant the answer lines of each free-text question by its printed number: from the layout, or for
    prints before 2026-12-21 from the pool as it is now."""
    known: dict[tuple[str, str], int] | None = None
    out: dict[int, dict[int, int]] = {}
    for v, variant in layout.get("variants", {}).items():
        out[int(v)] = {}
        for q in variant.get("questions", []):
            if "lines" not in q and known is None:
                try:
                    items = items_of(exam, Module.around(exam.root), strict=False)
                    known = {(e.pool, e.id): i.lines for e, i in zip(exam.questions, items)}
                except Exception:  # noqa: BLE001 - a pool out of reach only costs the crop its exact height
                    known = {}
            out[int(v)][q["number"]] = q.get("lines") or (known or {}).get((q["pool"], q["id"]), 8)
    return out


def remove_scan(exam: Exam, file: str) -> dict:
    """Forget a PDF and its pages (for one read by mistake); the file itself and the decisions stay."""
    data = readings(exam)
    if not any(s["file"] == file for s in data["sources"]):
        raise ScanError("scan_unknown", f"{file} has not been read", file=file)
    data["sources"] = [s for s in data["sources"] if s["file"] != file]
    data["pages"] = [p for p in data["pages"] if p["source"] != file]
    _save(folder_of(exam) / READINGS, data)
    return summary(exam)


# --- putting the booklets together -------------------------------------------------------------


@dataclass
class Case:
    """Something only a person can decide: an uncertain box, a student number, a point strip."""

    key: str  # "<booklet>/<box id>", "<booklet>/student", "<booklet>/points:<n>" or "<booklet>/label:<n>:<marker>"
    kind: str  # "box", "student", "points", "label"
    booklet: str
    page: int
    question: int | None = None  # the number printed in this booklet
    exam_question: int | None = None  # 1-based place in the exam as it was put together
    option: str | None = None  # the printed letter; for a label, the marker
    reason: str | None = None
    reading: str | None = None  # what the scan read: "doubtful" or the unclear student number
    crop: str | None = None
    crop_before: str | None = None  # a free-text answer's first lines on the page before, if it began there
    decided: dict | None = None
    # whose mark it is about and what is wrong with it: a student's box that is unclear ("student_mark"), the
    # student number ("student_number"), an examiner's strip or row with nothing ticked ("examiner_missing") or
    # with an unclear or more than one tick ("examiner_unclear"), or a box read clearly that a person corrected
    # while looking through the booklet ("checked")
    category: str = ""

    def __post_init__(self):
        if not self.category:
            self.category = {"box": "student_mark", "student": "student_number"}.get(self.kind) or (
                "examiner_missing" if not self.reading else "examiner_unclear")


@dataclass
class Booklet:
    booklet: str
    variant: int
    personal: bool
    pages: list[int] = field(default_factory=list)
    student_number: str | None = None
    name: str = ""
    answers: dict[int, list[str]] = field(default_factory=dict)  # exam question (1-based) -> chosen option ids
    points: dict[int, float | None] = field(default_factory=dict)  # free text: exam question -> points ticked
    labels: dict[int, dict[str, float | None]] = field(default_factory=dict)  # exam question -> marker -> 1, 0.5, 0
    open: int = 0  # cases still to decide
    missing_pages: list[int] = field(default_factory=list)
    # choice questions with no box ticked once the cases are decided: unlikely, since guessing never costs
    unanswered: list[dict] = field(default_factory=list)


def _match_listed(result: list[Booklet], cases: list[Case], listed: list, student_page: dict[str, dict],
                  decided: dict) -> None:
    """Names for the booklets without one printed, from the participant list by the student number ticked. A number
    that is not on the list, or that another booklet carries as well, goes to a person as a doubtful case, who
    confirms or corrects it; a number a person has decided counts as it is."""
    by_number = {p.student_number: p for p in listed}
    carried: dict[str, int] = {}
    for b in result:
        if b.student_number:
            carried[b.student_number] = carried.get(b.student_number, 0) + 1
    for b in result:
        if b.personal:
            continue
        key = f"{b.booklet}/student"
        case = next((c for c in cases if c.key == key), None)
        if case is None and b.student_number and b.booklet in student_page:
            reason = ("not_listed" if b.student_number not in by_number
                      else "twice" if carried[b.student_number] > 1 else None)
            if reason:
                made = decided.get(key)
                rec = student_page[b.booklet]
                cases.append(_case_from(key, "student", rec, reason=reason, reading=b.student_number,
                                        crop=rec["crops"].get("student"), decided=made))
                b.student_number = made["value"] if made else None
        person = by_number.get(b.student_number or "")
        if person:
            b.name = person.name or person.last_name


def _answer_box(exam: Exam, key: str) -> bool:
    """Whether `key` names a student's answer box on a page read for this exam, which a person may correct."""
    booklet, _, box_id = key.partition("/")
    data = readings(exam)
    return any(r.get("booklet") == booklet and r.get("exam") == data.get("exam")
               and r["boxes"].get(box_id, {}).get("kind") == "answer" for r in data["pages"])


def _case_from(key: str, kind: str, rec: dict, **kw) -> Case:
    return Case(key=key, kind=kind, booklet=rec["booklet"], page=rec["page"], **kw)


def summary(exam: Exam) -> dict:
    """Every booklet put together from its pages and the decisions, the open cases and the problems."""
    data, decided = readings(exam), decisions(exam)
    lf = layout_file(exam)
    layout = json.loads(lf.read_text(encoding="utf-8")) if lf.exists() else {}
    old_print = bool(layout) and layout.get("version", 1) < 2
    if layout.get("version", 1) < 2:  # not printed yet, or printed before booklets could be read: nothing to read
        layout = {"exam": layout.get("exam"), "booklets": [], "variants": {}}
    booklets_info = {b["booklet"]: b for b in layout.get("booklets", [])}
    code = layout.get("exam")
    exam_ids = [(q.pool, q.id) for q in exam.questions]
    listed = participant_list.load(exam)
    people = {f"{p.booklet:03d}": p for p in listed}
    student_page: dict[str, dict] = {}  # the page an anonymous booklet's student number was read from
    problems: list[dict] = []
    seen: dict[tuple[str, int], dict] = {}
    # pages of another exam make one note per file, not one per page: usually a whole file read by mistake, whose
    # pages without a page code say nothing more either (Nicolas, 2026-12-22)
    own_files = {r["source"] for r in data["pages"] if r["exam"] is not None and r["exam"] == code}
    foreign: dict[str, dict] = {}
    for rec in data["pages"]:
        if rec["exam"] is not None and rec["exam"] != code and rec["source"] not in foreign:
            foreign[rec["source"]] = {"code": "file_other_exam" if rec["source"] not in own_files else "pages_other_exam",
                                      "file": rec["source"], "exams": [], "pages": []}
    problems.extend(foreign.values())
    for rec in data["pages"]:
        note = foreign.get(rec["source"])
        if note and (note["code"] == "file_other_exam" or rec["exam"] not in (None, code)):
            note["pages"].append(rec["index"] + 1)
            if rec["exam"] is not None and rec["exam"] not in note["exams"]:
                note["exams"].append(rec["exam"])
            continue
        where = {"file": rec["source"], "page": rec["index"] + 1}
        own = [p for p in rec["problems"] if p["code"] not in ("qr_unreadable", "orientation_unknown")]
        if rec["exam"] is None:  # no page code read: why, as far as the reader knows
            problems.append({"code": "page_unassigned", "reasons": [p["code"] for p in rec["problems"]], **where})
            continue
        if rec["booklet"] not in booklets_info or rec["page"] is None:
            problems.append({"code": "page_unknown_booklet", "booklet": rec["booklet"], **where})
            continue
        if (rec["booklet"], rec["page"]) in seen:
            first = seen[(rec["booklet"], rec["page"])]
            problems.append({"code": "page_twice", "booklet": rec["booklet"], "booklet_page": rec["page"],
                             "first_file": first["source"], "first_page": first["index"] + 1, **where})
            continue
        seen[(rec["booklet"], rec["page"])] = rec
        problems.extend({"code": p["code"], "message": p["message"], "booklet": rec["booklet"], **where} for p in own)

    pages_per_booklet = int(layout.get("pages_per_booklet") or 0)
    by_booklet: dict[str, list[dict]] = {}
    for (bk, _), rec in sorted(seen.items()):
        by_booklet.setdefault(bk, []).append(rec)

    cases: list[Case] = []
    result: list[Booklet] = []
    for bk, recs in by_booklet.items():
        info = booklets_info[bk]
        variant = layout["variants"][str(info["variant"])]
        questions = {q["number"]: q for q in variant["questions"]}
        place = {q["number"]: exam_ids.index((q["pool"], q["id"])) + 1 if (q["pool"], q["id"]) in exam_ids else None
                 for q in variant["questions"]}
        b = Booklet(bk, info["variant"], info["personal"], pages=[r["page"] for r in recs])
        b.missing_pages = [n for n in range(1, pages_per_booklet + 1) if n not in b.pages]
        if b.missing_pages:
            problems.append({"code": "booklet_incomplete", "booklet": bk, "missing": b.missing_pages})
        person = people.get(bk)
        if info["personal"] and person:
            b.student_number, b.name = person.student_number, person.name or person.last_name
        strips: dict[int, dict] = {}
        marked: dict[tuple[int, str], dict] = {}  # labelling questions: (printed number, marker) -> boxes
        choice: dict[int, dict] = {}  # choice questions: printed number -> the page, and whether a case is open
        for rec in recs:
            for box_id, box in rec["boxes"].items():
                if box["kind"] == "answer":
                    number = box["question"]
                    target = place.get(number)
                    if target is None:
                        continue
                    option = questions[number]["options"].get(box["option"], box["option"])
                    state = box["state"]
                    key = f"{bk}/{box_id}"
                    made = decided.get(key)
                    seen_q = choice.setdefault(number, {"page": rec["page"], "open": False})
                    if state == DOUBTFUL:
                        cases.append(_case_from(key, "box", rec, question=number, exam_question=target,
                                                option=box["option"], reason=box["reason"], reading=state,
                                                crop=rec["crops"].get(f"answer:{number}"), decided=made))
                        state = made["state"] if made else None
                        seen_q["open"] |= made is None
                    elif made:  # read clearly, and corrected by a person looking through the booklet
                        cases.append(_case_from(key, "box", rec, question=number, exam_question=target,
                                                option=box["option"], reason="checked", reading=state,
                                                decided=made, category="checked"))
                        state = made["state"]
                    chosen = b.answers.setdefault(target, [])
                    if state == TICKED_STATE and option not in chosen:
                        chosen.append(option)
                elif box["kind"] == "points":
                    strips.setdefault(box["question"], {"rec": rec, "boxes": {}})["boxes"][box["option"]] = box["state"]
                elif box["kind"] == "label":
                    lid, mark = str(box["option"]).split(":")
                    marked.setdefault((box["question"], lid), {"rec": rec, "boxes": {}})["boxes"][mark] = box["state"]
            if rec.get("student_number") is not None and not info["personal"]:
                student_page[bk] = rec
                b.student_number = rec["student_number"]
                if "?" in rec["student_number"] or not rec["student_number"]:
                    key = f"{bk}/student"
                    made = decided.get(key)
                    cases.append(_case_from(key, "student", rec, reading=rec["student_number"],
                                            crop=rec["crops"].get("student"), decided=made))
                    b.student_number = made["value"] if made else None
            elif not info["personal"] and rec["page"] == 1:
                key = f"{bk}/student"  # no box ticked at all in the grid
                made = decided.get(key)
                cases.append(_case_from(key, "student", rec, reading="", crop=rec["crops"].get("student"),
                                        decided=made))
                b.student_number = made["value"] if made else None
        for number, strip in strips.items():
            target = place.get(number)
            ticked = [v for v, s in strip["boxes"].items() if s == TICKED and v != "h"]
            half = strip["boxes"].get("h") == TICKED
            clear = len(ticked) == 1 and all(s != DOUBTFUL for s in strip["boxes"].values())
            if clear:
                b.points[target] = float(ticked[0]) + (0.5 if half else 0)
                continue
            key = f"{bk}/points:{number}"
            made = decided.get(key)
            before = next((r["crops"].get(f"continued:{number}") for r in recs
                           if r["page"] == strip["rec"]["page"] - 1), None)
            cases.append(_case_from(key, "points", strip["rec"], question=number, exam_question=target,
                                    reading=",".join(sorted(ticked)) or "", crop=strip["rec"]["crops"].get(f"points:{number}"),
                                    crop_before=before, decided=made))
            b.points[target] = float(made["value"]) if made else None
        for (number, lid), row in marked.items():
            target = place.get(number)
            if target is None:
                continue
            ticked = [m for m, s in row["boxes"].items() if s == TICKED]
            if len(ticked) == 1 and all(s != DOUBTFUL for s in row["boxes"].values()):
                b.labels.setdefault(target, {})[lid] = LABEL_CREDIT[ticked[0]]
                continue
            key = f"{bk}/label:{number}:{lid}"
            made = decided.get(key)
            cases.append(_case_from(key, "label", row["rec"], question=number, exam_question=target, option=lid,
                                    reading=",".join(m for m in ("r", "h", "w") if m in ticked),
                                    crop=row["rec"]["crops"].get(f"label:{number}:{lid}"), decided=made))
            b.labels.setdefault(target, {})[lid] = float(made["value"]) if made else None
        for number, q in sorted(choice.items()):
            target = place.get(number)
            if target is not None and not q["open"] and not b.answers.get(target):
                b.unanswered.append({"question": number, "exam_question": target, "page": q["page"]})
        result.append(b)

    if listed:
        _match_listed(result, cases, listed, student_page, decided)
    for b in result:
        b.open = sum(1 for c in cases if c.booklet == b.booklet and c.decided is None)

    unread = [{"booklet": bk, "personal": info["personal"]} for bk, info in booklets_info.items() if bk not in by_booklet]
    return {
        "exam": code,
        "sources": data["sources"],
        "booklets": [b.__dict__ for b in result],
        "cases": [c.__dict__ for c in cases],
        "open": sum(1 for c in cases if c.decided is None),
        "problems": problems,
        "unread": unread,
        "pages": len(data["pages"]),
        "old_print": old_print,  # printed by a Markwise whose booklets cannot be read: print again before the exam
        "questions": _marked_by_hand(exam) if any(c.kind in ("points", "label") for c in cases) else {},
    }


def _marked_by_hand(exam: Exam) -> dict[int, dict]:
    """The free-text and labelling questions by their place in the exam, in the exam's language, as the doubtful
    cases show them: whoever marks an answer on the screen needs the question and what is expected (Nicolas,
    2026-12-21)."""
    try:
        items = items_of(exam, Module.around(exam.root), strict=False)
    except Exception:  # noqa: BLE001 - without the pools the cases still show their crops
        return {}
    return {n: {"type": i.type, "points": i.points, "stem": i.stem, "code": i.code, "expected": i.expected,
                "notes": i.marking_notes, "labels": [{"id": lb["id"], "answer": lb.get("answer", "")} for lb in i.labels],
                "scene": {"title": i.vignette.title, "text": i.vignette.text} if i.vignette else None}
            for n, i in enumerate(items, 1) if i.type in ("free_text", "labels")}


# --- decisions ---------------------------------------------------------------------------------


def decide(exam: Exam, key: str, value, by: str = "") -> dict:
    """Record a person's decision on a case: "ticked" or "empty" for a box, the digits for a student number, the
    points for a point strip, 1, 0.5 or 0 for a marker of a labelling question; None takes a decision back. Every
    decision is also appended to the log."""
    kind = ("student" if key.endswith("/student") else "points" if "/points:" in key
            else "label" if "/label:" in key else "box")
    if value is None:
        entry = None
    elif kind == "box":
        if value not in (TICKED_STATE, EMPTY_STATE):
            raise ScanError("decision_invalid", f"a box is either {TICKED_STATE} or {EMPTY_STATE}, not {value!r}")
        entry = {"state": value}
    elif kind == "label":
        try:
            credit = float(str(value).replace(",", "."))
        except ValueError:
            credit = -1.0
        if credit not in LABEL_CREDIT.values():
            raise ScanError("decision_label_invalid", f"a marker is right (1), half right (0.5) or wrong (0): {value!r}")
        entry = {"value": credit}
    elif kind == "student":
        digits = str(value).strip()
        if not digits.isdigit():
            raise ScanError("decision_student_invalid", f"a student number has digits only: {value!r}")
        entry = {"value": digits}
    else:
        try:
            points = float(str(value).replace(",", "."))
        except ValueError:
            raise ScanError("decision_points_invalid", f"points are a number: {value!r}") from None
        if points < 0 or points * 2 != int(points * 2):
            raise ScanError("decision_points_invalid", f"points are whole or half and not negative: {value!r}")
        entry = {"value": points}
    known = {c["key"] for c in summary(exam)["cases"]}
    if key not in known and not (kind == "box" and _answer_box(exam, key)):
        raise ScanError("decision_unknown", f"there is no doubtful case {key}", key=key)
    folder = folder_of(exam)
    made = decisions(exam)
    if entry is None:
        made.pop(key, None)
    else:
        made[key] = {**entry, "by": by, "at": _now()}
    _save(folder / DECISIONS, made)
    with open(folder / LOG, "a", encoding="utf-8") as log:
        log.write(json.dumps({"key": key, "decision": entry, "by": by, "at": _now()}, ensure_ascii=False) + "\n")
    return summary(exam)


# --- looking through a booklet -------------------------------------------------------------------


def booklet_view(exam: Exam, booklet: str) -> dict:
    """A booklet page by page as it was read, for looking through it: every box with where it stands on the page
    image, what the scan read, what counts after the decisions, and the case it belongs to, if any. Positions are
    in mm on the image (the mark system with the canvas margin), and each page gives the image's size in mm."""
    s = summary(exam)
    b = next((x for x in s["booklets"] if x["booklet"] == booklet), None)
    if b is None:
        raise ScanError("scan_booklet_unknown", f"booklet {booklet} has not been read", booklet=booklet)
    lf = layout_file(exam)
    layout = json.loads(lf.read_text(encoding="utf-8"))
    variant = layout["variants"][str(b["variant"])]
    exam_ids = [(q.pool, q.id) for q in exam.questions]
    place = {q["number"]: exam_ids.index((q["pool"], q["id"])) + 1 for q in variant["questions"]
             if (q["pool"], q["id"]) in exam_ids}
    cases = {c["key"]: c for c in s["cases"] if c["booklet"] == booklet}
    data = readings(exam)
    recs: dict[int, dict] = {}
    for r in data["pages"]:  # the first reading of each page counts, as in `summary`
        if r.get("booklet") == booklet and r.get("exam") == data.get("exam") and r.get("page") is not None:
            recs.setdefault(r["page"], r)
    frame = page_layout(lf, 0, b["variant"], student=False)
    width = frame.width + 2 * CANVAS_MARGIN_MM
    height = frame.height + 2 * CANVAS_MARGIN_MM
    unanswered = {u["question"] for u in b["unanswered"]}
    pages = []
    for n in range(1, int(layout.get("pages_per_booklet") or 0) + 1):
        rec = recs.get(n)
        if rec is None:
            pages.append({"page": n, "missing": True, "boxes": []})
            continue
        specs = {spec.id: spec for spec in page_layout(lf, n, b["variant"], student=not b["personal"]).boxes}
        boxes = []
        for box_id, box in rec["boxes"].items():
            spec = specs.get(box_id)
            if spec is None:
                continue
            number = box["question"]
            if box["kind"] == "answer":
                key = f"{booklet}/{box_id}"
            elif box["kind"] == "points":
                key = f"{booklet}/points:{number}"
            elif box["kind"] == "label":
                key = f"{booklet}/label:{number}:{str(box['option']).split(':')[0]}"
            else:
                key = f"{booklet}/student"
            case = cases.get(key)
            state = box["state"]
            if box["kind"] == "answer" and case and case["decided"]:
                state = case["decided"]["state"]
            elif state == DOUBTFUL and not (case and case["decided"]):
                state = "open"
            boxes.append({
                "id": box_id, "kind": box["kind"], "x": spec.x + CANVAS_MARGIN_MM, "y": spec.y + CANVAS_MARGIN_MM,
                "size": spec.size, "question": number, "exam_question": place.get(number),
                "option": box["option"], "digit": box.get("digit"), "digit_position": box.get("digit_position"),
                "read": box["state"], "reason": box["reason"],
                "state": state, "case": key if case else None,
                "category": case["category"] if case else None, "decided": bool(case and case["decided"]),
                "unanswered": box["kind"] == "answer" and number in unanswered,
            })
        pages.append({"page": n, "missing": False, "boxes": boxes, "width": width, "height": height})
    return {"booklet": booklet, "name": b["name"], "student_number": b["student_number"], "variant": b["variant"],
            "pages": pages, "unanswered": b["unanswered"], "open": b["open"]}
