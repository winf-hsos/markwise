"""Typeset an exam with Typst: the question booklet, the answer sheet or the booklet with the boxes right below each
question, and the answer key.

Pages that are scanned carry the four corner marks and the page code of the answer sheet (see `markwise.sheet`); the
first page of each booklet also carries the tick grid for the student number. Every tick box holds an invisible
marker. After typesetting, Typst reports where each marker landed, so the positions the scan reader looks at come
from the typeset booklet itself, whatever the length of the questions. They are written to `layout.json` next to
the PDFs.

With shuffling (see `shuffle`) the booklets differ in the order of questions and options. Each variant is typeset
once to learn its length and its box positions; then all booklets are typeset together, each padded to the same
even number of pages, so that the reader can tell page and booklet from the place in the scan alone. With a
participant list (see `participants`) every listed participant gets a booklet with name and student number on its
first page instead of the grid for the student number; the spare booklets after them keep the grid.
"""

from __future__ import annotations

import json
import re
import shutil
import tempfile
from dataclasses import dataclass, field, replace
from datetime import date
from pathlib import Path

import typst

from . import participants as participant_list
from .exam import Exam
from .module import Module
from .pool import Pool
from .shuffle import LETTERS, Variant, label as variant_label, make_variant, variant_of_booklet
from .sheet.layout import BoxSpec, Layout, Rect, SheetParams
from .sheet import code as page_code
from .sheet.render import PEN_HINT, example_marks
from . import formulas
from .text import unwrap

PARAMS = SheetParams()
BOX = PARAMS.box_size
FONTS = '("Arial", "Liberation Sans", "DejaVu Sans")'
LAYOUT_FILE = "layout.json"
# Typst packages that come with Markwise, so that printing needs no internet: mitex sets LaTeX formulas.
PACKAGES = Path(__file__).parent / "typst"
MITEX = '#import "@preview/mitex:0.2.7": mi, mitex\n'

# Where the content of a scanned page may go: below the header (to 21 mm from the top) and above the footer with
# the corner marks and the page code (from 282 mm).
SCAN_TOP = 26
SCAN_BOTTOM = 22
SCAN_MARGINS = f"(top: {SCAN_TOP}mm, bottom: {SCAN_BOTTOM}mm, left: 22mm, right: 22mm)"
# The cover's text starts below the student number grid, which sits in the page background.
COVER_TOP = 108
PLAIN_MARGINS = "(top: 22mm, bottom: 22mm, left: 22mm, right: 22mm)"

FILES = {
    "de": {"folder": "Druck", "booklet": "Klausurheft.pdf", "sheet": "Antwortbogen.pdf",
           "inline": "Klausurheft mit Antworten.pdf", "key": "Lösungsschlüssel.pdf",
           "singles": "Einzelne Hefte", "one_booklet": "Heft {n}.pdf", "one_sheet": "Antwortbogen {n}.pdf"},
    "en": {"folder": "Print", "booklet": "Exam booklet.pdf", "sheet": "Answer sheet.pdf",
           "inline": "Exam booklet with answers.pdf", "key": "Answer key.pdf",
           "singles": "Single booklets", "one_booklet": "Booklet {n}.pdf", "one_sheet": "Answer sheet {n}.pdf"},
}

WORDS = {
    "de": {
        "vignette_one": "Zu Aufgabe {n}", "vignette_many": "Zu den Aufgaben {first}–{last}",
        "question": "Aufgabe", "points": "Punkte", "point": "Punkt", "date": "Datum", "time": "Bearbeitungszeit",
        "minutes": "Minuten", "total": "Gesamtpunktzahl", "name": "Name", "student": "Matrikelnummer",
        "booklet": "Heft", "page": "Seite", "examiners": "Prüfende",
        "how": "So beantworten Sie die Fragen",
        "choose": "Eine Antwort wählen Sie, indem Sie ihr Kästchen ankreuzen",
        "undo": ", und Sie nehmen sie zurück, indem Sie das Kästchen vollständig ausmalen",
        "pen": PEN_HINT["de"],
        "single": "Genau eine Antwort ist richtig.", "multiple": "Eine oder mehrere Antworten sind richtig.",
        "labels": "Schreiben Sie zu jeder Markierung den passenden Begriff.",
        "choice_all": "In allen Auswahlaufgaben gilt: {hint}",
        "labels_cover": "In Beschriftungsaufgaben schreiben Sie zu jeder Markierung den passenden Begriff auf die "
                        "Zeile.",
        "examiner_boxes": "Die grauen Kästchen lassen Sie bitte frei, sie sind für die Prüfenden: von links nach "
                          "rechts für {marks}.",
        "mark_r": "✓ richtig", "mark_h": "½ halb richtig", "mark_w": "✗ falsch", "and": "und",
        "also": "auch",
        "sheet_note": "Kreuzen Sie Ihre Antworten auf dem Antwortbogen an. Nur der Antwortbogen wird bewertet.",
        "inline_note": "Kreuzen Sie Ihre Antworten direkt unter den Fragen an. Bitte trennen Sie keine Seiten heraus.",
        "name_note": "In Druckschrift: Nachname, Vorname",
        "student_note": "Tragen Sie Ihre Matrikelnummer oben in die Felder ein, ganz links beginnend, und kreuzen "
                        "Sie darunter in jeder Spalte die passende Ziffer an. Ist Ihre Nummer kürzer, bleiben die "
                        "Spalten rechts leer.",
        "answers": "Antworten", "free_text_here": "Antwort zu Aufgabe {n} im Antwortbogen.",
        "examiners_only": "Nur für Prüfende", "key": "Lösungsschlüssel", "correct": "richtig",
        "expected": "Erwartete Antwort", "marking": "Hinweise zur Bewertung", "not_scanned": "wird nicht gescannt",
        "fold": "bitte nicht knicken", "group": "Gruppe",
        "personal_note": "Dieses Heft ist für Sie bestimmt. Prüfen Sie bitte Name und Matrikelnummer und melden Sie "
                         "sich, wenn etwas nicht stimmt.",
        "variant_keys": "Richtige Antworten je Heft", "variant_keys_groups": "Richtige Antworten je Gruppe",
        "scoring_how": "So wird bewertet",
        "score_single": "Einfachwahl: Die Punkte gibt es, wenn genau die richtige Antwort angekreuzt ist, sonst keine.",
        "score_multiple_all": "Mehrfachwahl: Die Punkte gibt es nur, wenn genau die richtigen Antworten angekreuzt "
                              "sind; fehlt ein Kreuz oder ist eins zu viel, gibt es keine.",
        "score_multiple_partial": "Mehrfachwahl: Jedes Kreuz bei einer richtigen Antwort bringt einen gleichen Anteil "
                                  "der Punkte, jedes Kreuz bei einer falschen zieht einen solchen Anteil ab; unter "
                                  "null Punkte fällt keine Aufgabe.",
        "score_labels": "Beschriftung: Jede Markierung zählt gleich viel.",
        "score_labels_half": "Beschriftung: Jede Markierung zählt gleich viel, eine halb richtige zur Hälfte.",
        "score_free_text": "Freitext: Die Punkte vergeben die Prüfenden nach der erwarteten Antwort.",
    },
    "en": {
        "vignette_one": "For question {n}", "vignette_many": "For questions {first}–{last}",
        "question": "Question", "points": "points", "point": "point", "date": "Date", "time": "Time",
        "minutes": "minutes", "total": "Total points", "name": "Name", "student": "Student number",
        "booklet": "Booklet", "page": "Page", "examiners": "Examiners",
        "how": "How to answer",
        "choose": "Choose an answer by ticking its box",
        "undo": ", and take it back by filling the box completely",
        "pen": PEN_HINT["en"],
        "single": "Exactly one answer is correct.", "multiple": "One or more answers are correct.",
        "labels": "Write the matching term next to each marker.",
        "choice_all": "In every choice question: {hint}",
        "labels_cover": "In labelling questions, write the matching term on the line next to each marker.",
        "examiner_boxes": "Please leave the grey boxes empty, they are for the examiners: from left to right for "
                          "{marks}.",
        "mark_r": "✓ right", "mark_h": "½ half right", "mark_w": "✗ wrong", "and": "and",
        "also": "also",
        "sheet_note": "Tick your answers on the answer sheet. Only the answer sheet is marked.",
        "inline_note": "Tick your answers right below the questions. Please do not tear out any pages.",
        "name_note": "In block letters: last name, first name",
        "student_note": "Write your student number into the fields at the top, starting at the far left, and tick "
                        "the matching digit in each column below. If your number is shorter, leave the columns on the "
                        "right empty.",
        "answers": "Answers", "free_text_here": "Answer question {n} on the answer sheet.",
        "examiners_only": "Examiners only", "key": "Answer key", "correct": "correct",
        "expected": "Expected answer", "marking": "Marking notes", "not_scanned": "not scanned",
        "fold": "please do not fold", "group": "Group",
        "personal_note": "This booklet is meant for you. Please check your name and student number, and speak up if "
                         "something is wrong.",
        "variant_keys": "Correct answers per booklet", "variant_keys_groups": "Correct answers per group",
        "scoring_how": "How answers are scored",
        "score_single": "Single choice: the points are given when exactly the correct answer is ticked, else none.",
        "score_multiple_all": "Multiple choice: the points are given only when exactly the correct answers are "
                              "ticked; with a tick missing or one too many there are none.",
        "score_multiple_partial": "Multiple choice: each tick on a correct answer earns an equal share of the points, "
                                  "each tick on a wrong one takes such a share off; no question falls below zero "
                                  "points.",
        "score_labels": "Labelling: every marker counts the same.",
        "score_labels_half": "Labelling: every marker counts the same, a half right one by half.",
        "score_free_text": "Free text: the examiners award the points by the expected answer.",
    },
}


class BookletError(Exception):
    """Something keeps the exam from being typeset; `code` names it for the interface."""

    def __init__(self, code: str, message: str, **params):
        super().__init__(message)
        self.code = code
        self.params = {k: str(v) for k, v in params.items()}


# --- the questions as the booklet shows them ---------------------------------------------


@dataclass
class Item:
    number: int
    id: str
    points: float
    type: str
    stem: str
    code: str = ""
    code_language: str = ""
    figures: list[Path] = field(default_factory=list)
    image_columns: int = 1
    options: list[dict] = field(default_factory=list)  # {id, text, correct, feedback}
    lines: int = 8
    half_points: bool = False
    expected: str = ""
    marking_notes: str = ""
    keep_order: bool = False  # the options are never shuffled
    labels: list[dict] = field(default_factory=list)  # labelling question: {id, answer, accept}
    vignette: "Scene | None" = None  # the situation the question refers to, printed before the first of its block


@dataclass
class Scene:
    """A vignette as the booklet shows it, in one language; `key` (pool|vignette) tells its questions apart."""
    key: str
    id: str
    title: str
    text: str
    code: str = ""
    code_language: str = ""
    figures: list[Path] = field(default_factory=list)
    image_columns: int = 1
    type: str = "vignette"  # so that it sets its figures and code as a question does


MONTHS_EN = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
             "November", "December")


def format_date(value: str, lang: str) -> str:
    """The exam date as people write it in the exam's language: 21.01.2027 in German, January 21, 2027 in English.
    The ISO form stays in exam.toml and the page codes; anything that is not a valid date is printed as it is."""
    try:
        day = date.fromisoformat(value)
    except (TypeError, ValueError):
        return value or ""
    if lang == "en":
        return f"{MONTHS_EN[day.month - 1]} {day.day}, {day.year}"
    return f"{day.day:02d}.{day.month:02d}.{day.year}"


def _pick(value, lang: str) -> str:
    return str(value.get(lang) or "") if isinstance(value, dict) else str(value or "")


def items_of(exam: Exam, module: Module, strict: bool = True) -> list[Item]:
    """The exam's questions in its language, in order; refuses an exam whose check finds errors, unless `strict` is
    False, as for a preview."""
    errors = [f for f in exam.check(module) if f.severity == "error"] if strict else []
    if errors:
        raise BookletError("booklet_errors", "the exam has errors: " + "; ".join(f.message for f in errors),
                           count=len(errors))
    if not exam.questions:
        raise BookletError("booklet_empty", "the exam has no questions")
    return [item_of(exam.open_pool(module, entry.pool), entry.id, exam.language, number, entry.points, entry.pool)
            for number, entry in enumerate(exam.questions, 1)]


def scene_of(pool: Pool, vid: str, lang: str, ref: str = "") -> Scene | None:
    """A vignette as the booklet shows it; None when the question names none or one the pool does not have."""
    if not vid or not pool.has_vignette(vid):
        return None
    v = pool.find_vignette(vid)
    return Scene(key=f"{ref or pool.root}|{vid}", id=vid, title=_pick(v.get("title"), lang), text=_pick(v.get("text"), lang),
                 code=_pick(v.get("code"), lang), code_language=str(v.get("code_language") or ""),
                 figures=[path for name in v.images if (path := pool.image_file(name)) is not None],
                 image_columns=v.image_columns)


def item_of(pool: Pool, qid: str, lang: str, number: int = 0, points: float = 0, ref: str = "") -> Item:
    """One question as the booklet shows it, in one language."""
    q = pool.find(qid)
    figures = [path for name in q.images if (path := pool.image_file(name)) is not None]
    options = [{"id": str(o.get("id")), "text": _pick(o.get("text"), lang), "correct": o.get("correct") is True,
                "feedback": _pick(o.get("feedback"), lang)} for o in q.options if isinstance(o, dict)]
    return Item(
        number=number, id=q.id, points=points, type=q.type, stem=_pick(q.get("stem"), lang),
        code=_pick(q.get("code"), lang), code_language=str(q.get("code_language") or ""), figures=figures,
        image_columns=q.image_columns, options=options, lines=int(q.get("lines") or 8),
        half_points=q.get("half_points") is True, expected=_pick(q.get("expected"), lang),
        marking_notes=_pick(q.get("marking_notes"), lang), keep_order=q.get("keep_order") is True,
        labels=[{"id": str(label.get("id")), "answer": _pick(label.get("answer"), lang),
                 "accept": _pick(label.get("accept"), lang)} for label in q.labels if isinstance(label, dict)],
        vignette=scene_of(pool, str(q.get("vignette") or ""), lang, ref),
    )


def variant_items(items: list[Item], variant: Variant) -> list[Item]:
    """The questions in the order of a variant, numbered by their place, with their options in the variant's order
    and lettered a, b, c … as shown; `orig` keeps each option's identifier."""
    out = []
    for place, index in enumerate(variant.order):
        item = items[index]
        by_id = {o["id"]: o for o in item.options}
        options = [{**by_id[oid], "id": LETTERS[k], "orig": oid} for k, oid in enumerate(variant.options[place])]
        out.append(replace(item, number=place + 1, options=options))
    return out


def variant_for(exam: Exam, items: list[Item], number: int) -> Variant:
    return make_variant(exam.shuffle, exam.seed, number, [[o["id"] for o in i.options] for i in items],
                        [i.keep_order for i in items], exam.section_of,
                        lambda index: items[index].vignette.key if items[index].vignette else None)


# --- Markdown to Typst ---------------------------------------------------------------------


def _s(text: str) -> str:
    """A Typst string literal."""
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n") + '"'


INLINE = re.compile(r"(`[^`\n]+`|\*\*[^*\n]+\*\*|\*[^*\n]+\*)")
LIST_ITEM = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+")


def _inline(text: str) -> str:
    """One line of question text as Typst markup: **bold**, *italic*, `code` and formulas (LaTeX, typeset by the
    package mitex); everything else stays literal."""
    out = []
    for kind, piece in formulas.split(text):
        if kind == formulas.INLINE:
            out.append(f"#mi({_s(piece)})")
        elif kind == formulas.DISPLAY:
            out.append(f"#mitex({_s(piece)})")
        elif kind == formulas.CODE:
            out.append(f"#raw({_s(piece[1:-1])})")
        else:
            out.append(_styled(piece))
    return "".join(out)


def _styled(text: str) -> str:
    """Running text without code or formulas: **bold** and *italic*; everything else stays literal."""
    out = []
    for part in INLINE.split(text):
        if not part:
            continue
        if part.startswith("`"):
            out.append(f"#raw({_s(part[1:-1])})")
        elif part.startswith("**"):
            out.append(f"#strong({_s(part[2:-2])})")
        elif part.startswith("*") and len(part) > 2:
            out.append(f"#emph({_s(part[1:-1])})")
        else:
            out.append(f"#{_s(part)}")
    return "".join(out)


def markdown(text: str) -> str:
    """Question text (Markdown as Markwise reads it) as Typst markup: paragraphs, lists, inline formatting."""
    blocks = []
    for block in re.split(r"\n\s*\n", unwrap(text or "")):
        lines = [line for line in block.split("\n") if line.strip()]
        if not lines:
            continue
        if all(LIST_ITEM.match(line) for line in lines):
            items = ", ".join(f"[{_inline(LIST_ITEM.sub('', line))}]" for line in lines)
            blocks.append(f"#list({items})")
        else:
            blocks.append("#linebreak()".join(_inline(line.strip()) for line in lines))
    return "\n\n".join(blocks)


# --- pieces of the booklet -----------------------------------------------------------------


def _preamble(lang: str) -> str:
    return (
        MITEX +
        f'#set text(font: {FONTS}, size: 10.5pt, lang: "{lang}")\n'
        "#set par(leading: 0.62em, spacing: 1.1em)\n"
        "#show raw: set text(font: (\"Cascadia Code\", \"Consolas\", \"DejaVu Sans Mono\"), size: 9pt)\n"
        # A tick box with its marker; the marker sits at the box's top-left corner.
        f"#let mwbox(id, kind: \"answer\", q: none, opt: none, pos: none, digit: none) = box(width: {BOX}mm, "
        f"height: {BOX}mm, stroke: {PARAMS.box_stroke_pt}pt + luma({PARAMS.box_stroke_grey}%), "
        "[#metadata((id: id, kind: kind, q: q, opt: opt, pos: pos, digit: digit))<mwbox>])\n"
        # A figure as wide as its place allows, but never taller than `cap`: a portrait figure gets narrower instead.
        "#let mwfigure(path, cap) = layout(region => {\n"
        "  let natural = measure(image(path))\n"
        "  image(path, width: calc.min(region.width, cap * (natural.width / natural.height)))\n"
        "})\n"
        # The options of a choice question: in two columns, read row by row, when every text fits on one line of a
        # half column; otherwise one below the other. `cells` holds per option its box, letter and text.
        # `letter` is the width of the letter column, 0mm when the exam leaves the letters out.
        f"#let mwoptions(texts, cells, letter: 5mm) = layout(region => {{\n"
        f"  let half = (region.width - {OPTION_GAP}mm) / 2 - {BOX + 1.5 + 3}mm - letter\n"
        "  let short = texts.all(t => measure(t).width <= half)\n"
        f"  if short {{ grid(columns: ({BOX + 1.5}mm, letter, 1fr, {BOX + 1.5}mm, letter, 1fr), row-gutter: {OPTION_ROW_GAP}mm, "
        f"column-gutter: (1.5mm, 1.5mm, {OPTION_GAP}mm, 1.5mm, 1.5mm), ..cells.flatten()) }}\n"
        f"  else {{ grid(columns: ({BOX + 1.5}mm, letter, 1fr), row-gutter: {OPTION_ROW_GAP}mm, column-gutter: 1.5mm, "
        "..cells.flatten()) }\n"
        "})\n"
        # A labelling question's figure with its rows: a portrait figure stands left of the rows, so that the question
        # is only as tall as the figure; any other figure stands above them as usual.
        "#let mwlabelled(path, side, below, rows) = layout(region => {\n"
        "  let natural = measure(image(path))\n"
        f"  if natural.height > natural.width {{ grid(columns: ({SIDE_FIGURE}%, 1fr), column-gutter: 6mm, "
        "align: (left + top, left + horizon), mwfigure(path, side), rows) }\n"
        "  else { block(width: 70%, mwfigure(path, below)); rows }\n"
        "})\n"
    )


FIGURE_HEIGHT = 100  # mm: the tallest a figure is printed, so that a question with a portrait figure fits on a page
PAGE_ROOM = 297 - SCAN_TOP - SCAN_BOTTOM  # mm of text height on a booklet page
LABEL_ROW = 10.5  # mm per marker row of a labelling question
LABEL_EXTRA = 38  # mm for heading and a stem of up to three lines of a labelling question
SIDE_FIGURE = 40  # per cent of the text width for a portrait figure beside the rows of a labelling question
OPTION_GAP = 8  # mm between the two columns of short options
OPTION_ROW_GAP = 2.5  # mm between option rows, so that their boxes stand 7 mm apart as on the answer sheet
QUESTION_GAP = 7  # mm between two questions
NUMBER_COLUMN = 8  # mm for the question number left of the question


def exam_words(lang: str, items: list[Item]) -> dict:
    """The words of the booklet for this exam, with `on_cover`: the kinds of question whose hint the cover gives
    once instead of every question. Choice questions are said there when the exam has only one kind of them, so
    that a hint at the question never gives away more than the cover; labelling questions always, with what the
    examiner's boxes mean (`half_marks`: whether any of them allows half right)."""
    words = dict(WORDS[lang])
    choice = {i.type for i in items if i.type in ("single", "multiple")}
    labels = [i for i in items if i.type == "labels"]
    words["on_cover"] = (choice if len(choice) == 1 else set()) | ({"labels"} if labels else set())
    words["half_marks"] = any(i.half_points for i in labels)
    return words


def _examiner_legend(words: dict) -> str:
    marks = [words["mark_r"]] + ([words["mark_h"]] if words.get("half_marks") else []) + [words["mark_w"]]
    return words["examiner_boxes"].format(marks=", ".join(marks[:-1]) + f" {words['and']} {marks[-1]}")


def _cover_hints(words: dict) -> list[str]:
    """What the cover says once for whole kinds of question, as Typst content; the legend of the examiner's boxes
    stands in bold on a line of its own, so that nobody writes into them."""
    on = words.get("on_cover", set())
    hints = [words["choice_all"].format(hint=words[kind]) for kind in ("single", "multiple") if kind in on]
    out = [f"text(size: 9.5pt, {_s(hint)})" for hint in hints]
    if "labels" in on:
        out.append(f"text(size: 9.5pt, {_s(words['labels_cover'])})")
        out.append(_legend_text(words))
    return out


def _scoring_rules(exam: Exam, items: list[Item], words: dict) -> str:
    """How the questions of the exam are scored, one line per kind of question it has, as grading.score and
    grading.label_score do it: the students should know before they start whether a wrong tick costs points."""
    kinds = {i.type for i in items}
    rules = []
    if "single" in kinds:
        rules.append(words["score_single"])
    if "multiple" in kinds:
        rules.append(words["score_multiple_partial" if exam.scoring == "partial" else "score_multiple_all"])
    if "labels" in kinds:
        rules.append(words["score_labels_half" if words.get("half_marks") else "score_labels"])
    if "free_text" in kinds:
        rules.append(words["score_free_text"])
    if not rules:
        return ""
    lines = ", ".join(f"text(size: 9.5pt, {_s(rule)})" for rule in rules)
    return (f"#v(1mm)#text(weight: \"bold\", {_s(words['scoring_how'])})#parbreak()"
            f"#list(spacing: 1.2mm, {lines})")


def _legend_text(words: dict) -> str:
    return f"text(size: 9.5pt, weight: \"bold\", {_s(_examiner_legend(words))})"


def figure_height(item: Item) -> float:
    """The tallest a figure of this question may be printed, in mm. A labelling question keeps room for one row per
    marker below its figure, so that the whole question fits on one page; it never gets smaller than 40 mm."""
    if item.type != "labels":
        return FIGURE_HEIGHT
    return max(40.0, min(FIGURE_HEIGHT, PAGE_ROOM - LABEL_EXTRA - LABEL_ROW * len(item.labels)))


def _figures(item: Item, names: dict[Path, str]) -> str:
    if not item.figures:
        return ""
    columns = max(1, min(item.image_columns, len(item.figures)))
    cap = f"{figure_height(item):g}mm"
    cells = ", ".join(f'mwfigure("{names[path]}", {cap})' for path in item.figures)
    width = "100%" if columns > 1 else "70%"
    return f"#block(width: {width}, grid(columns: {columns}, gutter: 5mm, {cells}))\n"


def _code(item: Item) -> str:
    if not item.code.strip():
        return ""
    lang = f", lang: {_s(item.code_language)}" if item.code_language else ""
    return (f"#block(width: 100%, inset: 3mm, radius: 1.5mm, fill: luma(96%), "
            f"raw(block: true{lang}, {_s(item.code.rstrip())}))\n")


def _stem(item: Item, words: dict) -> str:
    """The question text with the points right of its first line, then, unless the cover says it once for every
    question of this kind, what kind of answer is expected."""
    unit = words["point"] if item.points == 1 else words["points"]
    shown = item.type in ("single", "multiple", "labels") and item.type not in words.get("on_cover", ())
    hint = words[item.type] if shown else ""
    return (f"#grid(columns: (1fr, auto), column-gutter: 4mm, [{markdown(item.stem)}], "
            f"pad(top: 0.15em, text(size: 9pt, fill: luma(35%), {_s(f'{item.points:g} {unit}')})))\n"
            + (f"#block(above: 1.5mm, text(size: 8.5pt, fill: luma(40%), {_s(hint)}))\n" if hint else "\n"))


def _point_strip(item: Item, words: dict) -> str:
    """The grey boxes in which the examiner ticks the points of a free-text answer."""
    top = int(item.points)
    cells = []
    for value in range(top + 1):
        cells.append(f"stack(spacing: 1mm, align(center, text(size: 7pt, \"{value}\")), "
                     f"mwbox(\"p{item.number}-{value}\", kind: \"points\", q: {item.number}, opt: \"{value}\"))")
    if item.half_points:
        cells.append(f"stack(spacing: 1mm, align(center, text(size: 7pt, \"½\")), "
                     f"mwbox(\"p{item.number}-h\", kind: \"points\", q: {item.number}, opt: \"h\"))")
    return (f"#block(breakable: false, inset: 2.5mm, radius: 1mm, fill: luma(93%), grid(columns: 2, gutter: 4mm, "
            f"align(horizon, text(size: 8pt, fill: luma(30%), {_s(words['examiners_only'])})), "
            f"grid(columns: {len(cells)}, column-gutter: 2.2mm, {', '.join(cells)})))\n")


LABEL_MARKS = (("r", "✓"), ("h", "½"), ("w", "✗"))  # right, half, wrong: the examiner ticks exactly one


def label_marks(half_points: bool) -> list[str]:
    """The boxes of one marker's row, in print order."""
    return [k for k, _ in LABEL_MARKS if half_points or k != "h"]


def _label_rows(item: Item, words: dict) -> str:
    """A labelling question's answer: per marker its letter, a line to write the term on, and the examiner's boxes
    right, (half,) wrong, in a grey column under their signs and "Examiners only"; the cover says once
    in bold that they stay empty."""
    marks = [(k, sign) for k, sign in LABEL_MARKS if k in label_marks(item.half_points)]
    # fixed columns as wide as a box, so that each sign stands exactly over its box in the rows below
    columns = f"({', '.join([f'{BOX}mm'] * len(marks))})"
    signs = ", ".join(f"align(center, text(size: 7pt, fill: luma(30%), {_s(sign)}))" for _, sign in marks)
    # "Examiners only" centred over the signs; placed, so that it never widens the column of boxes
    only = (f"align(center, box(height: 2.6mm, place(center + bottom, box(width: 30mm, align(center, "
            f"text(size: 7pt, fill: luma(30%), {_s(words['examiners_only'])}))))))")
    rows = [f"[], [], stack(spacing: 1.2mm, {only}, "
            f"block(inset: (x: 2mm), grid(columns: {columns}, column-gutter: 2.2mm, {signs})))"]
    for label in item.labels:
        lid = label["id"]
        boxes = ", ".join(f"mwbox(\"l{item.number}-{lid}-{k}\", kind: \"label\", q: {item.number}, "
                          f"opt: \"{lid}:{k}\")" for k, _ in marks)
        rows.append(f"text(weight: \"bold\", {_s(lid + ')')}), "
                    "block(width: 100%, height: 9mm, stroke: (bottom: 0.4pt + luma(70%))), "
                    f"block(fill: luma(93%), inset: (x: 2mm, y: 2mm), radius: 1mm, "
                    f"grid(columns: {columns}, column-gutter: 2.2mm, {boxes}))")
    # bottom-aligned, so that each marker's boxes stand level with its line
    return (f"#block(width: 100%, inset: (left: 2mm), grid(columns: (9mm, 1fr, auto), column-gutter: 4mm, "
            f"align: bottom, row-gutter: 1.5mm, {', '.join(rows)}))\n")


ANSWER_LINE_MM = 8  # height of one line of a free-text answer
ANSWER_LINE = f"block(width: 100%, height: {ANSWER_LINE_MM}mm, above: 0mm, below: 0mm, breakable: false, stroke: (bottom: 0.4pt + luma(70%)))"
KEEP_LINES = 2  # lines of an answer area that stay together at either side of a page break
STRIP_GAP = 4  # mm between the last answer line and the examiners' strip, so that the two stand apart clearly


def _answer_area(count: int, strip: str) -> str:
    """The lines of a free-text answer and the examiners' strip below them. A long area may run on to the next
    page, but only between lines and with at least two of them on either side: the last two stay with the strip,
    so that the strip never stands alone at the top of a page (Nicolas, 2026-12-16). A short area stays whole."""
    count = max(count, 1)
    strip = f"#v({STRIP_GAP}mm){strip}"
    lines = lambda n: "".join(f"#{ANSWER_LINE}" for _ in range(n))  # noqa: E731
    if count < 2 * KEEP_LINES:
        return f"#block(width: 100%, breakable: false, [{lines(count)}{strip}])\n"
    return (f"#block(width: 100%, breakable: false, below: 0mm, [{lines(KEEP_LINES)}])"
            + lines(count - 2 * KEEP_LINES)
            + f"#block(width: 100%, breakable: false, above: 0mm, [{lines(KEEP_LINES)}{strip}])\n")


def _question(item: Item, words: dict, names: dict[Path, str], boxes: bool, free_text_answers: bool) -> str:
    """One question; with `boxes` the tick boxes stand left of the options and free text gets its answer area."""
    beside = (free_text_answers and item.type == "labels" and len(item.figures) == 1 and not item.code.strip())
    out = [_stem(item, words)]
    if not beside:
        out += [_figures(item, names), _code(item)]
    if free_text_answers and item.type == "free_text":
        # the text of the question stays with the first lines of its answer, never alone at the foot of a page
        out = [f"#block(sticky: true, width: 100%, [{''.join(out)}])\n"]
    if item.type in ("single", "multiple"):
        texts, cells = [], []
        for option in item.options:
            mark = (f"mwbox(\"q{item.number}{option['id']}\", q: {item.number}, opt: \"{option['id']}\")"
                    if boxes else "[]")
            text = f"[{markdown(option['text'])}]"
            texts.append(text)
            letter = f"text(fill: luma(45%), \"{option['id']}\")" if words.get("letters", True) else "[]"
            cells.append(f"({mark}, {letter}, {text})")
        width = "" if words.get("letters", True) else ", letter: 0mm"
        out.append(f"#mwoptions(({', '.join(texts)},), ({', '.join(cells)},){width})\n")
    elif beside:
        # the figure and its rows decide in Typst whether they stand side by side, from the figure's shape
        out.append(f"#mwlabelled(\"{names[item.figures[0]]}\", {FIGURE_HEIGHT}mm, {figure_height(item):g}mm, "
                   f"[{_label_rows(item, words)}])\n")
    elif free_text_answers and item.type == "labels":
        out.append(_label_rows(item, words))
    elif free_text_answers:
        out.append(_answer_area(item.lines, _point_strip(item, words)))
    else:
        out.append(f"#text(size: 9pt, style: \"italic\", {_s(words['free_text_here'].format(n=item.number))})\n")
    # A choice or labelling question stays on one page with its figure; a free-text question may run on with its lines.
    breakable = "true" if item.type == "free_text" else "false"
    # the number in bold left of the question, everything else indented beside it
    return (f"#block(breakable: {breakable}, below: {QUESTION_GAP}mm, grid(columns: ({NUMBER_COLUMN}mm, 1fr), "
            f"text(weight: \"bold\", \"{item.number}\"), [{''.join(out)}]))\n")


def _points(value: float, words: dict) -> str:
    return f"{value:g} {words['point'] if value == 1 else words['points']}"


def _sections_at(exam: Exam) -> dict[int, list]:
    """The sections that start before each question, by its place; sections without questions are left out."""
    starts: dict[int, list] = {}
    for section in sorted(exam.sections, key=lambda s: s.before):
        if section.before < len(exam.questions):
            starts.setdefault(section.before, []).append(section)
    # Of several sections before the same question only the last one has questions.
    return {at: [sections[-1]] for at, sections in starts.items()}


def _section_heading(exam: Exam, section, words: dict) -> str:
    """A section's title with its points, a rule, and its note; it stays on the page of its first question."""
    note = f"#text(size: 9.5pt, style: \"italic\", {_s(section.note)})" if section.note.strip() else ""
    return (f"#block(sticky: true, above: 8mm, below: 6mm, width: 100%, [#grid(columns: (1fr, auto), align: bottom, "
            f"text(size: 13pt, weight: \"bold\", {_s(section.title)}), "
            f"text(size: 9.5pt, fill: luma(35%), {_s(_points(exam.section_points(section), words))}))"
            f"#v(-2mm)#line(length: 100%, stroke: 0.6pt)#v(-1mm){note}])\n")


def _with_sections(exam: Exam, items: list[Item], words: dict, render, names: dict[Path, str] | None = None) -> str:
    """The questions in their order, each section's heading before its first question, and each vignette before
    the first question of its block."""
    starts = _sections_at(exam)
    out = []
    for index, item in enumerate(items):
        out.extend(_section_heading(exam, s, words) for s in starts.get(index, []))
        scene = item.vignette
        if scene and (index == 0 or not items[index - 1].vignette or items[index - 1].vignette.key != scene.key):
            block = [item.number]
            for following in items[index + 1:]:
                if not following.vignette or following.vignette.key != scene.key:
                    break
                block.append(following.number)
            out.append(_vignette(scene, block, words, names or {}))
        out.append(render(item))
    return "".join(out)


def _vignette(scene: Scene, numbers: list[int], words: dict, names: dict[Path, str]) -> str:
    """A vignette in a lightly grey box: its title, which questions refer to it, its text, figures and code. It stays
    with the first of its questions, and a long one may run on to the next page."""
    refers = (words["vignette_one"].format(n=numbers[0]) if len(numbers) == 1
              else words["vignette_many"].format(first=numbers[0], last=numbers[-1]))
    head = (f"#grid(columns: (1fr, auto), column-gutter: 4mm, text(weight: \"bold\", {_s(scene.title)}), "
            f"text(size: 8.5pt, fill: luma(35%), {_s(refers)}))\n")
    body = markdown(scene.text) + "\n" + _figures(scene, names) + _code(scene)
    return (f"#block(sticky: true, breakable: true, width: 100%, inset: 4mm, radius: 1.5mm, fill: luma(96%), "
            f"below: 6mm, [{head}{body}])\n")


def _how_to_tick(words: dict) -> str:
    """How to choose and take back an answer, with a small ticked and a blackened box, and which pens to use."""
    cross, filled = example_marks(f"{PARAMS.box_stroke_pt}pt + luma({PARAMS.box_stroke_grey}%)")
    return (f"#text(size: 9.5pt)[#{_s(words['choose'])} #{cross}#{_s(words['undo'])} #{filled}. "
            f"#{_s(words['pen'])}]")


def _cover_text(exam: Exam, items: list[Item], words: dict, module: Module, note: str) -> str:
    total = sum(i.points for i in items)
    facts = [(words["date"], format_date(exam.date, exam.language))]
    if exam.duration:
        facts.append((words["time"], f"{exam.duration} {words['minutes']}"))
    facts.append((words["total"], f"{total:g}"))
    if exam.examiners:
        facts.append((words["examiners"], ", ".join(exam.examiners)))
    # The parts of the exam with their points, so that the students can plan their time, unless the exam leaves
    # them out; the parts still head their questions inside the booklet.
    if not exam.hide_parts:
        for sections in _sections_at(exam).values():
            for section in sections:
                facts.append((section.title, _points(exam.section_points(section), words)))
    rows = ", ".join(f"text(fill: luma(35%), {_s(k)}), {_s(v)}" for k, v in facts)
    return (
        f"#text(size: 9pt, fill: luma(35%), {_s(module.display_name(exam.language))})\n\n"
        f"#text(size: 18pt, weight: \"bold\", {_s(exam.title)})\n\n"
        f"#grid(columns: 2, column-gutter: 6mm, row-gutter: 2.5mm, {rows})\n\n"
        f"#v(4mm)#block(width: 100%, inset: 4mm, radius: 1.5mm, stroke: 0.5pt + luma(75%), [#text(weight: \"bold\", "
        f"{_s(words['how'])})#parbreak(){_how_to_tick(words)}#parbreak()"
        + "".join(f"#{hint}#parbreak()" for hint in _cover_hints(words))
        + f"#text(size: 9.5pt, {_s(note)})#parbreak(){_scoring_rules(exam, items, words)}])\n"
    )


def _scanned_page_setup(exam_code: str, words: dict, title: str) -> str:
    """Page set-up for scanned pages: corner marks, page code per page, and on each booklet's first page either the
    grid for the student number with a line for the name, or the participant's name and student number.

    The caller defines `pages-per-booklet`, `codes` (page code SVG by "booklet place-page") and `booklets` (per place
    in the PDF: number, group, name, student); without them yet, placeholders of the same size stand in."""
    p = PARAMS
    marks = ", ".join(f"({cx}mm, {cy}mm)" for cx, cy in p.mark_centres_page)
    code_width = round(page_code.CELLS * p.code_cell, 3)
    code_left = round(p.code_right - code_width, 3)
    grid = []
    for pos in range(p.student_digits):
        x = p.student_left + pos * p.student_col_pitch
        grid.append(f"place(top + left, dx: {x - 0.5}mm, dy: 30mm, rect(width: {p.box_size + 1}mm, height: 7mm, "
                    "stroke: 0.4pt + luma(65%)))")
        for digit in range(10):
            y = p.student_top + digit * p.student_row_pitch
            grid.append(f"place(top + left, dx: {x}mm, dy: {y}mm, mwbox(\"s{pos + 1}-{digit}\", kind: \"student\", "
                        f"pos: {pos}, digit: {digit}))")
    for digit in range(10):
        y = p.student_top + digit * p.student_row_pitch
        grid.append(f"place(top + left, dx: {p.student_left - 5.5}mm, dy: {y}mm, box(width: 4mm, height: {p.box_size}mm, "
                    f"align(right + horizon, text(size: 8pt, \"{digit}\"))))")
    grid.append(f"place(top + left, dx: {p.student_left - 6}mm, dy: 24.5mm, text(size: 9pt, weight: \"bold\", "
                f"{_s(words['student'])}))")
    grid.append(f"place(top + left, dx: 84mm, dy: 28mm, grid(columns: (auto, 60mm), column-gutter: 2mm, "
                f"align(bottom, text(size: 9pt, weight: \"bold\", {_s(words['name'] + ':')})), "
                "block(width: 100%, height: 7mm, stroke: (bottom: 0.5pt))))")
    # how to write the name, so that it can be read, by a person and by a machine (Nicolas, 2026-12-21)
    grid.append(f"place(top + left, dx: 84mm, dy: 35.8mm, block(width: 72mm, align(right, text(size: 7.5pt, "
                f"fill: luma(35%), {_s(words['name_note'])}))))")
    grid.append(f"place(top + left, dx: 84mm, dy: 42mm, block(width: 74mm, text(size: 8.5pt, {_s(words['student_note'])})))")
    person = (f"place(top + left, dx: 22mm, dy: 27mm, block(width: 136mm, grid(columns: (auto, 1fr), column-gutter: 4mm, "
              f"row-gutter: 3mm, text(size: 9pt, fill: luma(30%), {_s(words['name'])}), "
              "text(size: 13pt, weight: \"bold\", info.name), "
              f"text(size: 9pt, fill: luma(30%), {_s(words['student'])}), "
              "text(size: 13pt, weight: \"bold\", info.student))))")
    person_note = (f"place(top + left, dx: 22mm, dy: 46mm, block(width: 136mm, text(size: 8.5pt, "
                   f"{_s(words['personal_note'])})))")
    return (
        f"#let marks = ({marks},)\n"
        "#let page-in-booklet(abs) = calc.rem(abs - 1, pages-per-booklet) + 1\n"
        "#let booklet-of(abs) = calc.quo(abs - 1, pages-per-booklet) + 1\n"
        f"#set page(width: {p.page_width}mm, height: {p.page_height}mm, margin: {SCAN_MARGINS}, background: context {{\n"
        f"  for (cx, cy) in marks {{ place(top + left, dx: cx - {p.mark_size / 2}mm, dy: cy - {p.mark_size / 2}mm, "
        f"rect(width: {p.mark_size}mm, height: {p.mark_size}mm, fill: black)) }}\n"
        "  let abs = here().page()\n"
        "  let pb = page-in-booklet(abs)\n"
        "  let bk = booklet-of(abs)\n"
        "  let info = booklets.at(bk - 1, default: (number: str(bk), group: \"\", name: none, student: none))\n"
        "  let key = str(bk) + \"-\" + str(pb)\n"
        f"  place(top + left, dx: {code_left}mm, dy: {p.code_top}mm, if key in codes {{ image(bytes(codes.at(key)), "
        f"format: \"svg\", width: {code_width}mm) }} else {{ rect(width: {code_width}mm, height: {p.code_height}mm, "
        "stroke: 0.5pt + luma(85%)) })\n"
        f"  let group = if info.group != \"\" {{ {_s(' · ' + words['group'] + ' ')} + info.group }} else {{ \"\" }}\n"
        # the exam's title on the left and, on the same line and baseline, code, booklet and page on the right
        # (Nicolas, 2026-12-16), so that the header takes a single line
        f"  place(top + left, dx: 22mm, dy: 11.5mm, box(width: {p.page_width - 44:g}mm, "
        f"[#text(size: 11pt, weight: \"bold\", {_s(title)})#h(1fr)#text(size: 8.5pt, fill: luma(30%), "
        f"{_s(exam_code + ' · ' + words['booklet'] + ' ')} + info.number + group + {_s(' · ' + words['page'] + ' ')} "
        "+ str(pb))]))\n"
        # the footer names exam and fold, never the tool that printed it (Nicolas, 2026-12-21)
        f"  place(top + left, dx: 22mm, dy: {p.code_top - 0.5}mm, box(width: {code_left - 26}mm, height: 4mm, "
        f"align(left + horizon, text(size: 7pt, fill: luma(40%), {_s(exam_code + ' · ' + words['fold'])}))))\n"
        f"  if pb == 1 and info.name != none {{ {person}; {person_note} }}\n"
        f"  else if pb == 1 {{ {'; '.join(grid)} }}\n"
        "})\n"
    )


def _positions_query() -> str:
    return ("#context [#metadata((boxes: query(<mwbox>).map(m => (v: m.value, page: m.location().page(), "
            "x: m.location().position().x / 1mm, y: m.location().position().y / 1mm)), "
            "starts: query(<mwstart>).map(m => (v: m.value, page: m.location().page()))))<mwpos>]\n")


# --- compiling ----------------------------------------------------------------------------------


@dataclass
class Typeset:
    pdf: bytes
    boxes: list[dict]
    pages: int
    starts: list[dict] = field(default_factory=list)  # where each variant begins, with `query`


def _compile(body: str, build: Path, query: bool) -> Typeset:
    source = build / "main.typ"
    source.write_text(body + (_positions_query() if query else ""), encoding="utf-8")
    pdf = typst.compile(str(source), root=str(build), package_path=str(PACKAGES))
    boxes, starts = [], []
    if query:
        found = json.loads(typst.query(str(source), "<mwpos>", field="value", one=True, root=str(build)))
        boxes, starts = found["boxes"], found["starts"]
    import pymupdf
    with pymupdf.open(stream=pdf, filetype="pdf") as doc:
        pages = doc.page_count
    return Typeset(pdf, boxes, pages, starts)


# --- which booklets ----------------------------------------------------------------------------


@dataclass
class BookletPlan:
    place: int  # 1, 2 … in the PDF
    number: int  # printed on the booklet and in its page code
    variant: int
    person: participant_list.Participant | None = None


def plan_booklets(exam: Exam, count: int = 1) -> list[BookletPlan]:
    """One booklet per participant of the exam's list, then its spares; without a list, or when the exam asks for
    anonymous booklets, `count` anonymous ones."""
    people = [] if exam.anonymous else participant_list.load(exam)
    if people:
        numbers: list[tuple[int, participant_list.Participant | None]] = [(p.booklet, p) for p in people]
        first_spare = max(p.booklet for p in people) + 1
        numbers += [(n, None) for n in range(first_spare, first_spare + max(0, exam.spares))]
    else:
        numbers = [(n, None) for n in range(1, max(1, int(count)) + 1)]
    return [BookletPlan(place, number, variant_of_booklet(exam.shuffle, number), person)
            for place, (number, person) in enumerate(numbers, 1)]


def _code_dict(code: str, plans: list[BookletPlan], pages: int) -> str:
    entries = []
    for plan in plans:
        for pg in range(1, pages + 1):
            svg = page_code.svg(page_code.encode(code, pg, plan.number), PARAMS.code_cell, PARAMS.code_height)
            entries.append(f"\"{plan.place}-{pg}\": {_s(svg)}")
    return "#let codes = (" + ", ".join(entries) + (",)" if len(entries) == 1 else ")") + "\n"


def _booklets_dict(exam: Exam, plans: list[BookletPlan]) -> str:
    rows = []
    for plan in plans:
        person = plan.person
        rows.append(f"(number: {_s(f'{plan.number:03d}')}, group: {_s(variant_label(exam.shuffle, plan.variant))}, "
                    f"name: {_s(person.name or person.last_name) if person else 'none'}, "
                    f"student: {_s(person.student_number) if person else 'none'})")
    return "#let booklets = (" + ", ".join(rows) + ("," if len(rows) == 1 else "") + ")\n"


@dataclass
class Scanned:
    pdf: bytes
    boxes: dict[int, list[dict]]  # per variant, pages counted within the booklet
    student: list[dict]  # the grid for the student number on the first page
    pages_per_booklet: int
    lengths: dict[int, int]  # pages of each variant before padding


def _scanned(contents: dict[int, str], setup: str, code: str, exam: Exam, plans: list[BookletPlan],
             build: Path) -> Scanned:
    """Typeset scanned booklets in two passes: first each variant once, to learn its length and where its boxes are;
    then all booklets with their page codes, each padded to the same even number of pages, so that the place of a page
    in the scan says which booklet and page it is, and double-sided copies of two booklets never share a sheet."""
    variants = sorted(contents)
    # The marker that tells where a variant starts stays in the final booklets, so that both passes set the same.
    marked = {v: f"#metadata({v})<mwstart>\n" + contents[v] for v in variants}
    head = "#let pages-per-booklet = 100000\n#let codes = (:)\n#let booklets = ()\n"
    first = _compile(head + setup + "\n#pagebreak()\n".join(marked[v] for v in variants), build, query=True)
    starts = sorted((s["page"], int(s["v"])) for s in first.starts)
    lengths = {v: (starts[i + 1][0] if i + 1 < len(starts) else first.pages + 1) - page
               for i, (page, v) in enumerate(starts)}
    per_booklet = max(lengths.values())
    per_booklet += per_booklet % 2
    start_of = {v: page for page, v in starts}
    boxes: dict[int, list[dict]] = {v: [] for v in variants}
    student = []
    for box in first.boxes:
        if box["v"]["kind"] == "student":
            if box["page"] == 1:
                student.append(box)
            continue
        v = max(s for s in starts if s[0] <= box["page"])[1]
        boxes[v].append({**box, "page": box["page"] - start_of[v] + 1})
    parts = [marked[plan.variant] + "\n#pagebreak()#hide[.]\n" * (per_booklet - lengths[plan.variant]) for plan in plans]
    full = (f"#let pages-per-booklet = {per_booklet}\n" + _code_dict(code, plans, per_booklet) + _booklets_dict(exam, plans)
            + setup + "\n#pagebreak()\n".join(parts))
    final = _compile(full, build, query=False)
    expected = per_booklet * len(plans)
    if final.pages != expected:
        raise BookletError("booklet_pages", f"the booklets came out with {final.pages} pages, expected {expected}")
    return Scanned(final.pdf, boxes, student, per_booklet, lengths)


# --- the layout for the reader ----------------------------------------------------------------


def _layout_boxes(found: list[dict]) -> list[dict]:
    """Marker positions (top-left of each box, page coordinates) as box centres in the mark system."""
    origin = PARAMS.mark_centres_page[0]
    out = []
    for entry in found:
        v = entry["v"]
        out.append({
            "page": entry["page"], "id": v["id"], "kind": v["kind"],
            "x": round(entry["x"] + BOX / 2 - origin[0], 3), "y": round(entry["y"] + BOX / 2 - origin[1], 3),
            "size": BOX, "question": v.get("q"), "option": v.get("opt"),
            "digit_position": v.get("pos"), "digit": v.get("digit"),
        })
    return out


def page_layout(layout_file: Path | str, page: int, variant: int = 0, student: bool = True) -> Layout:
    """The reader's layout for one page of a booklet of a variant, from `layout.json`; `student` False for a
    personalised booklet, which has no grid for the student number."""
    data = json.loads(Path(layout_file).read_text(encoding="utf-8"))
    if data.get("version", 1) >= 2:
        entries = data["variants"][str(variant)]["boxes"] + (data["student"] if page == 1 and student else [])
    else:
        entries = data["boxes"]
    p = PARAMS
    tl, tr, br, _ = p.mark_centres_page
    qr = Rect(p.qr_left - tl[0], p.qr_top - tl[1], p.qr_size, p.qr_size)  # where older prints have their QR code
    boxes = [BoxSpec(**{k: v for k, v in b.items() if k != "page"}) for b in entries if b["page"] == page]
    return Layout(params=p, width=tr[0] - tl[0], height=br[1] - tl[1], origin=tl, qr=qr, boxes=boxes)


# --- the documents --------------------------------------------------------------------------


def exam_code(exam: Exam) -> str:
    """A short identifier for the page codes (and the codes of older prints): the date and the initials of the title."""
    initials = "".join(word[0] for word in re.findall(r"[A-Za-zÄÖÜäöü0-9]+", exam.title))[:5].upper()
    return f"{exam.date.replace('-', '')}-{initials or 'EX'}"


@dataclass
class Printed:
    folder: Path
    files: list[Path]
    pages_per_booklet: int
    booklets: int
    singles: Path | None = None  # the subfolder with each booklet as a PDF of its own, if the exam asks for it
    single_files: int = 0


def _question_booklets(exam: Exam, shown: dict[int, list[Item]], plans: list[BookletPlan], words: dict,
                       module: Module, names: dict[Path, str], lang: str) -> str:
    """The question booklet for an exam with an answer sheet: one for all, or with shuffling one per booklet, each
    starting on a right-hand page and naming its booklet in the footer."""
    head = (f"#let booklet-label = state(\"booklet\", \"\")\n"
            f"#set page(width: 210mm, height: 297mm, margin: {PLAIN_MARGINS}, footer: context align(center, "
            f"text(size: 8pt, fill: luma(40%), {_s(exam.title + ' · ')} + booklet-label.get() + "
            f"{_s(words['page'] + ' ')} + counter(page).display())))\n" + _preamble(lang))

    def one(v: int) -> str:
        return (_cover_text(exam, shown[v], words, module, words["sheet_note"]) + "#pagebreak()\n"
                + _with_sections(exam, shown[v], words, lambda i: _question(i, words, names, False, False), names))

    if exam.shuffle == "none":
        return head + one(0)
    parts = []
    for plan in plans:
        group = variant_label(exam.shuffle, plan.variant)
        text = f"{words['booklet']} {plan.number:03d}" + (f" · {words['group']} {group}" if group else "") + " · "
        # the mark tells where each booklet starts, for writing each into a file of its own
        parts.append(f"#booklet-label.update({_s(text)})#counter(page).update(1)#metadata({plan.place})<mwqb>\n"
                     + one(plan.variant))
    return (head + "\n#pagebreak(to: \"odd\")\n".join(parts)
            + "\n#context [#metadata(query(<mwqb>).map(m => (p: m.value, page: m.location().page())))<mwqbs>]\n")


def _booklet_starts(build: Path) -> dict[int, int]:
    """Where each shuffled question booklet starts in the last compiled source: place → first page (1-based)."""
    found = json.loads(typst.query(str(build / "main.typ"), "<mwqbs>", field="value", one=True, root=str(build),
                                   package_path=str(PACKAGES)))
    return {int(m["p"]): int(m["page"]) for m in found}


def _split(pdf: bytes, ranges: list[tuple[int, int]]) -> list[bytes]:
    """The pages of each range (first and last page, 1-based) as a PDF of their own."""
    import pymupdf
    out = []
    with pymupdf.open(stream=pdf, filetype="pdf") as whole:
        for first, last in ranges:
            with pymupdf.open() as part:
                part.insert_pdf(whole, from_page=first - 1, to_page=last - 1)
                out.append(part.tobytes(garbage=3, deflate=True))
    return out


def _answer_sheet(items: list[Item], words: dict, cover_space: str) -> str:
    choice = [i for i in items if i.type in ("single", "multiple")]
    free = [i for i in items if i.type in ("free_text", "labels")]
    rows = []
    for i in choice:
        cells = [f"text(weight: \"bold\", \"{i.number}\")"]
        cells += [f"stack(spacing: 1mm, align(center, text(size: 7.5pt, \"{o['id']}\")), "
                  f"mwbox(\"q{i.number}{o['id']}\", q: {i.number}, opt: \"{o['id']}\"))" for o in i.options]
        rows.append(f"grid(columns: {len(cells)}, column-gutter: 3mm, align: horizon, {', '.join(cells)})")
    grid = (f"#text(weight: \"bold\", {_s(words['answers'])})\n\n#columns(2, gutter: 10mm)["
            + "".join(f"#block(below: 4.5mm, {row})" for row in rows) + "]\n") if rows else ""
    # a labelling question's rows stay together, the lines of a free-text answer may run on
    answers = "".join(
        f"#block(breakable: {'false' if i.type == 'labels' else 'true'}, below: 9mm, "
        f"[#block(sticky: true, text(weight: \"bold\", {_s(words['question'] + ' ' + str(i.number))}))"
        f"{_label_rows(i, words) if i.type == 'labels' else _answer_area(i.lines, _point_strip(i, words))}])\n"
        for i in free)
    # The answer sheet is what is filled in, so it says again how, with the same examples as the cover.
    legend = f"#parbreak()#{_legend_text(words)}" if free and any(
        i.type == "labels" for i in free) else ""
    rule = (f"#block(width: 100%, inset: 3mm, radius: 1.5mm, stroke: 0.5pt + luma(75%), "
            f"[{_how_to_tick(words)}{legend}])\n#v(4mm)\n")
    return cover_space + rule + grid + ("#pagebreak()\n" + answers if answers else "")


def print_exam(exam: Exam, module: Module | None = None, booklets: int = 1) -> Printed:
    """Typeset the exam into its print folder: question booklet and answer sheet, or the booklet with the boxes
    below the questions; the answer key; and `layout.json` for reading the scans. With a participant list, one
    booklet per participant and the exam's spares; otherwise, or when the exam is set to anonymous booklets,
    `booklets` anonymous ones, whose names come from the list by the student number when the scans are read. When the
    exam asks for it, each booklet (and with an answer sheet each sheet, and each shuffled question booklet) is also
    written into a PDF of its own in a subfolder, named by its number only, so that a printer that staples each job
    gets one job per booklet."""
    module = module or Module.around(exam.root)
    items = items_of(exam, module)
    lang = exam.language if exam.language in WORDS else "de"
    words, files = exam_words(lang, items), FILES[lang]
    words["letters"] = exam.letters
    folder = exam.root / files["folder"]
    code = exam_code(exam)
    plans = plan_booklets(exam, booklets)
    variants = {v: variant_for(exam, items, v) for v in sorted({p.variant for p in plans} | {0})}
    shown = {v: variant_items(items, variant) for v, variant in variants.items()}
    used = sorted({p.variant for p in plans})
    output: dict[str, bytes] = {}  # goes to the folder once everything is typeset
    singles: dict[str, bytes] = {}  # goes to the subfolder for single booklets
    numbers = [f"{p.number:03d}" for p in plans]

    with tempfile.TemporaryDirectory() as tmp:
        build = Path(tmp)
        names = _copy_figures(items, build)

        setup = _preamble(lang) + _scanned_page_setup(code, words, exam.title)
        cover_space = f"#v({COVER_TOP - SCAN_TOP}mm)\n"  # the student number grid sits above, in the page background

        if exam.answers == "inline":
            contents = {v: cover_space + _cover_text(exam, shown[v], words, module, words["inline_note"]) + "#pagebreak()\n"
                        + _with_sections(exam, shown[v], words, lambda i: _question(i, words, names, True, True), names)
                        for v in used}
            scanned = _scanned(contents, setup, code, exam, plans, build)
            output[files["inline"]] = scanned.pdf
            single = "one_booklet"
        else:
            booklets_pdf = _compile(_question_booklets(exam, shown, plans, words, module, names, lang), build,
                                    query=False)
            output[files["booklet"]] = booklets_pdf.pdf
            if exam.booklet_files and exam.shuffle != "none":  # unshuffled, one question booklet serves everyone
                starts = _booklet_starts(build)
                firsts = [starts[p.place] for p in plans]
                ranges = list(zip(firsts, [f - 1 for f in firsts[1:]] + [booklets_pdf.pages]))
                for number, data in zip(numbers, _split(booklets_pdf.pdf, ranges)):
                    singles[files["one_booklet"].format(n=number)] = data
            scanned = _scanned({v: _answer_sheet(shown[v], words, cover_space) for v in used}, setup, code, exam,
                               plans, build)
            output[files["sheet"]] = scanned.pdf
            single = "one_sheet"
        if exam.booklet_files:
            n = scanned.pages_per_booklet
            ranges = [(i * n + 1, (i + 1) * n) for i in range(len(plans))]
            for number, data in zip(numbers, _split(scanned.pdf, ranges)):
                singles[files[single].format(n=number)] = data

        layout = {
            "version": 2, "exam": code, "answers": exam.answers, "language": lang, "shuffle": exam.shuffle,
            "pages_per_booklet": scanned.pages_per_booklet,
            "booklets": [{"booklet": f"{p.number:03d}", "variant": p.variant, "personal": p.person is not None}
                         for p in plans],
            "student": _layout_boxes(scanned.student),
            "variants": {str(v): {
                "pages": scanned.lengths[v], "boxes": _layout_boxes(scanned.boxes[v]),
                "questions": [{"number": place + 1, "pool": exam.questions[index].pool, "id": exam.questions[index].id,
                               "points": exam.questions[index].points, "options": variants[v].letters(place),
                               # the lines of a free-text answer, so that the scan can show the whole answer area
                               **({"lines": items[index].lines} if items[index].type == "free_text" else {})}
                              for place, index in enumerate(variants[v].order)],
            } for v in used},
        }
        output[LAYOUT_FILE] = (json.dumps(layout, indent=1, ensure_ascii=False) + "\n").encode("utf-8")
        output[files["key"]] = _compile(_answer_key(exam, items, words, module, lang, plans, variants), build,
                                        query=False).pdf

    folder.mkdir(exist_ok=True)
    apart = folder / files["singles"]
    try:
        # A print in the other answer form would not match the new layout, so the last print goes as a whole,
        # the single booklets included.
        for name in [files[k] for k in ("booklet", "sheet", "inline", "key")] + [LAYOUT_FILE]:
            (folder / name).unlink(missing_ok=True)
        if apart.is_dir():
            for old in apart.glob("*.pdf"):
                old.unlink()
            if not singles and not any(apart.iterdir()):
                try:
                    apart.rmdir()
                except OSError:  # OneDrive or an open Explorer window may hold the empty folder for a moment
                    pass
        for name, data in output.items():
            (folder / name).write_bytes(data)
        if singles:
            apart.mkdir(exist_ok=True)
            for name, data in singles.items():
                (apart / name).write_bytes(data)
    except PermissionError as exc:
        name = Path(exc.filename).name if exc.filename else files["folder"]
        raise BookletError("booklet_file_open", f"{name} is open in another program", file=name) from None
    return Printed(folder, [folder / name for name in output], scanned.pages_per_booklet, len(plans),
                   apart if singles else None, len(singles))


def _copy_figures(items: list[Item], build: Path) -> dict[Path, str]:
    """Copy the figures of the questions into the build folder under short names, which the Typst source uses."""
    names: dict[Path, str] = {}
    for item in items:
        for path in item.figures + (item.vignette.figures if item.vignette else []):
            if path not in names:
                names[path] = f"fig{len(names)}{path.suffix.lower()}"
                shutil.copy2(path, build / names[path])
    return names


PREVIEW_PARTS = ("booklet", "key")
PREVIEW_STAMP = {"de": "Vorschau, nicht zum Austeilen · Stand {time}", "en": "Preview, not for handing out · as of {time}"}


def preview_exam(exam: Exam, module: Module | None = None, part: str = "booklet", stamp: str = "") -> bytes:
    """One sample of the exam as students get it, as PDF in memory: the booklet with the boxes below the questions,
    or the question booklet followed by the answer sheet; `part` "key" gives the answer key instead. The questions
    are in the order of the exam, unshuffled, the booklet is anonymous, and nothing is written to the exam's folder,
    so that the last print stays as it is. `stamp` (a time) is written at the top of every page, so that the preview
    cannot be taken for a print."""
    if part not in PREVIEW_PARTS:
        raise ValueError(f"unknown part of the preview: {part!r}")
    module = module or Module.around(exam.root)
    items = items_of(exam, module, strict=False)  # a preview shows the exam also while it still has errors
    lang = exam.language if exam.language in WORDS else "de"
    words = exam_words(lang, items)
    words["letters"] = exam.letters
    code = exam_code(exam)
    plans = [BookletPlan(1, 1, 0)]
    shown = {0: variant_items(items, variant_for(exam, items, 0))}
    with tempfile.TemporaryDirectory() as tmp:
        build = Path(tmp)
        names = _copy_figures(items, build)
        if part == "key":
            pdf = _compile(_answer_key(exam, items, words, module, lang), build, query=False).pdf
        else:
            setup = _preamble(lang) + _scanned_page_setup(code, words, exam.title)
            cover_space = f"#v({COVER_TOP - SCAN_TOP}mm)\n"
            if exam.answers == "inline":
                content = (cover_space + _cover_text(exam, shown[0], words, module, words["inline_note"]) + "#pagebreak()\n"
                           + _with_sections(exam, shown[0], words, lambda i: _question(i, words, names, True, True), names))
                pdf = _scanned({0: content}, setup, code, exam, plans, build).pdf
            else:
                parts = [_compile(_question_booklets(exam, shown, plans, words, module, names, lang), build,
                                  query=False).pdf,
                         _scanned({0: _answer_sheet(shown[0], words, cover_space)}, setup, code, exam, plans, build).pdf]
                pdf = _joined(parts)
    return _stamped(pdf, PREVIEW_STAMP[lang].format(time=stamp)) if stamp else pdf


def _joined(pdfs: list[bytes]) -> bytes:
    import pymupdf
    with pymupdf.open() as out:
        for data in pdfs:
            with pymupdf.open(stream=data, filetype="pdf") as doc:
                out.insert_pdf(doc)
        return out.tobytes()


def _stamped(pdf: bytes, text: str) -> bytes:
    """Write `text` small and grey at the top centre of every page, above the marks of a scanned page."""
    import pymupdf
    with pymupdf.open(stream=pdf, filetype="pdf") as doc:
        for page in doc:
            width = pymupdf.get_text_length(text, fontname="helv", fontsize=7.5)
            page.insert_text(((page.rect.width - width) / 2, 12), text, fontname="helv", fontsize=7.5,
                             color=(0.75, 0.1, 0.1))
        return doc.tobytes()


def printed_files(exam: Exam) -> list[dict]:
    """What lies in the exam's print folder from the last printing, in the order it was written."""
    files = FILES[exam.language if exam.language in FILES else "de"]
    folder = exam.root / files["folder"]
    order = [files[k] for k in ("booklet", "sheet", "inline", "key")] + [LAYOUT_FILE]
    found = [{"name": name, "path": str(folder / name), "modified": (folder / name).stat().st_mtime}
             for name in order if (folder / name).exists()]
    apart = folder / files["singles"]
    if apart.is_dir() and (count := len(list(apart.glob("*.pdf")))):  # the single booklets, as one folder
        found.append({"name": files["singles"], "path": str(apart), "modified": apart.stat().st_mtime,
                      "folder": True, "files": count})
    return found


def _answer_key(exam: Exam, items: list[Item], words: dict, module: Module, lang: str,
                plans: list[BookletPlan] | None = None, variants: dict[int, Variant] | None = None) -> str:
    parts = [f"#set page(width: 210mm, height: 297mm, margin: {PLAIN_MARGINS})\n", _preamble(lang),
             f"#text(size: 9pt, fill: luma(35%), {_s(module.display_name(lang) + ' · ' + format_date(exam.date, lang))})\n\n",
             f"#text(size: 16pt, weight: \"bold\", {_s(words['key'] + ': ' + exam.title)})\n\n"]
    starts = _sections_at(exam)
    for index, item in enumerate(items):
        parts.extend(_section_heading(exam, s, words) for s in starts.get(index, []))
        unit = words["point"] if item.points == 1 else words["points"]
        body = [f"#text(weight: \"bold\", {_s(f'{words['question']} {item.number}')}) "
                f"#text(size: 9pt, fill: luma(40%), {_s(f'({item.id}, {item.points:g} {unit})')})\n\n",
                markdown(item.stem), "\n\n"]
        if item.options:
            rows = []
            for o in item.options:
                tick = f"text(fill: rgb(\"#1f8452\"), weight: \"bold\", {_s('✓ ' + words['correct'])})" if o["correct"] else "[]"
                rows.append(f"text(weight: \"bold\", \"{o['id']}\"), [{markdown(o['text'])}], {tick}")
            body.append(f"#grid(columns: (5mm, 1fr, auto), row-gutter: 2.5mm, column-gutter: 2mm, {', '.join(rows)})\n")
        if item.type == "free_text":
            body.append(f"#text(weight: \"bold\", size: 9.5pt, {_s(words['expected'])})\n\n{markdown(item.expected)}\n\n")
        if item.type == "labels":
            rows = []
            for label in item.labels:
                also = f" ({words['also']}: {label['accept']})" if label["accept"].strip() else ""
                rows.append(f"text(weight: \"bold\", {_s(label['id'] + ')')}), [{_inline(label['answer'] + also)}]")
            body.append(f"#text(weight: \"bold\", size: 9.5pt, {_s(words['expected'])})\n\n"
                        f"#grid(columns: (9mm, 1fr), row-gutter: 2.5mm, {', '.join(rows)})\n\n")
        if item.type in ("free_text", "labels") and item.marking_notes.strip():
            body.append(f"#text(weight: \"bold\", size: 9.5pt, {_s(words['marking'])})\n\n{markdown(item.marking_notes)}\n\n")
        parts.append(f"#block(breakable: true, below: 7mm, [{''.join(body)}])\n")
    if exam.shuffle != "none" and plans and variants:
        parts.append(_variant_keys(exam, items, plans, variants, words))
    return "".join(parts)


def _variant_keys(exam: Exam, items: list[Item], plans: list[BookletPlan], variants: dict[int, Variant],
                  words: dict) -> str:
    """The correct letters of every question, per group or per booklet, for checking a shuffled booklet by hand."""
    if exam.shuffle == "groups":
        title = words["variant_keys_groups"]
        entries = [(f"{words['group']} {variant_label(exam.shuffle, v)}", v) for v in sorted({p.variant for p in plans})]
    else:
        title = words["variant_keys"]
        entries = [(f"{words['booklet']} {p.number:03d}", p.variant) for p in plans]
    rows = []
    for name, v in entries:
        cells = []
        for item in variant_items(items, variants[v]):
            letters = ", ".join(o["id"] for o in item.options if o["correct"]) if item.options else "–"
            cells.append(f"{item.number} {letters}")
        rows.append(f"text(weight: \"bold\", {_s(name)}), text(size: 9pt, {_s('   '.join(cells))})")
    return (f"#pagebreak()\n#text(size: 14pt, weight: \"bold\", {_s(title)})\n\n"
            f"#grid(columns: (28mm, 1fr), row-gutter: 3.5mm, column-gutter: 3mm, {', '.join(rows)})\n")
