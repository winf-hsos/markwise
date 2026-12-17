"""Drawing an exam's questions by its blueprint.

Each blueprint row asks for so many questions of a concept, optionally of one level. A question may be drawn if it
is meant for exams, not retired, free of errors, has enough options for an exam and text in the exam's language.
Of the variants of one question (its family) at most one goes into an exam. With `avoid_other_exams`, questions
whose family is in another exam of the module in the same semester are left out, so that a test exam and the exam
itself never share a question.

Drawn questions go into the section that draws from their concept, if the exam has one; questions of rows without
such a section stand before the first section. Within a row they are ordered by level, then by identifier.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field

from .checks import ERROR, check_question
from .exam import BlueprintRow, Exam, ExamQuestion, ExamSection, exams_of, suggest_points
from .module import Module
from .pool import Pool
from .question import LEVELS, Question


@dataclass
class Shortfall:
    row: int  # index into the blueprint
    wanted: int
    found: int


@dataclass
class DrawReport:
    drawn: int = 0
    shortfalls: list[Shortfall] = field(default_factory=list)


def family_of(question: Question) -> str:
    return question.variant_of or question.id


def _drawable(question: Question, pool: Pool, language: str) -> bool:
    if not question.exam or not question.usable:
        return False
    if question.type not in ("single", "multiple", "free_text", "labels"):
        return False
    if question.type in ("single", "multiple") and len(question.options) < pool.settings.min_options:
        return False
    stem = question.get("stem")
    if not (isinstance(stem, dict) and str(stem.get(language) or "").strip()):
        return False
    return not any(f.severity == ERROR for f in check_question(question, pool))


def used_elsewhere(exam: Exam, module: Module) -> set[tuple[str, str]]:
    """(pool folder, family) of every question in the module's other exams of the same semester."""
    used = set()
    for other in exams_of(module):
        if other.root.resolve() == exam.root.resolve() or other.semester != exam.semester:
            continue
        for entry in other.questions:
            try:
                question = other.open_pool(module, entry.pool).find(entry.id)
            except (FileNotFoundError, KeyError):
                continue
            used.add((str(module.pool_root(entry.pool)), family_of(question)))
    return used


class Drawer:
    """The questions of the module's pools an exam may draw from, read once."""

    def __init__(self, exam: Exam, module: Module, avoid_other_exams: bool = True):
        self.exam, self.module = exam, module
        self.pools: dict[str, Pool] = {}
        self.questions: dict[str, list[Question]] = {}
        self.avoid = used_elsewhere(exam, module) if avoid_other_exams else set()

    def _load(self, ref: str) -> list[Question]:
        if ref not in self.questions:
            pool = self.pools[ref] = Pool.open(self.module.pool_root(ref))
            loaded, _ = pool.load()
            self.questions[ref] = [q for q in loaded if _drawable(q, pool, self.exam.language)]
        return self.questions[ref]

    def candidates(self, row: BlueprintRow, families: set[tuple[str, str]]) -> list[Question]:
        """The questions a row may take, given the families the exam has already."""
        folder = str(self.module.pool_root(row.pool))
        return [q for q in self._load(row.pool)
                if q.concept == row.concept and (not row.level or q.level == row.level)
                and (folder, family_of(q)) not in families and (folder, family_of(q)) not in self.avoid]


def _level_rank(question: Question) -> int:
    return LEVELS.index(question.level) if question.level in LEVELS else len(LEVELS)


def draw(exam: Exam, module: Module, rng: random.Random | None = None, avoid_other_exams: bool = True) -> DrawReport:
    """Replace the exam's questions by questions drawn by its blueprint; sections stay."""
    exam.ensure_open()
    rng = rng or random.Random()
    drawer = Drawer(exam, module, avoid_other_exams)
    families: set[tuple[str, str]] = set()
    report = DrawReport()
    by_row: list[list[ExamQuestion]] = []
    for index, row in enumerate(exam.blueprint):
        if row.count <= 0:
            by_row.append([])
            continue
        candidates = drawer.candidates(row, families)
        chosen: list[Question] = []
        rng.shuffle(candidates)
        for question in candidates:
            if len(chosen) == row.count:
                break
            key = (str(module.pool_root(row.pool)), family_of(question))
            if key in families:
                continue  # two variants of one question among the candidates
            families.add(key)
            chosen.append(question)
        if len(chosen) < row.count:
            report.shortfalls.append(Shortfall(index, row.count, len(chosen)))
        chosen.sort(key=lambda q: (_level_rank(q), q.id))
        by_row.append([ExamQuestion(row.pool, q.id, row.points or suggest_points(q.get("time_seconds"), len(q.labels)))
                       for q in chosen])
        report.drawn += len(chosen)
    _place(exam, by_row)
    exam.keep_vignettes_together(module)
    return report


def _place(exam: Exam, by_row: list[list[ExamQuestion]]) -> None:
    """Put the drawn questions into the sections that draw from their concepts, the rest before the first section."""
    sections = sorted(exam.sections, key=lambda s: s.before)
    taken: set[int] = set()
    placed: dict[str, list[ExamQuestion]] = {s.id: [] for s in sections}
    for section in sections:
        if not section.concept:
            continue
        for index, row in enumerate(exam.blueprint):
            if index not in taken and (row.pool, row.concept) == (section.pool, section.concept):
                placed[section.id].extend(by_row[index])
                taken.add(index)
    loose = [q for index, questions in enumerate(by_row) if index not in taken for q in questions]
    items: list[ExamQuestion | ExamSection] = list(loose)
    for section in sections:
        items.append(section)
        items.extend(placed[section.id])
    exam.set_flat(items)


def redraw(exam: Exam, module: Module, index: int, rng: random.Random | None = None,
           avoid_other_exams: bool = True) -> ExamQuestion | None:
    """Swap one question of the exam for another of the same concept (and level, if its blueprint row sets one);
    its points stay. Returns the new question, or None if there is no other."""
    exam.ensure_open()
    rng = rng or random.Random()
    entry = exam.questions[index]
    drawer = Drawer(exam, module, avoid_other_exams)
    pool = Pool.open(module.pool_root(entry.pool))
    current = pool.find(entry.id)
    row = next((r for r in exam.blueprint if (r.pool, r.concept) == (entry.pool, current.concept)
                and (not r.level or r.level == current.level)), None)
    row = BlueprintRow(entry.pool, current.concept, 1, row.level if row else "")
    families = set()
    for i, other in enumerate(exam.questions):
        try:
            question = Pool.open(module.pool_root(other.pool)).find(other.id)
        except (FileNotFoundError, KeyError):
            continue
        families.add((str(module.pool_root(other.pool)), family_of(question)))
    candidates = drawer.candidates(row, families)
    if not candidates:
        return None
    new = ExamQuestion(entry.pool, rng.choice(candidates).id, entry.points)
    exam.questions[index] = new
    return new


def blueprint_counts(exam: Exam, module: Module) -> list[dict]:
    """For each blueprint row: how many questions it asks for, how many the exam has that fit it, and how many the
    pool offers in all (before other exams and families are taken into account)."""
    drawer = Drawer(exam, module, avoid_other_exams=False)
    fitting: list[int] = [0] * len(exam.blueprint)
    for entry in exam.questions:
        try:
            question = exam.open_pool(module, entry.pool).find(entry.id)
        except (FileNotFoundError, KeyError):
            continue
        for index, row in enumerate(exam.blueprint):
            if (row.pool, row.concept) == (entry.pool, question.concept) and (not row.level or row.level == question.level):
                fitting[index] += 1
                break
    out = []
    for index, row in enumerate(exam.blueprint):
        try:
            available = len(drawer.candidates(row, set()))
        except FileNotFoundError:
            available = 0
        out.append({"wanted": row.count, "has": fitting[index], "available": available})
    return out
