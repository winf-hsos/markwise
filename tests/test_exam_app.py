"""The exam page's requests for Phase 2: blueprint, drawing, freezing and participants, with invented data only."""

from __future__ import annotations

from markwise.app.api import Api
from markwise.exam import Exam
from markwise.module import Module

from test_draw import make_pool, question


def setup(tmp_path):
    questions = [question(f"al-{n:03d}", "alpha", status="released") for n in range(1, 6)]
    questions += [question(f"be-{n:03d}", "beta", status="released") for n in range(1, 4)]
    make_pool(tmp_path / "pool", questions)
    module = Module.create(tmp_path / "module", "Invented Module", "IM", pools=[tmp_path / "pool"])
    exam = Exam.create(module, "Klausur", "2027-01-21", author="")
    return module, exam, str(module.pool_root(module.pools[0]))


def data(answer):
    assert "data" in answer, answer
    return answer["data"]


def test_the_page_sets_a_blueprint_draws_and_redraws(tmp_path):
    module, exam, pool = setup(tmp_path)
    api = Api()
    detail = data(api.update_exam(str(exam.root), {
        "duration": 60, "shuffle": "groups", "spares": 2,
        "blueprint": [{"pool": pool, "concept": "alpha", "count": 3, "level": ""},
                      {"pool": pool, "concept": "beta", "count": 1, "points": 4}, {"pool": pool, "concept": ""}]}))
    assert (detail["duration"], detail["shuffle"], detail["spares"]) == (60, "groups", 2)
    assert [(r["concept"], r["count"], r["has"], r["available"]) for r in detail["blueprint"]] == [
        ("alpha", 3, 0, 5), ("beta", 1, 0, 3)]
    drawn = data(api.draw_exam(str(exam.root)))
    assert drawn["drawn"] == 4 and not drawn["shortfalls"]
    assert [r["has"] for r in drawn["blueprint"]] == [3, 1]
    first = drawn["entries"][0]
    swapped = data(api.redraw_question(str(exam.root), first["pool"], first["id"]))
    assert swapped["old"] == first["id"] and swapped["new"] != first["id"]
    assert first["id"] not in [e.get("id") for e in swapped["entries"]]
    assert api.redraw_question(str(exam.root), pool, "al-404")["code"] == "question_not_in_exam"


def test_a_frozen_exam_refuses_changes_but_shows_its_copies(tmp_path):
    module, exam, pool = setup(tmp_path)
    api = Api()
    data(api.update_exam(str(exam.root), {"entries": [{"pool": pool, "id": "al-001", "points": 1}],
                                          "examiners": ["Erika Beispiel", "Max Muster"]}))
    frozen = data(api.freeze_exam(str(exam.root)))
    assert frozen["frozen"]["folder"].endswith("Fragen") and frozen["copied"] == 1
    assert frozen["entries"][0]["pool"] == pool  # the page still finds the question among the pool's
    assert api.update_exam(str(exam.root), {"entries": []})["code"] == "exam_frozen"
    assert api.draw_exam(str(exam.root))["code"] == "exam_frozen"
    assert data(api.update_exam(str(exam.root), {"spares": 3}))["spares"] == 3  # printing stays open
    # the booklet text comes from the copy, whatever happens to the pool
    path = module.open_pools()[0].find("al-001").path
    path.write_text(path.read_text(encoding="utf-8").replace("Frage al-001?", "Geändert?"), encoding="utf-8")
    item = data(api.exam_items("de", [{"pool": pool, "id": "al-001"}], str(exam.root)))["items"][0]
    assert item["stem"] == "Frage al-001?"
    assert data(api.unfreeze_exam(str(exam.root)))["frozen"] is None
    assert api.freeze_exam(str(Exam.create(module, "Leer", "2027-02-01", author="").root))["code"] == "freeze_empty"


def test_the_participant_list_is_previewed_imported_and_removed(tmp_path):
    module, exam, pool = setup(tmp_path)
    export = tmp_path / "export.csv"
    export.write_text("Matrikelnummer;Name;Vorname\n1000002;Zett;Ida\n1000001;Ahrens;Bo\n", encoding="utf-8")
    api = Api()
    preview = data(api.preview_participants(str(export)))
    assert preview["header"] == ["Matrikelnummer", "Name", "Vorname"] and preview["total"] == 2
    assert preview["columns"] == {"student_number": "Matrikelnummer", "last_name": "Name", "first_name": "Vorname"}
    detail = data(api.import_participants(str(exam.root), str(export), preview["columns"]))
    assert detail["participants"] == 2 and detail["imported"]["added"] == 2 and detail["participants_file"]
    refused = api.import_participants(str(exam.root), str(export), {"last_name": "Name"})
    assert refused["code"] == "participants_no_number"
    assert data(api.remove_participants(str(exam.root)))["participants"] == 0
