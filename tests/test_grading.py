"""Grading by § 5 (3) AT, with invented exams and machine-made ticks only."""

from __future__ import annotations

import pytest
from openpyxl import load_workbook

from markwise import grading, scans
from markwise.grading import Question, grade_of, score

from test_booklet import exam, shuffled  # noqa: F401 (fixtures)
from test_scans import filled_in, tick, write_pdf


def test_the_grade_steps_of_letter_f():
    # pass mark 40 of 100: 60 points above it can be reached
    assert grade_of(39.9, 40, 100) == (5.0, None)
    assert grade_of(40, 40, 100)[0] == 4.0
    assert grade_of(40 + 0.12 * 60, 40, 100)[0] == 3.7
    assert grade_of(40 + 0.50 * 60, 40, 100)[0] == 2.3
    assert grade_of(40 + 0.849 * 60, 40, 100)[0] == 1.3
    assert grade_of(40 + 0.85 * 60, 40, 100)[0] == 1.0
    assert grade_of(100, 40, 100) == (1.0, 100.0)


def test_choice_questions_score_all_or_nothing_or_partly_never_below_zero():
    single = Question(1, "p", "s", "single", 2, ["a"], list("abcd"))
    multiple = Question(2, "p", "m", "multiple", 3, ["a", "c"], list("abcd"))
    assert score(single, ["a"], "partial") == 2 and score(single, ["a", "b"], "partial") == 0
    assert score(single, [], "all") == 0
    assert score(multiple, ["a", "c"], "all") == 3 and score(multiple, ["a"], "all") == 0
    assert score(multiple, ["a"], "partial") == 1.5
    assert score(multiple, ["a", "c", "d"], "partial") == 1.5  # a wrong tick takes back a right one
    assert score(multiple, ["b", "d"], "partial") == 0  # but never below zero
    assert score(multiple, list("abcd"), "partial") == 0
    assert score(multiple, [], "partial") == 0


def _answering(layout_data, right: dict[str, int]):
    """Tick the correct option (id "a" in the pool) of the first `right[booklet]` questions, a wrong one after."""
    def mark(img, layout, box, info, page):
        if box.kind != "answer":
            return
        printed = layout_data["variants"][str(info["variant"])]["questions"][box.question - 1]
        option = printed["options"][box.option]
        place = next(n for n, q in enumerate(EXAM_IDS, 1) if q == printed["id"])
        wanted = "a" if place <= right[info["booklet"]] else "b"
        if option == wanted:
            tick(img, layout, box)
    return mark


EXAM_IDS: list[str] = []


def _read(exam, right, tmp_path):
    import json
    from markwise import booklet
    EXAM_IDS[:] = [q.id for q in exam.questions]
    booklet.print_exam(exam)
    data = json.loads((exam.root / "Druck" / booklet.LAYOUT_FILE).read_text(encoding="utf-8"))
    images, _ = filled_in(exam, _answering(data, right))
    return scans.read_scan(exam, write_pdf(images, tmp_path / "scan.pdf"))


@pytest.fixture
def graded(shuffled, tmp_path):
    """Six questions of equal points; booklets 001 to 004 answer 6, 4, 2 and 0 of them correctly."""
    for q in shuffled.questions:
        q.points = 1
    shuffled.save()
    _read(shuffled, {"001": 6, "002": 4, "003": 2, "004": 0}, tmp_path)
    return shuffled


def test_pass_mark_and_grades_follow_letters_e_and_f(graded):
    result = grading.grade(graded)
    rows = {r["booklet"]: r for r in result["rows"]}
    assert [rows[b]["points"] for b in ("001", "002", "003", "004")] == [6, 4, 2, 0]
    # mean 3, so 80 % of the mean (2.4) is below 60 % of the maximum (3.6) and becomes the pass mark
    assert (result["maximum"], result["mean"], result["pass_mark"]) == (6, 3, 2.4)
    assert [rows[b]["grade"] for b in ("001", "002", "003", "004")] == [1.0, 2.7, 5.0, 5.0]
    assert result["passed"] == 2
    assert rows["001"]["name"] and rows["004"]["student_number"] == ""  # the spare booklet ticked no number
    assert not result["final"] and result["pending"]["no_number"] == 1 and result["pending"]["open_cases"] == 1
    scans.decide(graded, "004/student", "1000009")
    assert grading.grade(graded)["final"]


def test_a_struck_question_never_leaves_anyone_worse_off(graded):
    result = grading.strike(graded, 1, True, by="Erika Beispiel")
    rows = {r["booklet"]: r for r in result["rows"]}
    # without question 1: 5, 3, 1, 0 of 5 points, mean 2.25, pass mark 1.8; 002 would drop from 2.7 to 3.0
    assert (result["maximum"], result["pass_mark"], result["struck"]) == (5, 1.8, [1])
    assert rows["002"]["grade"] == 2.7 and rows["002"]["protected"]
    assert rows["001"]["grade"] == 1.0 and not rows["001"]["protected"]
    assert next(a for a in result["analysis"] if a["number"] == 1)["struck"]
    assert grading.strike(graded, 1, False)["struck"] == []
    with pytest.raises(grading.GradingError):
        grading.strike(graded, 7, True)


def test_the_results_go_into_a_workbook_in_the_exam_folder(graded):
    path = grading.write_results(graded)
    assert path == graded.root / "Ergebnisse.xlsx"
    book = load_workbook(path)
    assert book.sheetnames == ["Noten", "Punkte je Frage", "Aufgabenanalyse", "Überblick"]
    sheet = book["Noten"]
    head = next(r for r in range(1, 8) if sheet.cell(r, 1).value == "Heft")
    assert sheet.cell(1, 1).value == graded.title and sheet.freeze_panes == f"A{head + 1}"
    grades = [row for row in sheet.iter_rows(min_row=head, values_only=True)]
    assert grades[0][:7] == ("Heft", "Matrikelnummer", "Name", "Punkte", "Anteil", "Note", "Bestanden")
    assert sorted(row[5] for row in grades[1:]) == [1.0, 2.7, 5.0, 5.0]
    assert all(0 <= row[4] <= 1 for row in grades[1:])  # a share Excel shows as per cent
    assert sheet.cell(head + 1, 5).number_format == "0.0 %"
    points = book["Punkte je Frage"]
    assert [c.value for c in points[head]][3:5] == ["1", "2"]
    analysis = book["Aufgabenanalyse"]
    texts = [str(c.value) for row in analysis.iter_rows() for c in row if c.value is not None]
    assert "Name" not in texts and "Lösungsquote" in texts  # no personal data in the item analysis
    rate = next(c for row in analysis.iter_rows() for c in row if isinstance(c.value, float) and c.column == 5)
    assert rate.number_format == "0 %" and 0 <= rate.value <= 1


def test_the_results_follow_the_language_asked_for_not_the_exam(graded):
    path = grading.write_results(graded, lang="en")
    assert path.name == "Results.xlsx"
    assert load_workbook(path).sheetnames == ["Grades", "Points per question", "Item analysis", "Overview"]


def test_free_text_counts_the_points_ticked_in_its_strip(exam, tmp_path):
    from test_scans import a_everywhere
    images, _ = filled_in(exam, a_everywhere)
    scans.read_scan(exam, write_pdf(images, tmp_path / "scan.pdf"))
    result = grading.grade(exam)
    assert [r["scores"][2] for r in result["rows"]] == [1.0, 1.0]  # one of two points ticked in each booklet
    assert result["pending"] == {"open_cases": 0, "incomplete": 0, "unmarked": 0, "no_number": 0}


def test_command_line_and_interface_grade_strike_and_write(graded, capsys):
    import json

    from markwise import cli
    from markwise.app.api import Api
    assert cli.main(["exam", "grade", str(graded.root)]) == 0
    out = capsys.readouterr().out
    assert "PROVISIONAL" in out and "pass mark 2.4" in out and "passed 2" in out
    assert cli.main(["exam", "grade", str(graded.root), "--strike", "1", "--write", "--json"]) == 0
    answer = json.loads(capsys.readouterr().out)
    assert answer["struck"] == [1] and answer["file"].endswith("Ergebnisse.xlsx")
    api = Api()
    assert api.strike_question(str(graded.root), 1, False)["data"]["struck"] == []
    assert api.grade_exam(str(graded.root))["data"]["pass_mark"] == 2.4
    assert api.strike_question(str(graded.root), 9, True)["code"] == "grading_question_unknown"


def test_an_exam_without_booklets_or_with_a_print_too_old_to_read_has_no_results_but_no_error(exam):
    """Printed before booklets could be read, as an exam printed with Markwise before 0.4.0: the results page said
    "'int' object is not iterable" (Nicolas, 2026-12-21)."""
    import json

    from markwise import booklet
    result = grading.grade(exam)
    assert result["participants"] == 0 and result["old_print"] is False
    printed = booklet.print_exam(exam, booklets=2)
    lf = printed.folder / booklet.LAYOUT_FILE
    assert grading.grade(exam)["old_print"] is False
    lf.write_text(json.dumps({"version": 1, "exam": "X", "pages_per_booklet": 2, "booklets": 2, "boxes": []}),
                  encoding="utf-8")
    result = grading.grade(exam)
    assert result["participants"] == 0 and result["old_print"] is True and result["rows"] == []


def test_the_item_analysis_names_each_question_by_its_text(graded):
    analysis = grading.grade(graded)["analysis"]
    assert all(a["stem"] for a in analysis)


def test_a_chart_is_saved_into_the_exam_folder_as_a_png_and_nothing_else(graded):
    import base64

    import cv2
    import numpy as np

    from markwise.app.api import CHART_FOLDERS, Api
    png = cv2.imencode(".png", np.full((8, 12, 3), 200, np.uint8))[1].tobytes()
    url = "data:image/png;base64," + base64.b64encode(png).decode("ascii")
    api = Api()
    path = api.save_chart(str(graded.root), "Noten/verteilung: 1?", url)["data"]
    saved = graded.root / next(iter(set(CHART_FOLDERS.values()) & {p.name for p in graded.root.iterdir()}))
    assert saved.is_dir() and path == str(saved / "Notenverteilung 1.png") and (saved / "Notenverteilung 1.png").read_bytes() == png
    assert api.save_chart(str(graded.root), "x", "data:text/html;base64,PGI+")["code"] == "chart_invalid"
    assert api.copy_chart("data:image/svg+xml;base64,PGI+")["code"] == "chart_invalid"


OWN_STEPS = {"1.0": 90, "1.3": 80, "1.7": 70, "2.0": 60, "2.3": 50, "2.7": 45, "3.0": 40, "3.3": 30, "3.7": 20}


def test_the_examiners_set_pass_mark_and_grade_steps_for_an_exam(graded):
    """Nicolas, 2026-12-22. Points 6, 4, 2 and 0 of 6."""
    assert grading.grade(graded)["key"]["own"] is False
    result = grading.set_key(graded, {"pass_share": 50, "mean_less": None, "steps": OWN_STEPS}, by="Erika Beispiel")
    rows = {r["booklet"]: r for r in result["rows"]}
    assert (result["pass_mark"], result["pass_by_share"], result["pass_by_mean"]) == (3, 3, None)
    # 002: one of the three points above the mark, 33.3 %: 3.3 by the exam's own steps
    assert [rows[b]["grade"] for b in ("001", "002", "003", "004")] == [1.0, 3.3, 5.0, 5.0]
    assert result["key"]["own"] and result["key"]["steps"] == OWN_STEPS
    assert grading.strike(graded, 1, True)["key"]["own"]  # a strike keeps the key ...
    back = grading.set_key(graded, None)
    assert back["struck"] == [1] and back["key"]["own"] is False  # ... and the key a strike
    log = (scans.folder_of(graded) / scans.LOG).read_text(encoding="utf-8")
    assert log.count("grading-key") == 2 and "Erika Beispiel" in log


@pytest.mark.parametrize("change, code", [
    ({"pass_share": 0}, "grading_key_percent"), ({"pass_share": "x"}, "grading_key_percent"),
    ({"mean_less": 120}, "grading_key_percent"), ({"steps": {}}, "grading_key_percent"),
    ({"steps": {**OWN_STEPS, "1.3": 90}}, "grading_key_order"), ({"steps": {**OWN_STEPS, "3.7": 0}}, "grading_key_order"),
])
def test_a_key_that_makes_no_sense_is_refused(change, code):
    with pytest.raises(grading.GradingError) as refused:
        grading.Key.from_dict({"pass_share": 60, "mean_less": 20, "steps": OWN_STEPS, **change})
    assert refused.value.code == code


def test_the_key_can_be_set_before_anything_is_scanned(exam):
    from markwise.app.api import Api
    answer = Api().set_grading_key(str(exam.root), {"pass_share": 40, "mean_less": 10, "steps": OWN_STEPS})["data"]
    assert answer["participants"] == 0 and answer["key"]["own"] and grading.key_of(exam).pass_share == 40


def test_the_key_shows_in_command_line_and_workbook(graded, capsys):
    from markwise import cli
    assert cli.main(["exam", "grade", str(graded.root), "--pass-share", "50", "--mean-less", "off", "--write"]) == 0
    out = capsys.readouterr().out
    assert "50 % of the maximum 3)" in out and "own grading key" in out and "of the mean" not in out
    texts = [str(c.value) for row in load_workbook(graded.root / "Ergebnisse.xlsx")["Überblick"].iter_rows() for c in row]
    assert "eigener Notenschlüssel" in texts and "50 % der erreichbaren Punkte" in texts
    assert not any("des Durchschnitts" in x for x in texts)
    assert cli.main(["exam", "grade", str(graded.root), "--default-key"]) == 0
    assert "pass mark 2.4" in capsys.readouterr().out
