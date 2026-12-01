"""Grading an exam from its scans, by § 5 (3) of the general examination regulations (AT) of Hochschule Osnabrück.

Each question scores from what the booklets ticked, by the exam's own option identifiers:

- a single-choice question gets its points when exactly its correct option is ticked, else none;
- a multiple-choice question, with the exam's scoring "all" (the default), gets its points when exactly its correct
  options are ticked, else none; with "partial" it gets the share (right ticks - wrong ticks) / correct options of
  its points, never below zero, so that no question takes points from another (letter c);
- a free-text question gets the points ticked in its strip, or a person's decision;
- a labelling question gets its points in equal shares per marker: the share in full where the examiner ticked
  "right", half where "half", none where "wrong", or what a person decided.

Then, as the regulations fix it for exams by the answer-choice procedure:

- the pass mark is 60 % of the points that can be reached, or the mean of all participants less 20 %, whichever is
  lower (letter e);
- the grade follows from the share of the points above the pass mark in the points that could be reached above it
  (letter f): from 85 % 1.0, 75 % 1.3, 67 % 1.7, 59 % 2.0, 50 % 2.3, 42 % 2.7, 34 % 3.0, 25 % 3.3, 12 % 3.7, else
  4.0, and 5.0 below the pass mark;
- before the results are fixed, the item analysis shows questions that behaved oddly; the examiners may strike a
  faulty one, which then counts for nobody (letter d). Striking must not leave anyone worse off: whoever would get a
  worse grade keeps the grade without the strike, and the results say so.

The results hold personal data and stay in the exam folder; the item analysis alone has none.
"""

from __future__ import annotations

import datetime as dt
import json
import statistics
from dataclasses import dataclass, field
from pathlib import Path

from . import scans
from .booklet import item_of
from .exam import Exam
from .module import Module

REGULATIONS = ("hsos-at-2026",)
STEPS = [(85, 1.0), (75, 1.3), (67, 1.7), (59, 2.0), (50, 2.3), (42, 2.7), (34, 3.0), (25, 3.3), (12, 3.7), (0, 4.0)]
FAIL = 5.0
PASS_SHARE, MEAN_SHARE = 0.6, 0.8
GRADING = "grading.json"  # in the scan folder: the questions struck, who struck them, when
RESULTS = {"de": "Ergebnisse.xlsx", "en": "Results.xlsx"}


class GradingError(Exception):
    def __init__(self, code: str, message: str, **params):
        super().__init__(message)
        self.code = code
        self.params = {k: str(v) for k, v in params.items()}


@dataclass
class Question:
    number: int  # place in the exam, 1-based
    pool: str
    id: str
    type: str
    points: float
    correct: list[str] = field(default_factory=list)  # option ids
    options: list[str] = field(default_factory=list)
    struck: bool = False
    labels: list[str] = field(default_factory=list)  # a labelling question's markers


def grade_of(points: float, mark: float, maximum: float) -> tuple[float, float | None]:
    """The grade for points against a pass mark (letters e and f) and the share above the mark in percent."""
    if points < mark - 1e-9:
        return FAIL, None
    above = maximum - mark
    share = 100.0 if above <= 0 else (points - mark) / above * 100
    for threshold, grade in STEPS:
        if share >= threshold - 1e-9:
            return grade, share
    return STEPS[-1][1], share


def score(question: Question, chosen: list[str] | None, scoring: str) -> float:
    """Points for the options ticked in one choice question."""
    ticked = set(chosen or [])
    correct = set(question.correct)
    if question.type == "single" or scoring == "all" or len(correct) < 1:
        return question.points if ticked == correct and ticked else 0.0
    right, wrong = len(ticked & correct), len(ticked - correct)
    return round(question.points * max(0, right - wrong) / len(correct), 4)


def label_score(question: Question, credits: dict[str, float | None] | None) -> float | None:
    """Points for a labelling question from the credit of each marker (1, 0.5 or 0); None while a marker is not read
    (its page is missing) or still to be decided."""
    if not question.labels or credits is None or any(credits.get(lid) is None for lid in question.labels):
        return None
    return round(question.points * sum(credits[lid] for lid in question.labels) / len(question.labels), 4)


def struck_of(exam: Exam) -> dict:
    path = scans.folder_of(exam) / GRADING
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"struck": []}


def questions_of(exam: Exam, module: Module | None = None) -> list[Question]:
    module = module or Module.around(exam.root)
    struck = {(s["pool"], s["id"]) for s in struck_of(exam).get("struck", [])}
    out = []
    for n, q in enumerate(exam.questions, 1):
        item = item_of(exam.open_pool(module, q.pool), q.id, exam.language, n, q.points)
        out.append(Question(n, q.pool, q.id, item.type, q.points, [o["id"] for o in item.options if o["correct"]],
                            [o["id"] for o in item.options], (q.pool, q.id) in struck,
                            [label["id"] for label in item.labels]))
    return out


def _totals(rows: list[dict], questions: list[Question], counted: set[int]):
    maximum = sum(q.points for q in questions if q.number in counted)
    totals = [round(sum(v for n, v in r["scores"].items() if n in counted and v is not None), 4) for r in rows]
    mean = statistics.fmean(totals) if totals else 0.0
    mark = min(PASS_SHARE * maximum, MEAN_SHARE * mean)
    return maximum, totals, mean, mark


def _discrimination(values: list[float], rest: list[float]) -> float | None:
    """Corrected item-total correlation: the question against the sum of all other questions."""
    if len(set(values)) < 2 or len(set(rest)) < 2:
        return None
    return statistics.correlation(values, rest)


def grade(exam: Exam, module: Module | None = None) -> dict:
    """Points, pass mark, grades and item analysis from the scans read so far. `final` is False while anything is
    still open (doubtful cases, missing pages, free-text answers not marked), and `pending` says what."""
    module = module or Module.around(exam.root)
    if module.regulations not in REGULATIONS:
        raise GradingError("grading_regulations", f"Markwise knows no grading rules for {module.regulations}",
                           regulations=module.regulations)
    questions = questions_of(exam, module)
    read = scans.summary(exam)
    rows = []
    pending = {"open_cases": read["open"], "incomplete": 0, "unmarked": 0, "no_number": 0}
    for b in read["booklets"]:
        scores: dict[int, float | None] = {}
        notes = []
        for q in questions:
            if q.type == "free_text":
                value = b["points"].get(q.number)
                if value is None:  # no strip read (its page is missing) or a strip still to be decided
                    scores[q.number] = None
                    pending["unmarked"] += 1 if q.number in b["points"] else 0
                else:
                    if value > q.points:
                        notes.append({"code": "points_above_maximum", "question": q.number})
                    scores[q.number] = min(value, q.points)
            elif q.type == "labels":
                scores[q.number] = label_score(q, b["labels"].get(q.number))
                credits = b["labels"].get(q.number) or {}
                pending["unmarked"] += sum(1 for lid in q.labels if lid in credits and credits[lid] is None)
            else:
                scores[q.number] = score(q, b["answers"].get(q.number), exam.scoring)
        if b["missing_pages"]:
            pending["incomplete"] += 1
            notes.append({"code": "pages_missing", "pages": b["missing_pages"]})
        if b["open"]:
            notes.append({"code": "cases_open", "count": b["open"]})
        if not b["student_number"]:
            pending["no_number"] += 1
        rows.append({"booklet": b["booklet"], "student_number": b["student_number"] or "", "name": b["name"],
                     "scores": scores, "notes": notes})

    every = {q.number for q in questions}
    counted = {q.number for q in questions if not q.struck}
    maximum, totals, mean, mark = _totals(rows, questions, counted)
    before = _totals(rows, questions, every) if counted != every else None
    for row, total in zip(rows, totals):
        g, share = grade_of(total, mark, maximum)
        row.update(points=total, percent=round(total / maximum * 100, 1) if maximum else 0.0, grade=g,
                   share_above=None if share is None else round(share, 1), protected=False)
        if before:
            b_max, b_totals, _, b_mark = before
            old, _ = grade_of(b_totals[rows.index(row)], b_mark, b_max)
            if old < g:  # a better (lower) grade without the strike: letter d, sentence 13
                row.update(grade=old, protected=True)
                row["notes"].append({"code": "strike_protected", "grade": old})

    analysis = []
    sums = [round(sum(v or 0 for v in r["scores"].values()), 4) for r in rows]
    for q in questions:
        values = [r["scores"][q.number] or 0.0 for r in rows]
        rate = statistics.fmean(values) / q.points if values and q.points else None
        r = _discrimination(values, [s - v for s, v in zip(sums, values)]) if len(values) > 2 else None
        flags = []
        if rate is not None and rate < 0.2:
            flags.append("very_hard")
        if rate is not None and rate > 0.95:
            flags.append("very_easy")
        if r is not None and r < 0.1:
            flags.append("no_discrimination" if r >= 0 else "negative_discrimination")
        entry = {"number": q.number, "pool": q.pool, "id": q.id, "type": q.type, "points": q.points,
                 "rate": None if rate is None else round(rate, 3),
                 "discrimination": None if r is None else round(r, 3), "flags": flags, "struck": q.struck}
        if q.type == "labels":
            # which marker was hard: the share of the credit reached, over the booklets that have it
            marks = [b["labels"].get(q.number) or {} for b in read["booklets"]]
            entry["labels"] = []
            for lid in q.labels:
                got = [m[lid] for m in marks if m.get(lid) is not None]
                entry["labels"].append({"id": lid, "rate": round(statistics.fmean(got), 3) if got else None})
        analysis.append(entry)

    grades = [r["grade"] for r in rows]
    scale = {f"{g:.1f}": grades.count(g) for g in [s[1] for s in STEPS] + [FAIL]}
    final = not any(pending.values()) and not read["problems"]
    return {
        "regulations": module.regulations, "scoring": exam.scoring, "participants": len(rows),
        "maximum": maximum, "mean": round(mean, 2), "pass_mark": round(mark, 2),
        "pass_by_share": round(PASS_SHARE * maximum, 2), "pass_by_mean": round(MEAN_SHARE * mean, 2),
        "passed": sum(1 for g in grades if g < FAIL), "scale": scale,
        "struck": [q.number for q in questions if q.struck], "questions": len(questions),
        "rows": rows, "analysis": analysis, "pending": pending, "problems": len(read["problems"]),
        "unread": len(read["unread"]), "final": final,
    }


def strike(exam: Exam, number: int, on: bool, by: str = "") -> dict:
    """Strike a faulty question for everybody (letter d), or take the strike back; logged with the decisions."""
    if not 1 <= number <= len(exam.questions):
        raise GradingError("grading_question_unknown", f"the exam has no question {number}", number=number)
    q = exam.questions[number - 1]
    data = struck_of(exam)
    kept = [s for s in data.get("struck", []) if (s["pool"], s["id"]) != (q.pool, q.id)]
    now = dt.datetime.now().isoformat(timespec="seconds")
    if on:
        kept.append({"pool": q.pool, "id": q.id, "by": by, "at": now})
    if on and len(kept) >= len(exam.questions):
        raise GradingError("grading_strike_all", "at least one question has to count")
    data["struck"] = kept
    folder = scans.folder_of(exam)
    folder.mkdir(exist_ok=True)
    (folder / GRADING).write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    with open(folder / scans.LOG, "a", encoding="utf-8") as log:
        log.write(json.dumps({"key": f"strike:{q.pool}/{q.id}", "decision": {"struck": on}, "by": by, "at": now},
                             ensure_ascii=False) + "\n")
    return grade(exam)


WORDS = {
    "de": {"grades": "Noten", "analysis": "Aufgabenanalyse", "overview": "Überblick", "booklet": "Heft",
           "number": "Matrikelnummer", "name": "Name", "points": "Punkte", "maximum": "Maximum", "percent": "Prozent",
           "grade": "Note", "notes": "Hinweise", "question": "Frage", "id": "Frage-ID", "type": "Typ",
           "rate": "Lösungsquote", "discrimination": "Trennschärfe", "flags": "auffällig", "struck": "gestrichen",
           "yes": "ja", "participants": "Teilnehmende", "mean": "Durchschnitt", "mark": "Bestehensgrenze",
           "by_share": "60 % des Maximums", "by_mean": "80 % des Durchschnitts", "passed": "bestanden",
           "scoring": "Mehrfachwahl", "all": "alles oder nichts", "partial": "Teilpunkte",
           "rules": "Regeln", "provisional": "VORLÄUFIG: noch nicht alles eingelesen oder entschieden",
           "protected": "Note ohne Streichung (§ 5 Abs. 3 d AT)", "pages_missing": "Seiten fehlen",
           "cases_open": "Zweifelsfälle offen", "points_above_maximum": "Punkte über dem Maximum gekappt",
           "strike_protected": "Note ohne Streichung", "very_hard": "sehr schwer", "very_easy": "sehr leicht",
           "no_discrimination": "trennt nicht", "negative_discrimination": "trennt verkehrt", "marker": "Markierung"},
    "en": {"grades": "Grades", "analysis": "Item analysis", "overview": "Overview", "booklet": "Booklet",
           "number": "Student number", "name": "Name", "points": "Points", "maximum": "Maximum", "percent": "Percent",
           "grade": "Grade", "notes": "Notes", "question": "Question", "id": "Question id", "type": "Type",
           "rate": "Facility", "discrimination": "Discrimination", "flags": "odd", "struck": "struck",
           "yes": "yes", "participants": "Participants", "mean": "Mean", "mark": "Pass mark",
           "by_share": "60 % of the maximum", "by_mean": "80 % of the mean", "passed": "passed",
           "scoring": "Multiple choice", "all": "all or nothing", "partial": "partial points",
           "rules": "Rules", "provisional": "PROVISIONAL: not everything read or decided yet",
           "protected": "grade without the strike (§ 5 (3) d AT)", "pages_missing": "pages missing",
           "cases_open": "doubtful cases open", "points_above_maximum": "points above the maximum capped",
           "strike_protected": "grade without the strike", "very_hard": "very hard", "very_easy": "very easy",
           "no_discrimination": "does not discriminate", "negative_discrimination": "discriminates the wrong way",
           "marker": "marker"},
}


def write_results(exam: Exam) -> Path:
    """The grade list, the item analysis and an overview as an Excel workbook in the exam folder."""
    from openpyxl import Workbook
    from openpyxl.styles import Font

    result = grade(exam)
    lang = exam.language if exam.language in WORDS else "de"
    w = WORDS[lang]
    book = Workbook()
    sheet = book.active
    sheet.title = w["grades"]
    sheet.append([w["booklet"], w["number"], w["name"], w["points"], w["maximum"], w["percent"], w["grade"], w["notes"]])
    for r in sorted(result["rows"], key=lambda r: (r["student_number"] == "", r["student_number"], r["booklet"])):
        notes = "; ".join(w.get(n["code"], n["code"]) for n in r["notes"])
        sheet.append([r["booklet"], r["student_number"], r["name"], r["points"], result["maximum"],
                      r["percent"], r["grade"], notes])
    for cell in sheet["G"][1:]:
        cell.number_format = "0.0"
    items = book.create_sheet(w["analysis"])
    items.append([w["question"], w["id"], w["type"], w["points"], w["rate"], w["discrimination"], w["flags"], w["struck"]])
    for a in result["analysis"]:
        items.append([a["number"], a["id"], a["type"], a["points"], a["rate"], a["discrimination"],
                      ", ".join(w[f] for f in a["flags"]), w["yes"] if a["struck"] else ""])
        for label in a.get("labels", []):  # a labelling question: the facility of each marker below it
            items.append([f"{a['number']} {label['id']})", "", w["marker"], "", label["rate"], "", "", ""])
    overview = book.create_sheet(w["overview"])
    lines = [
        ([w["provisional"]] if not result["final"] else []),
        [w["participants"], result["participants"]], [w["maximum"], result["maximum"]], [w["mean"], result["mean"]],
        [w["mark"], result["pass_mark"]], [w["by_share"], result["pass_by_share"]], [w["by_mean"], result["pass_by_mean"]],
        [w["passed"], result["passed"]], [w["scoring"], w[result["scoring"]]], [w["rules"], "§ 5 Abs. 3 AT (" + result["regulations"] + ")"],
        [w["struck"], ", ".join(str(n) for n in result["struck"]) or "-"], [],
        [w["grade"], w["participants"]], *[[k, v] for k, v in result["scale"].items()],
    ]
    for line in lines:
        overview.append(line)
    for ws in (sheet, items, overview):
        for cell in ws[1]:
            cell.font = Font(bold=True)
        for column in ws.columns:
            ws.column_dimensions[column[0].column_letter].width = max(10, min(48, max(len(str(c.value or "")) for c in column) + 2))
    target = exam.root / RESULTS[lang]
    try:
        book.save(target)
    except PermissionError:
        raise GradingError("grading_file_busy", f"{target.name} is open in another program", file=target.name) from None
    return target
