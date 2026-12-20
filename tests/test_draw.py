"""Drawing an exam by its blueprint, with an invented pool."""

from __future__ import annotations

import random

import pytest

from markwise import yamlio
from markwise.checks import ERROR, check_question
from markwise.draw import blueprint_counts, draw, redraw
from markwise.exam import BlueprintRow, Exam, ExamSection
from markwise.module import Module
from markwise.pool import Pool, PoolSettings


def question(qid: str, concept: str, level: str = "understand", seconds: int = 60, **extra) -> dict:
    data = {
        "id": qid, "concept": concept, "type": "single", "level": level, "time_seconds": seconds, "status": "released",
        "exam": True, "quiz": False,
        "stem": {"de": f"Frage {qid}?", "en": f"Question {qid}?"},
        "options": [{"id": letter, "text": {"de": f"Antwort {letter}", "en": f"Answer {letter}"},
                     "correct": letter == "a"} for letter in "abcd"],
    }
    data.update(extra)
    return data


def make_pool(root, questions: list[dict]) -> Pool:
    pool = Pool.create(root, PoolSettings(name="Invented", languages=["de", "en"], min_options=4, max_options=5,
                                          concepts={"alpha": {"name": "Alpha"}, "beta": {"name": "Beta"}}))
    for data in questions:
        path = pool.path_for(data["concept"], data["id"])
        path.parent.mkdir(parents=True, exist_ok=True)
        yamlio.dump(data, path)
    return pool


@pytest.fixture
def module(tmp_path):
    questions = [question(f"al-{n:03d}", "alpha", "remember" if n <= 4 else "apply") for n in range(1, 9)]
    questions += [question(f"be-{n:03d}", "beta", seconds=120) for n in range(1, 6)]
    questions.append(question("al-001-v1", "alpha", "remember", variant_of="al-001"))
    questions.append(question("al-020", "alpha", exam=False, quiz=True))  # quizzes only
    questions.append(question("al-021", "alpha", status="retired"))
    make_pool(tmp_path / "pool", questions)
    return Module.create(tmp_path / "module", "Invented Module", "IM", pools=[tmp_path / "pool"])


def test_the_invented_questions_are_free_of_errors(module):
    pool = module.open_pools()[0]
    for q in pool.load()[0]:
        assert not [f for f in check_question(pool.attach_parent(q), pool) if f.severity == ERROR], q.id


def test_drawing_fills_each_row_and_never_takes_two_of_a_family(module):
    exam = Exam.create(module, "Klausur", "2027-01-21", author="")
    ref = module.pools[0]
    exam.blueprint = [BlueprintRow(ref, "alpha", 5, "remember"), BlueprintRow(ref, "beta", 2, points=3)]
    report = draw(exam, module, random.Random(1))
    ids = [q.id for q in exam.questions]
    # alpha/remember offers al-001..004 and the variant al-001-v1, but only one of al-001 and its variant
    assert report.drawn == 6 and [(s.row, s.wanted, s.found) for s in report.shortfalls] == [(0, 5, 4)]
    assert len({i.removesuffix("-v1") for i in ids if i.startswith("al")}) == 4
    assert [q.points for q in exam.questions if q.id.startswith("be")] == [3, 3]
    assert [q.points for q in exam.questions if q.id.startswith("al")] == [1, 1, 1, 1]
    assert not {"al-020", "al-021"} & set(ids)
    assert blueprint_counts(exam, module) == [{"wanted": 5, "has": 4, "available": 5},
                                              {"wanted": 2, "has": 2, "available": 5}]


def test_drawing_takes_released_and_piloted_questions_only(tmp_path):
    questions = [question("be-001", "beta"), question("be-002", "beta", status="piloted"),
                 question("be-003", "beta", status="draft"), question("be-004", "beta", status="draft")]
    make_pool(tmp_path / "pool", questions)
    module = Module.create(tmp_path / "module", "Invented Module", "IM", pools=[tmp_path / "pool"])
    exam = Exam.create(module, "Klausur", "2027-01-21", author="")
    exam.blueprint = [BlueprintRow(module.pools[0], "beta", 4)]
    report = draw(exam, module, random.Random(1))
    assert sorted(q.id for q in exam.questions) == ["be-001", "be-002"]
    assert [(s.wanted, s.found) for s in report.shortfalls] == [(4, 2)]
    assert blueprint_counts(exam, module) == [{"wanted": 4, "has": 2, "available": 2}]
    assert redraw(exam, module, 0, random.Random(2)) is None  # no draft stands in for a drawn question either


def test_drawn_questions_go_into_the_section_about_their_concept(module):
    exam = Exam.create(module, "Klausur", "2027-01-21", author="")
    ref = module.pools[0]
    exam.sections = [ExamSection("s1", "Teil A", concepts=[(ref, "beta")]), ExamSection("s2", "Teil B", concepts=[(ref, "alpha")])]
    exam.blueprint = [BlueprintRow(ref, "alpha", 2, "apply"), BlueprintRow(ref, "beta", 3)]
    draw(exam, module, random.Random(2))
    flat = exam.flat()
    assert [getattr(x, "title", None) or x.id[:2] for x in flat] == ["Teil A", "be", "be", "be", "Teil B", "al", "al"]
    exam.save()
    again = Exam.open(exam.root)
    assert [r.to_toml() for r in again.blueprint] == [r.to_toml() for r in exam.blueprint]


def test_a_section_about_two_concepts_takes_the_questions_of_both(module):
    exam = Exam.create(module, "Klausur", "2027-01-21", author="")
    ref = module.pools[0]
    exam.sections = [ExamSection("s1", "Teil A", concepts=[(ref, "alpha"), (ref, "beta")]), ExamSection("s2", "Teil B")]
    exam.blueprint = [BlueprintRow(ref, "alpha", 2, "apply"), BlueprintRow(ref, "beta", 3)]
    draw(exam, module, random.Random(2))
    assert [getattr(x, "title", None) or x.id[:2] for x in exam.flat()] == ["Teil A", "al", "al", "be", "be", "be", "Teil B"]


def test_a_test_exam_and_the_exam_share_no_question(module):
    ref = module.pools[0]
    first = Exam.create(module, "Probeklausur", "2026-12-17", author="")
    first.blueprint = [BlueprintRow(ref, "alpha", 4)]
    draw(first, module, random.Random(3))
    first.save()
    second = Exam.create(module, "Klausur", "2027-01-21", author="")
    second.blueprint = [BlueprintRow(ref, "alpha", 10)]
    report = draw(second, module, random.Random(4))
    families = lambda e: {q.id.removesuffix("-v1") for q in e.questions}  # noqa: E731
    assert not families(first) & families(second)
    assert report.shortfalls[0].found == 8 - 4  # al-001..008 without the four of the test exam
    report = draw(second, module, random.Random(4), avoid_other_exams=False)
    assert report.shortfalls[0].found == 8


def test_one_question_can_be_swapped_for_another_of_its_concept(module):
    exam = Exam.create(module, "Klausur", "2027-01-21", author="")
    ref = module.pools[0]
    exam.blueprint = [BlueprintRow(ref, "beta", 4)]
    draw(exam, module, random.Random(5))
    exam.questions[0].points = 7
    before = [q.id for q in exam.questions]
    new = redraw(exam, module, 0, random.Random(6))
    assert new.id.startswith("be") and new.id not in before and exam.questions[0].points == 7
    # the only beta question not in the exam now is the one just taken out
    assert redraw(exam, module, 0, random.Random(6)).id == before[0]
    exam.blueprint = [BlueprintRow(module.pools[0], "beta", 5)]
    draw(exam, module, random.Random(7))
    assert redraw(exam, module, 0, random.Random(8)) is None


def test_the_check_compares_the_exam_with_its_blueprint_and_its_duration(module):
    exam = Exam.create(module, "Klausur", "2027-01-21", author="")
    ref = module.pools[0]
    exam.blueprint = [BlueprintRow(ref, "beta", 3)]
    exam.duration = 5
    draw(exam, module, random.Random(9))
    codes = {f.code: f.params for f in exam.check(module)}
    assert "exam_blueprint" not in codes and codes["exam_too_long"] == {"minutes": "6", "duration": "5"}
    exam.questions.pop()
    exam.duration = 0
    codes = {f.code: f.params for f in exam.check(module)}
    assert codes["exam_blueprint"]["has"] == "2" and "exam_too_long" not in codes


def test_the_command_line_draws_freezes_and_imports_participants(module, tmp_path, capsys):
    import json as jsonlib
    from markwise import cli, lifecycle
    exam = Exam.create(module, "Klausur", "2027-01-21", author="")
    run = lambda *a: (cli.main([*a, "--json"]), jsonlib.loads(capsys.readouterr().out))[1]  # noqa: E731
    assert run("exam", "settings", str(exam.root), "--duration", "60", "--shuffle", "groups", "--spares", "2",
               "--examiner", "Erika Beispiel", "--examiner", "Max Muster")["shuffle"] == "groups"
    run("exam", "blueprint", str(exam.root), "--concept", "beta", "--count", "3")
    assert run("exam", "draw", str(exam.root), "--seed", "1") == {"drawn": 3, "shortfalls": []}
    shown = run("exam", "show", str(exam.root))
    assert shown["blueprint"] == [{"pool": module.pools[0], "concept": "beta", "count": 3, "wanted": 3, "has": 3,
                                   "available": 5}]
    assert run("exam", "redraw", str(exam.root), shown["questions"][0]["id"])["new"].startswith("be")
    pool = module.open_pools()[0]
    taken_back = pool.find(Exam.open(exam.root).questions[0].id)
    taken_back.data["status"] = "draft"  # a draft again after drawing, as after a withdrawn release
    taken_back.save()
    assert cli.main(["exam", "freeze", str(exam.root), "--by", "Erika Beispiel"]) != 0  # not released any more
    capsys.readouterr()
    lifecycle.release(pool, taken_back.id, "Erika Beispiel")
    assert run("exam", "freeze", str(exam.root), "--by", "Erika Beispiel")["questions"] == 3
    assert cli.main(["exam", "draw", str(exam.root)]) != 0  # frozen
    capsys.readouterr()
    export = tmp_path / "export.csv"
    export.write_text("Kennung;Student;Gruppe\n77;Muster, Max;1\n", encoding="utf-8")
    assert run("exam", "participants", str(exam.root), str(export), "--number", "Kennung", "--name", "Student")["total"] == 1
    assert run("exam", "show", str(exam.root))["participants"] == 1
