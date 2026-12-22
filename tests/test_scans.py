"""Reading scanned booklets back into an exam, with invented exams and machine-made ticks only."""

from __future__ import annotations

import json

import cv2
import numpy as np
import pymupdf
import pytest

from markwise import booklet, scans
from markwise.exam import Exam
from markwise.module import Module

from test_booklet import exam, shuffled  # noqa: F401 (fixtures)

DPI = 200


def _pages(pdf):
    for page in pymupdf.open(pdf):
        pix = page.get_pixmap(dpi=DPI, colorspace=pymupdf.csGRAY)
        yield np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width).copy()


def _centre(layout, box):
    return (layout.origin[0] + box.x) * DPI / 25.4, (layout.origin[1] + box.y) * DPI / 25.4


def tick(img, layout, box):
    cx, cy = _centre(layout, box)
    r = box.size * 0.3 * DPI / 25.4
    cv2.line(img, (int(cx - r), int(cy - r)), (int(cx + r), int(cy + r)), 0, 4)
    cv2.line(img, (int(cx - r), int(cy + r)), (int(cx + r), int(cy - r)), 0, 4)


def blacken(img, layout, box):
    cx, cy = _centre(layout, box)
    r = box.size * 0.45 * DPI / 25.4
    cv2.rectangle(img, (int(cx - r), int(cy - r)), (int(cx + r), int(cy + r)), 0, -1)


def write_pdf(images, path):
    doc = pymupdf.open()
    for img in images:
        page = doc.new_page(width=595.28, height=841.89)
        page.insert_image(page.rect, stream=cv2.imencode(".png", img)[1].tobytes())
    doc.save(path)
    return path


def filled_in(exam: Exam, mark, booklets: int = 2):
    """The printed booklets as page images, with `mark(img, layout, box, info, page)` applied to every box."""
    printed = booklet.print_exam(exam, booklets=booklets)
    lf = printed.folder / booklet.LAYOUT_FILE
    data = json.loads(lf.read_text(encoding="utf-8"))
    pdf = next(p for p in printed.files if p.name in ("Exam booklet with answers.pdf", "Klausurheft mit Antworten.pdf"))
    images = []
    for n, img in enumerate(_pages(pdf)):
        page = n % printed.pages_per_booklet + 1
        info = data["booklets"][n // printed.pages_per_booklet]
        layout = booklet.page_layout(lf, page, info["variant"], student=not info["personal"])
        for box in layout.boxes:
            mark(img, layout, box, info, page)
        images.append(img)
    return images, data


def a_everywhere(img, layout, box, info, page):
    """Option a of every question, student number 1234567, one point for every free-text answer."""
    if box.kind == "answer" and box.option == "a":
        tick(img, layout, box)
    elif box.kind == "student" and box.digit == box.digit_position + 1:
        tick(img, layout, box)
    elif box.kind == "points" and box.option == "1":
        tick(img, layout, box)


def test_booklets_come_back_by_the_options_of_the_exam_whatever_the_shuffled_letters(shuffled, tmp_path):
    images, layout = filled_in(shuffled, a_everywhere)
    result = scans.read_scan(shuffled, write_pdf(images, tmp_path / "scan.pdf"))
    assert result["problems"] == []
    # the spare booklet's number is not on the list: a person confirms it
    assert [(c["key"], c["reason"], c["reading"]) for c in result["cases"]] == [("004/student", "not_listed", "1234567")]
    result = scans.decide(shuffled, "004/student", "1234567")
    assert result["open"] == 0
    assert (scans.folder_of(shuffled) / "scan.pdf").exists()  # the scan is kept in the exam
    places = {(q.pool, q.id): n for n, q in enumerate(shuffled.questions, 1)}
    booklets = {b["booklet"]: b for b in result["booklets"]}
    assert set(booklets) == {b["booklet"] for b in layout["booklets"]}
    for info in layout["booklets"]:
        got = booklets[info["booklet"]]
        for q in layout["variants"][str(info["variant"])]["questions"]:
            assert got["answers"][places[(q["pool"], q["id"])]] == [q["options"]["a"]]
        if info["personal"]:
            assert got["name"] and got["student_number"].startswith("100000")  # from the participant list
        else:
            assert got["student_number"] == "1234567"  # read from the grid of the spare booklet
    # Groups shuffle the options: the same letter stands for different options in different groups.
    chosen = {tuple(sorted(b["answers"][1])) for b in result["booklets"]}
    assert len(chosen) > 1


def test_a_doubtful_box_waits_for_a_decision_which_is_logged(shuffled, tmp_path):
    def mark(img, layout, box, info, page):
        if info["booklet"] == "001" and box.kind == "answer" and box.question == 2 and box.option == "b":
            blacken(img, layout, box)  # a correction, or a very heavy tick: a person decides
        else:
            a_everywhere(img, layout, box, info, page)

    images, layout = filled_in(shuffled, mark)
    result = scans.read_scan(shuffled, write_pdf(images, tmp_path / "scan.pdf"))
    assert result["open"] == 2  # and the spare's number, which is not on the list
    case = result["cases"][0]
    assert (case["key"], case["kind"], case["reason"]) == ("001/q2b", "box", "filled")
    assert (scans.folder_of(shuffled) / case["crop"]).exists()
    one = next(b for b in result["booklets"] if b["booklet"] == "001")
    assert one["open"] == 1 and len(one["answers"][case["exam_question"]]) == 1  # only a, b is not counted yet

    result = scans.decide(shuffled, "001/q2b", "ticked", by="Erika Beispiel")
    one = next(b for b in result["booklets"] if b["booklet"] == "001")
    assert result["open"] == 1 and len(one["answers"][case["exam_question"]]) == 2
    assert result["cases"][0]["decided"]["by"] == "Erika Beispiel"
    log = (scans.folder_of(shuffled) / scans.LOG).read_text(encoding="utf-8").splitlines()
    assert json.loads(log[-1])["decision"] == {"state": "ticked"}

    with pytest.raises(scans.ScanError):
        scans.decide(shuffled, "001/q2b", "maybe")
    with pytest.raises(scans.ScanError):
        scans.decide(shuffled, "001/q9z", "ticked")


def test_missing_twice_scanned_and_unknown_pages_are_listed(shuffled, tmp_path):
    images, layout = filled_in(shuffled, a_everywhere)
    result = scans.read_scan(shuffled, write_pdf(images[:-1], tmp_path / "first.pdf"))
    assert [p["code"] for p in result["problems"]] == ["booklet_incomplete"]
    blank = np.full_like(images[0], 255)
    result = scans.read_scan(shuffled, write_pdf([images[-1], images[0], blank], tmp_path / "second.pdf"))
    codes = sorted(p["code"] for p in result["problems"])
    assert codes == ["page_twice", "page_unassigned"]
    with pytest.raises(scans.ScanError) as refused:
        scans.read_scan(shuffled, tmp_path / "second.pdf")  # the same file once more
    assert refused.value.code == "scan_known"
    result = scans.remove_scan(shuffled, "second.pdf")
    assert [p["code"] for p in result["problems"]] == ["booklet_incomplete"]


def test_anonymous_booklets_with_a_list_get_their_names_by_the_student_number(shuffled, tmp_path):
    shuffled.anonymous = True
    shuffled.save()
    numbers = {"001": "1000002", "002": "1000009", "003": "1000002"}  # 002 is not listed, 003 repeats 001

    def mark(img, layout, box, info, page):
        number = numbers[info["booklet"]]
        if box.kind == "student" and box.digit == int(number[box.digit_position]):
            tick(img, layout, box)

    images, layout = filled_in(shuffled, mark, booklets=3)
    assert [b["personal"] for b in layout["booklets"]] == [False, False, False]  # no names, despite the list
    result = scans.read_scan(shuffled, write_pdf(images, tmp_path / "scan.pdf"))
    assert {c["key"]: (c["reason"], c["reading"]) for c in result["cases"]} == {
        "001/student": ("twice", "1000002"), "002/student": ("not_listed", "1000009"),
        "003/student": ("twice", "1000002")}
    for key, number in (("001/student", "1000002"), ("002/student", "1000003"), ("003/student", "1000001")):
        result = scans.decide(shuffled, key, number)
    assert result["open"] == 0
    assert {b["booklet"]: b["name"] for b in result["booklets"]} == {"001": "Cem Meyer", "002": "Ida Zett",
                                                                      "003": "Bo Ahrens"}


def test_a_shorter_student_number_leaves_columns_empty(exam, tmp_path):
    def mark(img, layout, box, info, page):
        if box.kind == "student":
            number = {"001": "654321", "002": "12"}.get(info["booklet"], "1234567")
            if box.digit_position < len(number) and box.digit == int(number[box.digit_position]):
                tick(img, layout, box)

    images, _ = filled_in(exam, mark)
    scans.read_scan(exam, write_pdf(images, tmp_path / "scan.pdf"))
    result = scans.summary(exam)
    got = {b["booklet"]: b["student_number"] for b in result["booklets"]}
    assert got["001"] == "654321"  # six digits from the left, the last column empty
    assert got["002"] is None and [c["reading"] for c in result["cases"] if c["kind"] == "student"] == ["12?"]


def test_an_unclear_student_number_and_point_strip_are_cases(exam, tmp_path):
    def mark(img, layout, box, info, page):
        if box.kind == "student" and box.digit_position == 2:
            return  # the third digit left out
        if box.kind == "points":
            return  # the free-text answer not marked yet
        a_everywhere(img, layout, box, info, page)

    images, _ = filled_in(exam, mark)
    result = scans.read_scan(exam, write_pdf(images, tmp_path / "scan.pdf"))
    kinds = sorted((c["booklet"], c["kind"]) for c in result["cases"])
    assert kinds == [("001", "points"), ("001", "student"), ("002", "points"), ("002", "student")]
    student = next(c for c in result["cases"] if c["kind"] == "student" and c["booklet"] == "001")
    assert student["reading"] == "12?4567" and (scans.folder_of(exam) / student["crop"]).exists()
    scans.decide(exam, "001/student", "1234567")
    result = scans.decide(exam, "001/points:2", "1,5")
    one = next(b for b in result["booklets"] if b["booklet"] == "001")
    assert one["student_number"] == "1234567" and one["points"][2] == 1.5
    with pytest.raises(scans.ScanError):
        scans.decide(exam, "002/points:2", "0.3")


def test_reading_needs_a_print(exam, tmp_path):
    fresh = Exam.create(Module.around(exam.root), "Unprinted", "2027-03-01", "en", "inline", author="")
    with pytest.raises(scans.ScanError) as refused:
        scans.read_scan(fresh, write_pdf([np.full((100, 100), 255, np.uint8)], tmp_path / "x.pdf"))
    assert refused.value.code == "scan_not_printed"


def test_the_command_line_reads_lists_and_decides(exam, tmp_path, capsys):
    from markwise import cli

    def mark(img, layout, box, info, page):
        if box.kind != "points":
            a_everywhere(img, layout, box, info, page)

    images, _ = filled_in(exam, mark)
    scan = write_pdf(images, tmp_path / "scan.pdf")
    assert cli.main(["exam", "scan", str(exam.root), str(scan)]) == 0
    assert "2 doubtful cases open" in capsys.readouterr().out
    assert cli.main(["exam", "cases", str(exam.root), "--json"]) == 0
    keys = [c["key"] for c in json.loads(capsys.readouterr().out)]
    assert keys == ["001/points:2", "002/points:2"]
    assert cli.main(["exam", "decide", str(exam.root), "001/points:2"]) != 0  # no value
    assert cli.main(["exam", "decide", str(exam.root), "001/points:2", "2", "--by", "Erika Beispiel"]) == 0
    assert "1 doubtful cases open" in capsys.readouterr().out
    assert cli.main(["exam", "decide", str(exam.root), "001/points:2", "--undo"]) == 0
    capsys.readouterr()
    assert cli.main(["exam", "scan", str(exam.root), "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["open"] == 2


def test_the_interface_reads_decides_and_shows_only_crops_of_the_exam(shuffled, tmp_path):
    from markwise.app.api import Api

    def mark(img, layout, box, info, page):
        if info["booklet"] == "002" and box.kind == "answer" and box.question == 1 and box.option == "c":
            blacken(img, layout, box)
        else:
            a_everywhere(img, layout, box, info, page)

    images, _ = filled_in(shuffled, mark)
    api = Api()
    result = api.read_scans(str(shuffled.root), [str(write_pdf(images, tmp_path / "scan.pdf"))])["data"]
    assert result["open"] == 2 and api.scan_progress()["data"] is None
    case = result["cases"][0]
    assert api.scan_crop(str(shuffled.root), case["crop"])["data"].startswith("data:image/png;base64,")
    assert api.scan_crop(str(shuffled.root), "readings.json")["code"] == "file_missing"
    assert api.scan_crop(str(shuffled.root), "../exam.toml")["code"] == "file_missing"
    assert api.decide_case(str(shuffled.root), case["key"], "empty")["data"]["open"] == 1
    assert api.read_scans(str(shuffled.root), [str(tmp_path / "scan.pdf")])["code"] == "scan_known"


def test_short_options_stand_in_two_columns_and_are_read_there(tmp_path):
    """Options that fit on half a line are printed in two columns, a b / c d, to save room; long ones stay one below
    the other. The scan finds the boxes where they were printed, in either column."""
    from test_draw import make_pool, question
    long = {letter: {"de": f"Eine ausführlich formulierte Antwort {letter}, die eine halbe Zeile sprengt",
                     "en": f"An answer {letter} phrased at such length that it does not fit half a line"}
            for letter in "abcd"}
    wide = question("al-002", "alpha")
    for option in wide["options"]:
        option["text"] = long[option["id"]]
    make_pool(tmp_path / "pool", [question("al-001", "alpha"), wide])
    module = Module.create(tmp_path / "module", "Invented Module", "IM", pools=[tmp_path / "pool"])
    exam = Exam.create(module, "Columns", "2027-01-21", "de", "inline", author="")
    exam.add(module, tmp_path / "pool", "al-001")
    exam.add(module, tmp_path / "pool", "al-002")
    exam.save()

    def d_everywhere(img, layout, box, info, page):
        if box.kind == "answer" and box.option == "d":
            tick(img, layout, box)
        elif box.kind == "student" and box.digit == box.digit_position + 1:
            tick(img, layout, box)

    images, layout = filled_in(exam, d_everywhere, booklets=1)
    boxes = layout["variants"]["0"]["boxes"]
    columns = {q: len({round(b["x"]) for b in boxes if b["question"] == q}) for q in (1, 2)}
    rows = {q: len({round(b["y"]) for b in boxes if b["question"] == q}) for q in (1, 2)}
    assert columns == {1: 2, 2: 1} and rows == {1: 2, 2: 4}
    result = scans.read_scan(exam, write_pdf(images, tmp_path / "scan.pdf"))
    assert result["problems"] == [] and result["booklets"][0]["answers"] == {1: ["d"], 2: ["d"]}


def _crop_size(exam, crop):
    image = cv2.imread(str(scans.folder_of(exam) / crop), cv2.IMREAD_GRAYSCALE)
    return image.shape[1] / scans.CANVAS_PX_PER_MM, image.shape[0] / scans.CANVAS_PX_PER_MM  # mm


def test_an_unmarked_answer_shows_its_whole_answer_area(exam, tmp_path):
    """Nicolas, 2026-12-21: to mark a free-text answer on the screen, the case shows the written answer, not
    only the strip; four lines of 8 mm and the strip, as wide as the text of the page."""
    def mark(img, layout, box, info, page):
        if box.kind != "points":
            a_everywhere(img, layout, box, info, page)

    images, data = filled_in(exam, mark, booklets=1)
    assert all(q.get("lines") == 4 for q in data["variants"]["0"]["questions"] if q["id"] != "co-002")
    result = scans.read_scan(exam, write_pdf(images, tmp_path / "scan.pdf"))
    case = next(c for c in result["cases"] if c["kind"] == "points")
    width, height = _crop_size(exam, case["crop"])
    assert width > 160 and 4 * 8 + 10 < height < 4 * 8 + 30
    assert case["crop_before"] is None


def test_an_answer_begun_on_the_page_before_shows_its_first_lines_too(exam, tmp_path):
    module = Module.around(exam.root)
    task = module.open_pools()[0].find(exam.questions[1].id)
    task.data["lines"] = 40
    task.save()

    def mark(img, layout, box, info, page):
        if box.kind != "points":
            a_everywhere(img, layout, box, info, page)

    images, _ = filled_in(exam, mark, booklets=1)
    result = scans.read_scan(exam, write_pdf(images, tmp_path / "scan.pdf"))
    case = next(c for c in result["cases"] if c["kind"] == "points")
    assert case["crop_before"] and case["crop_before"] != case["crop"]
    _, before = _crop_size(exam, case["crop_before"])
    _, after = _crop_size(exam, case["crop"])
    assert before > 2 * 8 and after > 2 * 8 and before + after > 40 * 8  # all forty lines, on two pages


def test_a_missing_student_number_shows_the_name_line_too(exam, tmp_path):
    """Nicolas, 2026-12-21: when the grid is empty or unclear, the written name tells whose booklet it is."""
    def mark(img, layout, box, info, page):
        if box.kind != "student":
            a_everywhere(img, layout, box, info, page)

    images, _ = filled_in(exam, mark, booklets=1)
    # an invented name on the name line of the cover, right of the grid
    cv2.putText(images[0], "Erika Beispiel", (int(100 * DPI / 25.4), int(34 * DPI / 25.4)),
                cv2.FONT_HERSHEY_SIMPLEX, 1.2, 0, 3)
    result = scans.read_scan(exam, write_pdf(images, tmp_path / "scan.pdf"))
    case = next(c for c in result["cases"] if c["kind"] == "student")
    assert case["reading"] in ("", None)
    width, _ = _crop_size(exam, case["crop"])
    grid = (booklet.PARAMS.student_digits - 1) * booklet.PARAMS.student_col_pitch + booklet.PARAMS.box_size
    assert width > grid + 80  # the grid and, right of it, the name line to its end


def test_a_strip_with_only_the_half_point_is_a_case_with_its_crop_and_question(exam, tmp_path):
    """Only "½" ticked is not a clear mark, and the case shows the answer and the question to mark it by."""
    def mark(img, layout, box, info, page):
        if box.kind == "points":
            if box.option == "h":
                tick(img, layout, box)
        else:
            a_everywhere(img, layout, box, info, page)

    images, _ = filled_in(exam, mark, booklets=1)
    result = scans.read_scan(exam, write_pdf(images, tmp_path / "scan.pdf"))
    case = next(c for c in result["cases"] if c["kind"] == "points")
    assert case["crop"] and (scans.folder_of(exam) / case["crop"]).exists()
    asked = result["questions"][case["exam_question"]]
    assert asked["type"] == "free_text" and asked["stem"].startswith("Mix") and asked["expected"] == "Yellow."


def test_a_booklet_can_be_looked_through_with_what_was_read_on_its_pages(shuffled, tmp_path):
    """Each page kept upright as read, its boxes placed on it, and a clear box a person corrects there counts as
    a decision (Nicolas, 2026-12-21)."""
    def mark(img, layout, box, info, page):
        if info["booklet"] == "002" and box.kind == "answer" and box.question == 3:
            return  # no box ticked at all in question 3 of booklet 002
        a_everywhere(img, layout, box, info, page)

    images, _ = filled_in(shuffled, mark)
    scans.read_scan(shuffled, write_pdf(images, tmp_path / "scan.pdf"))
    view = scans.booklet_view(shuffled, "001")
    assert all(not p["missing"] and p["width"] > 190 and p["height"] > 270 for p in view["pages"])
    first = next(p for p in view["pages"] if any(b["kind"] == "answer" for b in p["boxes"]))
    ticked = [b for b in first["boxes"] if b["kind"] == "answer" and b["state"] == "ticked"]
    assert ticked and all(b["option"] == "a" and 0 < b["x"] < first["width"] for b in ticked)
    image = scans.page_view(shuffled, "001", first["page"])
    assert image.is_file() and cv2.imread(str(image)).shape[1] == pytest.approx(first["width"] * scans.VIEW_PX_PER_MM, abs=2)

    # a page read before the images were kept is read again from its PDF
    image.unlink()
    assert scans.page_view(shuffled, "001", first["page"]).is_file()

    # a choice question with nothing ticked
    two = scans.booklet_view(shuffled, "002")
    assert [u["question"] for u in two["unanswered"]] == [3]
    assert any(b["unanswered"] for p in two["pages"] for b in p["boxes"])

    # correcting a box that was read clearly as empty: a case of its own, already decided, and it counts
    box = next(b for b in first["boxes"] if b["kind"] == "answer" and b["state"] == "empty")
    result = scans.decide(shuffled, f"001/{box['id']}", "ticked", by="Erika Beispiel")
    case = next(c for c in result["cases"] if c["key"] == f"001/{box['id']}")
    assert case["category"] == "checked" and case["decided"]["state"] == "ticked"
    one = next(b for b in result["booklets"] if b["booklet"] == "001")
    assert len(one["answers"][box["exam_question"]]) == 2
    again = next(b for p in scans.booklet_view(shuffled, "001")["pages"] for b in p["boxes"] if b["id"] == box["id"])
    assert (again["read"], again["state"], again["category"]) == ("empty", "ticked", "checked")
    result = scans.decide(shuffled, f"001/{box['id']}", None)
    assert all(c["key"] != f"001/{box['id']}" for c in result["cases"])
    with pytest.raises(scans.ScanError):
        scans.decide(shuffled, "001/q99z", "ticked")


def test_cases_say_whose_mark_they_are_about(exam, tmp_path):
    def mark(img, layout, box, info, page):
        if box.kind == "points":
            return  # the examiner has not marked the free-text answer
        a_everywhere(img, layout, box, info, page)

    images, _ = filled_in(exam, mark)
    result = scans.read_scan(exam, write_pdf(images, tmp_path / "scan.pdf"))
    assert {c["category"] for c in result["cases"] if c["kind"] == "points"} == {"examiner_missing"}


def test_a_file_of_another_exam_is_one_note_and_can_be_removed(shuffled, tmp_path):
    """192 pages of another exam made 192 notes (Nicolas, 2026-12-22)."""
    images, _ = filled_in(shuffled, a_everywhere)
    scans.read_scan(shuffled, write_pdf(images, tmp_path / "own.pdf"))
    blank = np.full_like(images[0], 255)
    scans.read_scan(shuffled, write_pdf([*images[:3], blank], tmp_path / "wrong.pdf"))
    path = scans.folder_of(shuffled) / scans.READINGS
    data = json.loads(path.read_text(encoding="utf-8"))

    def foreign(file, indexes):
        for p in data["pages"]:
            if p["source"] == file and p["index"] in indexes:
                p["exam"] = "#ffff"
        path.write_text(json.dumps(data), encoding="utf-8")

    foreign("wrong.pdf", {0, 1, 2})  # the blank page has no code and goes with its file
    result = scans.summary(shuffled)
    assert result["problems"] == [{"code": "file_other_exam", "file": "wrong.pdf", "exams": ["#ffff"],
                                   "pages": [1, 2, 3, 4]}]
    assert all(not b["missing_pages"] for b in result["booklets"])
    assert scans.remove_scan(shuffled, "wrong.pdf")["problems"] == []
    assert (scans.folder_of(shuffled) / "wrong.pdf").exists()

    data = json.loads(path.read_text(encoding="utf-8"))
    foreign("own.pdf", {0})  # a single stray page in the exam's own file: named, the file stays
    notes = scans.summary(shuffled)["problems"]
    assert notes[0] == {"code": "pages_other_exam", "file": "own.pdf", "exams": ["#ffff"], "pages": [1]}
    assert [n["code"] for n in notes[1:]] == ["booklet_incomplete"]
