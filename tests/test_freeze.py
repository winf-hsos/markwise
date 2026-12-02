"""Freezing an exam, with an invented pool."""

from __future__ import annotations

import random

import pytest

from markwise import lifecycle
from markwise.draw import draw
from markwise.exam import BlueprintRow, Exam, ExamFrozen
from markwise.freeze import FreezeError, freeze, unfreeze
from markwise.module import Module

from test_draw import make_pool, question


@pytest.fixture
def module(tmp_path):
    questions = [question(f"al-{n:03d}", "alpha", status="draft") for n in range(1, 4)]
    questions.append(question("al-001-v1", "alpha", variant_of="al-001", image="sketch", status="draft"))
    pool = make_pool(tmp_path / "pool", questions)
    (pool.images_dir / "sketch.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg"/>', encoding="utf-8")
    return Module.create(tmp_path / "module", "Invented Module", "IM", pools=[tmp_path / "pool"])


def exam_with(module, ids):
    exam = Exam.create(module, "Klausur", "2027-01-21", author="")
    for qid in ids:
        exam.add(module, module.pool_root(module.pools[0]), qid)
    exam.examiners = ["Erika Beispiel", "Max Muster"]
    exam.save()
    return exam


def test_only_an_exam_whose_questions_are_released_can_be_frozen(module):
    exam = exam_with(module, ["al-001-v1", "al-002"])
    with pytest.raises(FreezeError) as refused:
        freeze(exam, module, by="Erika Beispiel")
    assert refused.value.code == "freeze_unreleased" and refused.value.params["ids"] == "al-001-v1, al-002"
    pool = module.open_pools()[0]
    for qid in ("al-001-v1", "al-002"):
        lifecycle.release(pool, qid, "Erika Beispiel")
    report = freeze(exam, module, by="Erika Beispiel")
    assert report.questions == 2
    copy = exam.root / "Fragen" / "pool"
    # the variant, the question it varies, its figure and the pool's settings
    assert {p.relative_to(copy).as_posix() for p in report.files} == {
        "pool.toml", "questions/alpha/al-001-v1.yaml", "questions/alpha/al-001.yaml", "images/sketch.svg",
        "questions/alpha/al-002.yaml"}
    again = Exam.open(exam.root)
    assert again.frozen.by == "Erika Beispiel" and again.frozen.pools == {module.pools[0]: "pool"}
    assert again.pool_root(module, module.pools[0]) == copy


def test_a_frozen_exam_reads_its_own_copies_and_cannot_be_changed(module):
    exam = exam_with(module, ["al-002"])
    lifecycle.release(module.open_pools()[0], "al-002", "Erika Beispiel")
    exam.shuffle = "groups"
    freeze(exam, module, by="Erika Beispiel")
    assert exam.seed > 0
    # the pool changes afterwards; the frozen exam does not notice
    lifecycle.retire(module.open_pools()[0], "al-002")
    assert not [f for f in exam.check(module) if f.severity == "error"]
    with pytest.raises(ExamFrozen):
        exam.add(module, module.pool_root(module.pools[0]), "al-003")
    with pytest.raises(ExamFrozen):
        exam.rename(module, "Neu", "2027-01-22")
    exam.blueprint = [BlueprintRow(module.pools[0], "alpha", 1)]
    with pytest.raises(ExamFrozen):
        draw(exam, module, random.Random(1))
    unfreeze(exam)
    assert not (exam.root / "Fragen").exists() and Exam.open(exam.root).frozen is None
    assert "exam_retired" in {f.code for f in exam.check(module)}


def test_an_exam_with_errors_is_not_frozen(module):
    exam = exam_with(module, ["al-002"])
    lifecycle.release(module.open_pools()[0], "al-002", "Erika Beispiel")  # released, so that only the error stops it
    exam.questions[0].points = 0
    with pytest.raises(FreezeError) as refused:
        freeze(exam, module, by="Erika Beispiel")
    assert refused.value.code == "freeze_errors" and not (exam.root / "Fragen").exists()


def test_unreleased_questions_are_named_before_any_other_error(module):
    exam = exam_with(module, ["al-002"])
    exam.questions[0].points = 0
    with pytest.raises(FreezeError) as refused:
        freeze(exam, module, by="Erika Beispiel")
    assert refused.value.code == "freeze_unreleased" and refused.value.params["ids"] == "al-002"
