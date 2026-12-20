"""Vignettes: a situation several questions refer to, kept in the pool and printed once before its questions.
Invented questions only."""

from __future__ import annotations

import random

import pymupdf
import pytest

from markwise import booklet, catalog, editing
from markwise.checks import check_question, check_vignette
from markwise.exam import Exam, ExamQuestion
from markwise.freeze import freeze
from markwise.importer import import_pool
from markwise.module import Module
from markwise.shuffle import make_variant

from test_core import write_legacy


def _released(pool, n: int, vignette: str = "") -> list[str]:
    ids = []
    for k in range(n):
        q = pool.new_question("colours", "single", author="Examiner A")
        for lang in ("de", "en"):
            q.data["stem"][lang] = f"Question {k} about the paint shop?"
            for o in q.data["options"]:
                o["text"][lang] = f"Answer {o['id']}"
        q.data["status"] = "released"
        if vignette:
            q.data["vignette"] = vignette
        q.save()
        ids.append(q.id)
    return ids


@pytest.fixture
def setup(tmp_path):
    import_pool(write_legacy(tmp_path / "legacy"), tmp_path / "pool")
    module = Module.create(tmp_path / "module", "Invented Module", "IM", pools=[tmp_path / "pool"])
    pool = module.open_pools()[0]
    v = pool.new_vignette("Paint shop", author="Examiner A", lang="en")
    editing.save_vignette(pool, v.id, {"title": {"de": "Farbengeschäft", "en": "Paint shop"},
                                       "text": {"de": "Ein Geschäft mischt Farben.", "en": "A shop mixes paint."}},
                     author="Examiner A")
    return module, pool, v.id


def test_a_vignette_is_kept_and_checked_in_the_pool(setup):
    module, pool, vid = setup
    assert pool.vignette_path(vid).is_file() and vid.endswith("-vig-001")
    assert check_vignette(pool.find_vignette(vid), pool) == []
    (qid,) = _released(pool, 1, vid)
    rows = catalog.vignette_rows(pool, "en")
    assert rows[0]["title"] == "Paint shop" and rows[0]["questions"] == [qid]
    assert catalog.detail(pool, qid)["vignette"]["id"] == vid
    assert catalog.vignette_detail(pool, vid)["released"] == [qid]
    with pytest.raises(ValueError):
        pool.delete_vignette(vid)  # a question refers to it
    # a question naming a vignette the pool does not have is an error
    q = pool.find(qid)
    q.data["vignette"] = "nowhere"
    assert any(f.code == "vignette_missing" for f in check_question(q, pool))
    editing.save(pool, qid, {"vignette": ""}, author="Examiner A")
    assert "vignette" not in pool.find(qid).data
    pool.delete_vignette(vid)
    assert not pool.vignette_files()


def test_the_questions_of_a_vignette_stay_together_in_the_exam(setup):
    module, pool, vid = setup
    first, second = _released(pool, 2, vid)
    loose = _released(pool, 2)
    exam = Exam.create(module, "Mock Exam", "2027-01-21", "en", "inline", author="")
    exam.add(module, pool.root, first)
    exam.add(module, pool.root, loose[0])
    exam.add(module, pool.root, loose[1])
    exam.add(module, pool.root, second)  # moves up behind the first of its vignette
    assert [q.id for q in exam.questions] == [first, second, *loose]
    # time: only the questions count, their time includes reading the vignette; an old reading time is ignored
    v = pool.find_vignette(vid)
    v.data["time_seconds"] = 90
    v.save(force=True)
    exam.duration = 1
    too_long = next(f for f in exam.check(module) if f.code == "exam_too_long")
    assert int(too_long.params["minutes"]) == 4
    editing.save_vignette(pool, vid, {"title": {"de": "Farbengeschäft", "en": "Paint shop"}}, author="Examiner A")
    assert "time_seconds" not in pool.find_vignette(vid).data  # saving drops the old field
    # split by hand, the check says so
    exam.set_flat([ExamQuestion(q.pool, q.id, q.points) for q in [exam.questions[i] for i in (0, 2, 1, 3)]])
    assert any(f.code == "exam_vignette_split" for f in exam.check(module))
    exam.keep_vignettes_together(module)
    assert [q.id for q in exam.questions][:2] == [first, second]


def test_shuffling_moves_a_vignette_as_one_block():
    keys = [None, "v", "v", "v", None, None, "w", "w"]
    for number in range(1, 30):
        variant = make_variant("individual", 7, number, [["a", "b"]] * len(keys), [False] * len(keys),
                               lambda i: None, lambda i: keys[i])
        order = variant.order
        for key, members in (("v", [1, 2, 3]), ("w", [6, 7])):
            at = order.index(members[0])
            assert order[at:at + len(members)] == members, (number, order)
    # without vignettes the orders are the ones shuffling gave before vignettes existed
    variant = make_variant("individual", 7, 3, [["a"]] * 6, [True] * 6, lambda i: None)
    expected = list(range(6))
    random.Random("7:3").shuffle(expected)
    assert variant.order == expected


def test_the_vignette_is_printed_once_before_its_questions(setup):
    module, pool, vid = setup
    loose = _released(pool, 1)
    block = _released(pool, 3, vid)
    exam = Exam.create(module, "Mock Exam", "2027-01-21", "de", "inline", author="")
    exam.examiners = ["Examiner A", "Examiner B"]
    for qid in loose + block:
        exam.add(module, pool.root, qid)
    exam.save()
    folder = booklet.print_exam(exam).folder
    text = "".join(page.get_text() for page in pymupdf.open(folder / "Klausurheft mit Antworten.pdf"))
    assert text.count("Ein Geschäft mischt Farben.") == 1
    assert "Zu den Aufgaben 2–4" in text
    assert text.index("Ein Geschäft mischt Farben.") < text.index("Question 0 about", text.index("Farbengeschäft"))
    # with an answer sheet the vignette stands in the question booklet, not on the sheet
    exam.answers = "sheet"
    exam.save()
    folder = booklet.print_exam(exam).folder
    assert "Ein Geschäft mischt Farben." in "".join(p.get_text() for p in pymupdf.open(folder / "Klausurheft.pdf"))
    assert "Ein Geschäft" not in "".join(p.get_text() for p in pymupdf.open(folder / "Antwortbogen.pdf"))


def test_freezing_takes_the_vignette_along(setup):
    module, pool, vid = setup
    block = _released(pool, 2, vid)
    exam = Exam.create(module, "Mock Exam", "2027-01-21", "en", "inline", author="")
    exam.examiners = ["Examiner A", "Examiner B"]
    for qid in block:
        exam.add(module, pool.root, qid)
    exam.save()
    report = freeze(exam, module, by="Examiner A")
    assert any(path.parent.name == "vignettes" and path.stem == vid for path in report.files)
    frozen_pool = exam.open_pool(module, exam.questions[0].pool)
    assert frozen_pool.has_vignette(vid)


def test_the_window_creates_saves_and_lists_vignettes(setup):
    from markwise.app.api import Api

    module, pool, vid = setup
    api = Api()
    made = api.create_vignette(str(pool.root), "Werkstatt", "de")["data"]
    assert made["data"]["title"]["de"] == "Werkstatt" and made["questions"] == []
    saved = api.save_vignette(str(pool.root), made["id"], {"text": {"de": "Eine Werkstatt.", "en": "A workshop."}},
                              made["mtime_ns"])["data"]
    assert saved["changed"] and saved["vignette"]["data"]["text"]["en"] == "A workshop."
    # a new question started from the vignette refers to it
    question = api.create_question(str(pool.root), "colours", "single", None, made["id"])["data"]
    assert question["data"]["vignette"] == made["id"] and question["vignette"]["id"] == made["id"]
    listed = api.list_questions(str(module.root))["data"]
    assert {v["id"] for v in listed["vignettes"]} == {vid, made["id"]}
    assert next(q for q in listed["questions"] if q["id"] == question["id"])["vignette_title"] == "Werkstatt"
    assert api.delete_vignette(str(pool.root), made["id"])["code"] == "vignette_in_use"
    # the exam page reads the vignette with the question, in the exam's language
    items = api.exam_items("en", [{"pool": str(pool.root), "id": question["id"]}])["data"]
    assert items["items"][0]["vignette"]["text"] == "A workshop." and "vignette_many" in items["words"]


def test_the_command_line_looks_after_vignettes(setup, tmp_path, capsys):
    import json

    from markwise.cli import main

    module, pool, vid = setup

    def run(*argv):
        capsys.readouterr()
        code = main([*argv, "--json"])
        out = capsys.readouterr().out
        return code, json.loads(out) if out.strip().startswith(("{", "[")) else out

    code, made = run("vignette", "new", str(pool.root), "--title", "Werkstatt", "--text", "Eine Werkstatt.")
    new = made["id"]
    assert code == 1 and made["questions"] == []  # the English text is still missing, an error
    assert {f["code"] for f in made["findings"]} == {"vignette_text_missing", "vignette_title_missing"}
    text = tmp_path / "text.txt"
    text.write_text("A workshop.\n\nIt has **two** rooms.\n", encoding="utf-8")
    code, changed = run("vignette", "set", str(pool.root), new, "text.en", str(text), "--from-file")
    assert code == 0 and changed["changed"]
    assert pool.find_vignette(new).get("text")["en"] == "A workshop.\n\nIt has **two** rooms."
    code, _ = run("vignette", "set", str(pool.root), new, "title.en", "Workshop")
    assert run("vignette", "set", str(pool.root), new, "time_seconds", "90")[0] == 2  # a vignette has no time
    assert run("vignette", "set", str(pool.root), new, "status", "released")[0] == 2

    code, question = run("question", "new", str(pool.root), "--concept", "colours", "--vignette", new)
    assert code == 0 and question["vignette"] == new
    assert run("question", "new", str(pool.root), "--concept", "colours", "--vignette", "nope")[0] == 2
    code, listed = run("question", "list", str(module.root), "--vignette", new)
    assert [q["id"] for q in listed] == [question["id"]]
    code, rows = run("vignette", "list", str(module.root), "--search", "workshop", "--lang", "en")
    assert [r["id"] for r in rows] == [new] and rows[0]["questions"] == [question["id"]]

    code, answer = run("vignette", "delete", str(pool.root), new)
    assert code == 2 and "error" in answer  # a question refers to it
    run("question", "set", str(pool.root), question["id"], "vignette", "")
    assert run("vignette", "delete", str(pool.root), new)[1] == {"deleted": new}

    # check reports a broken vignette with the others
    pool.vignette_path("im-vig-404").write_text("id: im-vig-404\ntext: {de: Nur deutsch}\n", encoding="utf-8")
    code, report = run("check", str(pool.root))
    assert code == 1 and any(f["params"].get("vignette") == "im-vig-404" for f in report["findings"])


def test_a_vignette_is_an_element_of_the_exam(setup):
    from markwise.exam import ExamSection, ExamVignette

    module, pool, vid = setup
    first, second = _released(pool, 2, vid)
    loose = _released(pool, 2)
    exam = Exam.create(module, "Mock Exam", "2027-01-21", "en", "inline", author="")
    for qid in (loose[0], first, loose[1], second):
        exam.add(module, pool.root, qid)
    flat = exam.flat()
    # it comes in before the first of its questions, which follow it as one block
    assert [x.id for x in flat] == [loose[0], vid, first, second, loose[1]]
    assert isinstance(flat[1], ExamVignette)
    exam.save()
    again = Exam.open(exam.root)
    assert [(type(x).__name__, x.id) for x in again.flat()] == [(type(x).__name__, x.id) for x in flat]

    # moving the vignette takes its questions along; a question dropped elsewhere comes back into the block
    ref = exam.questions[0].pool
    items = [x for x in again.flat() if not isinstance(x, ExamVignette) and x.id not in (first, second)]
    items += [ExamVignette(ref, vid), next(q for q in again.questions if q.id == first)]
    items.insert(0, next(q for q in again.questions if q.id == second))
    again.set_flat(items)
    again.keep_vignettes_together(module)
    assert [x.id for x in again.flat()] == [loose[0], loose[1], vid, second, first]  # in the order they stood

    # an empty vignette at the end of one section stays there, before the next section
    a, b = ExamSection("s1", "Part A"), ExamSection("s2", "Part B")
    other = pool.new_vignette("Other", author="Examiner A", lang="en")
    again.set_flat([a, *[q for q in again.questions if q.id in loose], ExamVignette(ref, other.id), b,
                    ExamVignette(ref, vid), *[q for q in again.questions if q.id in (first, second)]])
    again.save()
    order = [x.id for x in Exam.open(exam.root).flat()]
    assert order == ["s1", loose[0], loose[1], other.id, "s2", vid, second, first]
    found = {f.code: f for f in again.check(module)}
    assert found["exam_vignette_empty"].params["vignette"] == other.id
    # a vignette named twice stays once
    again.set_flat([*again.flat(), ExamVignette(ref, vid)])
    again.keep_vignettes_together(module)
    assert [x.id for x in again.flat()].count(vid) == 1


def test_a_question_is_given_to_a_vignette_from_the_exam(setup):
    from markwise.app.api import Api

    module, pool, vid = setup
    first, second = _released(pool, 2, vid)
    loose = _released(pool, 2)
    exam = Exam.create(module, "Mock Exam", "2027-01-21", "en", "inline", author="")
    for qid in (first, second, *loose):
        exam.add(module, pool.root, qid)
    exam.save()
    api = Api()
    detail = api.assign_vignette(str(exam.root), str(pool.root), loose[1], vid)["data"]
    order = [e.get("vignette") or e.get("id") for e in detail["entries"]]
    assert order == [vid, first, second, loose[1], loose[0]]
    assert pool.find(loose[1]).get("vignette") == vid and pool.find(loose[1]).status == "released"
    # and taken from it again: right behind the block
    detail = api.assign_vignette(str(exam.root), str(pool.root), first, "")["data"]
    assert [e.get("vignette") or e.get("id") for e in detail["entries"]] == [vid, second, loose[1], first, loose[0]]
    assert "vignette" not in pool.find(first).data
    assert api.assign_vignette(str(exam.root), str(pool.root), first, "nope")["code"] == "vignette_missing"
    # an empty vignette comes in through the entries like a section
    other = pool.new_vignette("Other", author="Examiner A", lang="en")
    entries = detail["entries"] + [{"vignette": other.id, "pool": str(pool.root)}]
    detail = api.update_exam(str(exam.root), {"entries": entries})["data"]
    assert detail["entries"][-1] == {"vignette": other.id, "pool": str(pool.root)}
