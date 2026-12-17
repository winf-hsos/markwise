"""Freezing an exam: its questions, as they are now, go into the exam folder.

Freezing copies every question of the exam (and, for a variant, the question it varies, from which it takes
settings), the figures they show and each pool's settings into a folder of the exam ("Fragen" or "Questions"), one
folder per pool, laid out like a pool. From then on the exam reads its questions from there, so that the booklets,
the answer key and the grading stay the same whatever happens to the pools afterwards, and the exam cannot be
changed any more. For multiple-choice exams under § 5 (3) of the general examination regulations it records what
has to be fixed beforehand: the examiners who chose the questions, the weight (points) of every question and the
correct answers.

Only an exam without errors whose questions are all released can be frozen. Unfreezing removes the copies again,
for an exam that turns out to need a change before it is printed.
"""

from __future__ import annotations

import datetime
import random
import shutil
from dataclasses import dataclass, field
from pathlib import Path

from .checks import ERROR
from .exam import Exam, Frozen
from .module import Module
from .pool import POOL_FILE, Pool
from .question import Question, default_author

FOLDERS = {"de": "Fragen", "en": "Questions"}


class FreezeError(Exception):
    """Something keeps the exam from being frozen; `code` names it for the interface."""

    def __init__(self, code: str, message: str, **params):
        super().__init__(message)
        self.code = code
        self.params = {k: str(v) for k, v in params.items()}


@dataclass
class FreezeReport:
    questions: int = 0
    files: list[Path] = field(default_factory=list)


def unreleased(exam: Exam, module: Module) -> list[str]:
    out = []
    for entry in exam.questions:
        try:
            question = exam.open_pool(module, entry.pool).find(entry.id)
        except (FileNotFoundError, KeyError):
            continue  # the check reports it
        if not question.usable and question.status != "retired":  # a retired one the check names as such
            out.append(entry.id)
    return out


def _folder_names(exam: Exam, module: Module) -> dict[str, str]:
    """A folder name per pool the exam uses: the pool's folder name, numbered where two are alike."""
    names: dict[str, str] = {}
    for entry in exam.questions:
        if entry.pool in names:
            continue
        base = module.pool_root(entry.pool).name or "pool"
        name, n = base, 2
        while name in names.values():
            name, n = f"{base} {n}", n + 1
        names[entry.pool] = name
    return names


def freeze(exam: Exam, module: Module, by: str | None = None) -> FreezeReport:
    exam.ensure_open()
    if not exam.questions:
        raise FreezeError("freeze_empty", "the exam has no questions")
    # first the questions still to be released, by name; the check counts them among its errors as well
    missing = unreleased(exam, module)
    if missing:
        raise FreezeError("freeze_unreleased", f"not released yet: {', '.join(missing)}", ids=", ".join(missing),
                          count=len(missing))
    errors = [f for f in exam.check(module) if f.severity == ERROR]
    if errors:
        raise FreezeError("freeze_errors", "the exam has errors: " + "; ".join(f.message for f in errors),
                          count=len(errors))
    folder = FOLDERS.get(exam.language, FOLDERS["de"])
    target = exam.root / folder
    if target.exists():
        raise FreezeError("freeze_folder_exists", f"{target} exists already", folder=folder)
    names = _folder_names(exam, module)
    report = FreezeReport()
    try:
        for ref, name in names.items():
            pool = Pool.open(module.pool_root(ref))
            copy = target / name
            (copy / "questions").mkdir(parents=True)
            (copy / "images").mkdir()
            shutil.copy2(pool.root / POOL_FILE, copy / POOL_FILE)
            report.files.append(copy / POOL_FILE)
            wanted: list[Question] = []
            for entry in exam.questions:
                if entry.pool == ref:
                    question = pool.find(entry.id)
                    wanted.append(question)
                    if question.parent is not None:
                        wanted.append(question.parent)
            for question in wanted:
                dest = copy / "questions" / question.path.parent.name / question.path.name
                if dest.exists():
                    continue
                dest.parent.mkdir(exist_ok=True)
                shutil.copy2(question.path, dest)
                report.files.append(dest)
                images = list(question.images)
                vid = str(question.get("vignette") or "")
                if vid and pool.has_vignette(vid):  # the vignette goes with its questions, once
                    vignette = pool.find_vignette(vid)
                    dest = copy / "vignettes" / vignette.path.name
                    if not dest.exists():
                        dest.parent.mkdir(exist_ok=True)
                        shutil.copy2(vignette.path, dest)
                        report.files.append(dest)
                        images += vignette.images
                for image in images:
                    source = pool.image_file(image)
                    if source is not None and not (copy / "images" / source.name).exists():
                        shutil.copy2(source, copy / "images" / source.name)
                        report.files.append(copy / "images" / source.name)
    except BaseException:
        shutil.rmtree(target, ignore_errors=True)
        raise
    exam.frozen = Frozen(datetime.date.today().isoformat(), default_author() if by is None else by, folder, names)
    if exam.shuffle != "none" and not exam.seed:
        exam.seed = random.SystemRandom().randrange(1, 2**31)
    exam.save()
    report.questions = len(exam.questions)
    return report


def unfreeze(exam: Exam) -> None:
    """Take the exam back into work: its copies of the questions go, it reads the pools again."""
    if not exam.frozen:
        return
    folder = exam.root / exam.frozen.folder
    if exam.frozen.folder and folder.is_dir() and folder.parent == exam.root:
        shutil.rmtree(folder)
    exam.frozen = None
    exam.save()
