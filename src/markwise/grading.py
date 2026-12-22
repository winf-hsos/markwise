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

The examiners may set the pass mark and the grade steps of an exam themselves (`set_key`), for an exam the
regulations leave them free to grade; the results then say that the key differs from the regulations.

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
GRADING = "grading.json"  # in the scan folder: the questions struck and the exam's own key, who set them, when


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
    stem: str = ""  # the question as printed, in the exam's language, to tell it apart in the results


@dataclass
class Key:
    """How points become grades. As it stands, letters e and f of the regulations."""

    pass_share: float = 60.0  # per cent of the points to reach
    mean_less: float | None = 20.0  # passed as well when at most this many per cent below the mean; None: no such rule
    steps: list[tuple[float, float]] = field(default_factory=lambda: list(STEPS))  # (from per cent above the mark, grade)

    def mark(self, maximum: float, mean: float) -> float:
        by_share = self.pass_share / 100 * maximum
        return by_share if self.mean_less is None else min(by_share, (100 - self.mean_less) / 100 * mean)

    def to_dict(self) -> dict:
        return {"pass_share": self.pass_share, "mean_less": self.mean_less,
                "steps": {f"{g:.1f}": t for t, g in self.steps if g != STEPS[-1][1]}}

    @classmethod
    def from_dict(cls, raw: dict) -> "Key":
        """Checked: percentages in range, and every better grade asks for more."""
        def number(value, low: float, high: float) -> float:
            try:
                n = float(value)
            except (TypeError, ValueError):
                n = float("nan")
            if not low <= n <= high:
                raise GradingError("grading_key_percent", f"{value!r} is not a percentage from {low:g} to {high:g}",
                                   low=f"{low:g}", high=f"{high:g}")
            return n

        less = raw.get("mean_less")
        given = raw.get("steps") or {}
        steps = [(number(given.get(f"{g:.1f}"), 0, 100), g) for _, g in STEPS[:-1]] + [STEPS[-1]]
        for (better, g), (worse, _) in zip(steps, steps[1:]):
            if better <= worse:
                raise GradingError("grading_key_order", f"grade {g:.1f} has to ask for more than the next lower one",
                                   grade=f"{g:.1f}")
        return cls(number(raw.get("pass_share"), 1, 100), None if less is None else number(less, 0, 99), steps)


def grade_of(points: float, mark: float, maximum: float, steps: list | None = None) -> tuple[float, float | None]:
    """The grade for points against a pass mark (letters e and f) and the share above the mark in percent."""
    if points < mark - 1e-9:
        return FAIL, None
    above = maximum - mark
    share = 100.0 if above <= 0 else (points - mark) / above * 100
    for threshold, grade in steps or STEPS:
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


def key_of(exam: Exam) -> Key:
    raw = struck_of(exam).get("key")
    return Key.from_dict(raw) if raw else Key()


def questions_of(exam: Exam, module: Module | None = None) -> list[Question]:
    module = module or Module.around(exam.root)
    struck = {(s["pool"], s["id"]) for s in struck_of(exam).get("struck", [])}
    out = []
    for n, q in enumerate(exam.questions, 1):
        item = item_of(exam.open_pool(module, q.pool), q.id, exam.language, n, q.points)
        out.append(Question(n, q.pool, q.id, item.type, q.points, [o["id"] for o in item.options if o["correct"]],
                            [o["id"] for o in item.options], (q.pool, q.id) in struck,
                            [label["id"] for label in item.labels], item.stem))
    return out


def _totals(rows: list[dict], questions: list[Question], counted: set[int], key: Key):
    maximum = sum(q.points for q in questions if q.number in counted)
    totals = [round(sum(v for n, v in r["scores"].items() if n in counted and v is not None), 4) for r in rows]
    mean = statistics.fmean(totals) if totals else 0.0
    return maximum, totals, mean, key.mark(maximum, mean)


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
    key = key_of(exam)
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
    maximum, totals, mean, mark = _totals(rows, questions, counted, key)
    before = _totals(rows, questions, every, key) if counted != every else None
    for row, total in zip(rows, totals):
        g, share = grade_of(total, mark, maximum, key.steps)
        row.update(points=total, percent=round(total / maximum * 100, 1) if maximum else 0.0, grade=g,
                   share_above=None if share is None else round(share, 1), protected=False)
        if before:
            b_max, b_totals, _, b_mark = before
            old, _ = grade_of(b_totals[rows.index(row)], b_mark, b_max, key.steps)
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
        entry = {"number": q.number, "pool": q.pool, "id": q.id, "type": q.type, "points": q.points, "stem": q.stem,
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
        "pass_by_share": round(key.pass_share / 100 * maximum, 2),
        "pass_by_mean": None if key.mean_less is None else round((100 - key.mean_less) / 100 * mean, 2),
        "key": {**key.to_dict(), "own": key != Key()}, "key_by_regulations": Key().to_dict(),
        "passed": sum(1 for g in grades if g < FAIL), "scale": scale,
        "struck": [q.number for q in questions if q.struck], "questions": len(questions),
        "rows": rows, "analysis": analysis, "pending": pending, "problems": len(read["problems"]),
        "unread": len(read["unread"]), "final": final, "old_print": read["old_print"],
    }


def set_key(exam: Exam, raw: dict | None, by: str = "") -> dict:
    """The exam's own pass mark and grade steps, or with None those of the regulations again; logged like a strike."""
    data = struck_of(exam)
    key = Key.from_dict(raw) if raw else Key()
    now = dt.datetime.now().isoformat(timespec="seconds")
    if key == Key():
        data.pop("key", None)
    else:
        data["key"] = {**key.to_dict(), "by": by, "at": now}
    _save(exam, data, {"key": "grading-key", "decision": key.to_dict() if key != Key() else None, "by": by, "at": now})
    return grade(exam)


def _save(exam: Exam, data: dict, entry: dict) -> None:
    folder = scans.folder_of(exam)
    folder.mkdir(exist_ok=True)
    (folder / GRADING).write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    with open(folder / scans.LOG, "a", encoding="utf-8") as log:
        log.write(json.dumps(entry, ensure_ascii=False) + "\n")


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
    _save(exam, data, {"key": f"strike:{q.pool}/{q.id}", "decision": {"struck": on}, "by": by, "at": now})
    return grade(exam)


def write_results(exam: Exam, lang: str | None = None) -> Path:
    """Grades, points per question, item analysis and an overview as an Excel workbook in the exam folder, in the
    language of the interface unless `lang` says otherwise: the examiners read it, not the students."""
    from . import results_workbook, settings

    result = grade(exam)
    lang = lang or settings.load().language
    module = Module.around(exam.root)
    target = exam.root / results_workbook.FILES.get(lang, results_workbook.FILES["de"])
    try:
        return results_workbook.write(result, exam.title, module.display_name(lang), exam.date, lang, exam.root)
    except PermissionError:
        raise GradingError("grading_file_busy", f"{target.name} is open in another program", file=target.name) from None
