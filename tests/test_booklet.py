"""Typesetting exam booklets and reading them back, with invented questions only."""

from __future__ import annotations

import json
import re

import cv2
import numpy as np
import pymupdf
import pytest

from markwise import booklet
from markwise.app.api import Api
from markwise.exam import Exam
from markwise.importer import import_pool
from markwise.module import Module
from markwise.scan.model import TICKED
from markwise.scan.reader import read_page_image

from test_core import release_legacy, write_legacy

DPI = 150


@pytest.fixture
def exam(tmp_path):
    import_pool(write_legacy(tmp_path / "legacy"), tmp_path / "pool")
    release_legacy(tmp_path / "pool", "co-002")
    module = Module.create(tmp_path / "module", "Invented Module", "IM", pools=[tmp_path / "pool"])
    pool = module.open_pools()[0]
    task = pool.new_question("colours", "free_text", author="Examiner A")
    task.data["stem"]["de"] = "Mische zwei Farben."
    task.data["expected"]["de"] = "Gelb."
    task.data["stem"]["en"] = "Mix *two* colours with `#rgb` codes; what does [red] + $green$ give?"
    task.data["expected"]["en"] = "Yellow."
    task.data["status"] = "released"
    task.data["lines"] = 4
    task.save()
    exam = Exam.create(module, "Mock Exam", "2027-01-21", "en", "inline", author="")
    exam.examiners = ["Examiner A", "Examiner B"]
    exam.add(module, pool.root, "co-002")
    exam.add(module, pool.root, task.id, points=2)
    exam.save()
    return exam


def _pages(pdf):
    for page in pymupdf.open(pdf):
        pix = page.get_pixmap(dpi=DPI, colorspace=pymupdf.csGRAY)
        yield np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width).copy()


def _tick(img, layout, box):
    cx, cy = ((layout.origin[0] + box.x) * DPI / 25.4, (layout.origin[1] + box.y) * DPI / 25.4)
    r = box.size * 0.3 * DPI / 25.4
    cv2.line(img, (int(cx - r), int(cy - r)), (int(cx + r), int(cy + r)), 0, 3)
    cv2.line(img, (int(cx - r), int(cy + r)), (int(cx + r), int(cy - r)), 0, 3)


def _read_back(printed, scanned):
    """Tick the student number 0420 and every other box, then read each page: what comes back must be what was ticked."""
    layout_file = printed.folder / booklet.LAYOUT_FILE
    data = json.loads(layout_file.read_text(encoding="utf-8"))
    booklets = data["booklets"]
    for n, img in enumerate(_pages(scanned)):
        page = n % printed.pages_per_booklet + 1
        info = booklets[n // printed.pages_per_booklet]
        layout = booklet.page_layout(layout_file, page, info["variant"], student=not info["personal"])
        ticked = set()
        for i, box in enumerate(layout.boxes):
            wanted = (box.digit == int("0420"[box.digit_position]) if box.digit_position is not None and box.digit_position < 4
                      else box.kind != "student" and i % 2 == 0)
            if wanted:
                _tick(img, layout, box)
                ticked.add(box.id)
        result = read_page_image(img, layout, page_index=n, dpi=DPI, exams=(data["exam"],))
        assert {b.id for b in result.boxes if b.state == TICKED} == ticked
        assert result.qr == {"format": "MW3", "exam": data["exam"], "page": str(page), "bk": info["booklet"]}
        if page == 1 and not info["personal"]:
            assert result.student_number.startswith("0420")


def test_the_booklet_with_boxes_below_the_questions_reads_back(exam):
    printed = booklet.print_exam(exam, booklets=2)
    names = [p.name for p in printed.files]
    assert names == ["Exam booklet with answers.pdf", "layout.json", "Answer key.pdf"]
    assert printed.pages_per_booklet % 2 == 0
    layout = json.loads((printed.folder / booklet.LAYOUT_FILE).read_text(encoding="utf-8"))
    kinds = {b["kind"] for b in layout["variants"]["0"]["boxes"] + layout["student"]}
    assert kinds == {"student", "answer", "points"}
    assert layout["booklets"] == [{"booklet": "001", "variant": 0, "personal": False},
                                  {"booklet": "002", "variant": 0, "personal": False}]
    assert pymupdf.open(printed.folder / names[0]).page_count == 2 * printed.pages_per_booklet
    _read_back(printed, printed.folder / names[0])


def test_the_answer_sheet_reads_back_and_replaces_the_last_print(exam):
    booklet.print_exam(exam)
    exam.answers = "sheet"
    exam.save()
    printed = booklet.print_exam(exam, booklets=1)
    assert sorted(p.name for p in printed.folder.iterdir()) == [
        "Answer key.pdf", "Answer sheet.pdf", "Exam booklet.pdf", "layout.json"]
    _read_back(printed, printed.folder / "Answer sheet.pdf")
    key = "".join(page.get_text() for page in pymupdf.open(printed.folder / "Answer key.pdf"))
    assert "Yellow." in key and "Mock Exam" in key


def test_each_booklet_can_also_go_into_a_file_of_its_own(exam):
    """For a printer that staples each job: one PDF per booklet in a subfolder, named by number only (Nicolas,
    2026-12-21)."""
    exam.booklet_files = True
    exam.save()
    printed = booklet.print_exam(exam, booklets=3)
    singles = sorted(p.name for p in printed.singles.iterdir())
    assert printed.singles.name == "Single booklets" and singles == [f"Booklet 00{n}.pdf" for n in (1, 2, 3)]
    with pymupdf.open(printed.folder / "Exam booklet with answers.pdf") as whole:
        for n, name in enumerate(singles):
            with pymupdf.open(printed.singles / name) as one:
                assert one.page_count == printed.pages_per_booklet
                assert one[0].get_text() == whole[n * printed.pages_per_booklet].get_text()
    listed = booklet.printed_files(exam)
    assert listed[-1]["name"] == "Single booklets" and listed[-1]["files"] == 3

    # with an answer sheet and shuffling, each booklet has its own question booklet beside its answer sheet
    exam.answers, exam.shuffle = "sheet", "individual"
    exam.save()
    printed = booklet.print_exam(exam, booklets=2)
    assert sorted(p.name for p in printed.singles.iterdir()) == [
        "Answer sheet 001.pdf", "Answer sheet 002.pdf", "Booklet 001.pdf", "Booklet 002.pdf"]
    with (pymupdf.open(printed.folder / "Exam booklet.pdf") as whole,
          pymupdf.open(printed.singles / "Booklet 001.pdf") as first,
          pymupdf.open(printed.singles / "Booklet 002.pdf") as two):
        assert first.page_count + two.page_count == whole.page_count and first.page_count % 2 == 0
        second = " ".join(two[0].get_text().split())
    assert "Booklet 002" in second and "Booklet 001" not in second

    # unshuffled, one question booklet serves everyone; switched off, the folder goes with the next print
    exam.shuffle = "none"
    exam.save()
    printed = booklet.print_exam(exam, booklets=2)
    assert sorted(p.name for p in printed.singles.iterdir()) == ["Answer sheet 001.pdf", "Answer sheet 002.pdf"]
    exam.booklet_files = False
    exam.save()
    printed = booklet.print_exam(exam, booklets=2)
    assert printed.singles is None and not (printed.folder / "Single booklets").exists()


def test_a_held_empty_folder_of_single_booklets_does_not_stop_printing(exam, monkeypatch):
    """OneDrive or an Explorer window may hold the emptied folder; printing goes on (Nicolas, 2026-12-21)."""
    exam.booklet_files = True
    exam.save()
    booklet.print_exam(exam, booklets=2)

    def held(self):
        raise PermissionError(13, "Access is denied", str(self))
    monkeypatch.setattr(type(exam.root), "rmdir", held)
    printed = booklet.print_exam(exam, booklets=2)  # the folder stays and is filled again
    assert sorted(p.name for p in printed.singles.iterdir()) == ["Booklet 001.pdf", "Booklet 002.pdf"]
    exam.booklet_files = False
    exam.save()
    printed = booklet.print_exam(exam, booklets=2)  # switched off, the empty folder may stay where it is held
    assert (printed.folder / "Exam booklet with answers.pdf").is_file()
    assert not list((printed.folder / "Single booklets").glob("*.pdf"))


def test_nothing_printed_names_the_tool(exam):
    """The papers name the exam, never the program that printed them (Nicolas, 2026-12-21)."""
    for answers in ("inline", "sheet"):
        exam.answers = answers
        exam.save()
        printed = booklet.print_exam(exam, booklets=2)
        for path in printed.folder.glob("*.pdf"):
            with pymupdf.open(path) as pdf:  # closed, so that the next print may replace the file
                text = " ".join(page.get_text() for page in pdf) + " ".join(str(v) for v in pdf.metadata.values())
            assert "markwise" not in text.lower(), path.name
            assert b"markwise" not in path.read_bytes().lower(), path.name


def test_question_text_cannot_break_the_typesetting(tmp_path):
    text = ("A `#raw` value, *stress*, **bold**, [brackets], 5 $ or \\$x\\$, <label>, a # hash and a\nwrapped line."
            "\n\n- one\n- two")
    pdf = booklet._compile(booklet._preamble("en") + booklet.markdown(text), tmp_path, query=False).pdf
    shown = pymupdf.open(stream=pdf).load_page(0).get_text()
    for part in ("#raw", "stress", "bold", "[brackets]", "5 $ or $x$", "<label>", "a # hash and a wrapped line", "two"):
        assert part in " ".join(shown.split())


def test_formulas_are_typeset_without_internet(tmp_path):
    text = "Mit $x^2 + y^2 = r^2$ gilt\n\n$$\n\\frac{a}{b} = \\sum_{i=1}^{n} x_i\n$$"
    pdf = booklet._compile(booklet._preamble("de") + booklet.markdown(text), tmp_path, query=False).pdf
    shown = pymupdf.open(stream=pdf).load_page(0).get_text()
    assert "Mit" in shown and "gilt" in shown
    assert "x^2" not in shown and "frac" not in shown  # set as formulas, not printed as their source
    assert any(ch in shown for ch in ("\u2211", "\U0001d465"))  # the sum sign or a math italic x


def test_an_exam_with_errors_or_without_questions_does_not_print(exam):
    module = Module.around(exam.root)
    empty = Exam.create(module, "Empty", "2027-02-01", "en", author="")
    with pytest.raises(booklet.BookletError) as caught:
        booklet.print_exam(empty)
    assert caught.value.code == "booklet_empty"
    answer = Api().print_exam(str(empty.root), 1)
    assert answer["code"] == "booklet_empty"
    exam.questions[0].id = "co-404"
    exam.save()
    assert Api().print_exam(str(exam.root), 1)["code"] == "booklet_errors"


def test_the_exam_page_gets_questions_as_the_booklet_shows_them_with_the_solution(exam):
    module = Module.around(exam.root)
    pool = str(module.pool_root(exam.questions[0].pool))
    answer = Api().exam_items("en", [{"pool": pool, "id": "co-002"}, {"pool": pool, "id": exam.questions[1].id},
                                     {"pool": pool, "id": "co-404"}])["data"]
    choice, task, gone = answer["items"]
    assert choice["type"] == "multiple" and all(set(o) == {"id", "text", "correct"} for o in choice["options"])
    assert any(o["correct"] for o in choice["options"]) and not all(o["correct"] for o in choice["options"])
    assert task["type"] == "free_text" and task["lines"] == 4 and task["stem"].startswith("Mix") and "expected" in task
    assert gone == {"pool": pool, "id": "co-404", "missing": True}
    assert answer["words"]["question"] == "Question" and answer["words"]["multiple"].startswith("One or more")
    assert answer["words"]["expected"] == "Expected answer"


def test_sections_head_their_questions_in_the_booklet_and_the_key(exam):
    from markwise.exam import ExamSection
    exam.set_flat([ExamSection("s1", "Part A", "Tick the boxes."), exam.questions[0],
                   ExamSection("s2", "Part B"), exam.questions[1], ExamSection("s3", "Empty part")])
    exam.answers = "sheet"
    exam.save()
    printed = booklet.print_exam(exam)
    text = " ".join(" ".join(p.get_text() for name in ("Exam booklet.pdf", "Answer key.pdf")
                             for p in pymupdf.open(printed.folder / name)).split())
    assert text.count("Part A") >= 3 and "Tick the boxes." in text  # cover, booklet, key
    pages = " ".join(" ".join(p.get_text() for p in pymupdf.open(printed.folder / "Exam booklet.pdf")[1:]).split())
    # the number stands bold left of the question text, without "Question"
    assert pages.index("Part A") < pages.index("1 What colour is the sky?") < pages.index("Part B") < pages.index("2 Mix")
    assert "Empty part" not in text
    assert "Part B 2 points" in text  # the cover lists the parts with their points
    # left out on the cover, the parts still head their questions inside the booklet
    exam.hide_parts = True
    exam.save()
    assert Exam.open(exam.root).hide_parts
    printed = booklet.print_exam(exam)
    pdf = pymupdf.open(printed.folder / "Exam booklet.pdf")
    cover = " ".join(pdf[0].get_text().split())
    assert "Part B" not in cover and "Total points" in cover
    assert "Part B" in " ".join(" ".join(p.get_text() for p in pdf[1:]).split())


def test_an_english_exam_prints_the_english_name_of_the_module(exam):
    module = Module.around(exam.root)
    assert [f.code for f in exam.check(module)].count("exam_module_name_en") == 1
    printed = booklet.print_exam(exam)
    cover = " ".join(pymupdf.open(printed.folder / "Exam booklet with answers.pdf")[0].get_text().split())
    assert "Invented Module" in cover  # without an English name, the module's own name stands there
    module.rename("Erfundenes Modul", "EM", "Invented Module in English")
    module.save()
    module = Module.around(exam.root)
    assert module.name_en == "Invented Module in English"
    assert "exam_module_name_en" not in [f.code for f in exam.check(module)]
    printed = booklet.print_exam(exam)
    for name in ("Exam booklet with answers.pdf", "Answer key.pdf"):
        first = " ".join(pymupdf.open(printed.folder / name)[0].get_text().split())
        assert "Invented Module in English" in first and "Erfundenes Modul" not in first
    # a German exam of the same module keeps the German name and needs no English one
    german = Exam.create(module, "Probeklausur", "2027-02-01", "de", author="")
    assert module.display_name(german.language) == "Erfundenes Modul"
    assert "exam_module_name_en" not in [f.code for f in german.check(module)]


def test_the_date_is_printed_as_people_write_it_in_the_exams_language(exam):
    assert booklet.format_date("2027-01-21", "de") == "21.01.2027"
    assert booklet.format_date("2027-01-21", "en") == "January 21, 2027"
    assert booklet.format_date("", "de") == ""
    for lang, wanted in (("en", "January 21, 2027"), ("de", "21.01.2027")):
        exam.language = lang
        exam.save()
        printed = booklet.print_exam(exam)
        texts = {path.name: " ".join(" ".join(p.get_text() for p in pymupdf.open(path)).split())
                 for path in printed.files if path.suffix == ".pdf"}
        assert len(texts) == 2  # the booklet with its boxes and the answer key, both with the date
        for name, text in texts.items():
            assert wanted in text and "2027-01-21" not in text, name


@pytest.fixture
def shuffled(tmp_path):
    from markwise import participants
    from test_draw import make_pool, question
    make_pool(tmp_path / "pool", [question(f"al-{n:03d}", "alpha") for n in range(1, 7)])
    module = Module.create(tmp_path / "module", "Invented Module", "IM", pools=[tmp_path / "pool"])
    exam = Exam.create(module, "Shuffled", "2027-01-21", "de", "inline", author="")
    for n in range(1, 7):
        exam.add(module, tmp_path / "pool", f"al-{n:03d}")
    exam.shuffle, exam.seed, exam.spares = "groups", 7, 1
    exam.save()
    export = tmp_path / "export.csv"
    export.write_text("Matrikelnummer;Name;Vorname\n1000003;Zett;Ida\n1000001;Ahrens;Bo\n1000002;Meyer;Cem\n",
                      encoding="utf-8")
    participants.import_file(exam, export)
    return exam


def test_shuffled_personalised_booklets_read_back_with_their_own_order(shuffled):
    printed = booklet.print_exam(shuffled)
    layout = json.loads((printed.folder / booklet.LAYOUT_FILE).read_text(encoding="utf-8"))
    # three participants in the order of their names, then one spare; groups A to D
    assert [(b["booklet"], b["variant"], b["personal"]) for b in layout["booklets"]] == [
        ("001", 1, True), ("002", 2, True), ("003", 3, True), ("004", 4, False)]
    orders = {v: [q["id"] for q in data["questions"]] for v, data in layout["variants"].items()}
    assert len({tuple(o) for o in orders.values()}) > 1 and all(sorted(o) == sorted(orders["1"]) for o in orders.values())
    assert "Zett" not in json.dumps(layout)  # names stay in the participant list
    pdf = pymupdf.open(printed.folder / "Klausurheft mit Antworten.pdf")
    first_pages = [" ".join(pdf[n * printed.pages_per_booklet].get_text().split()) for n in range(4)]
    assert "Bo Ahrens" in first_pages[0] and "1000001" in first_pages[0] and "Gruppe A" in first_pages[0]
    assert "Ida Zett" in first_pages[2] and "Gruppe D" in first_pages[3] and "Matrikelnummer" in first_pages[3]
    _read_back(printed, printed.folder / "Klausurheft mit Antworten.pdf")
    key = " ".join(" ".join(p.get_text() for p in pymupdf.open(printed.folder / "Lösungsschlüssel.pdf")).split())
    assert "Richtige Antworten je Gruppe" in key and "Gruppe D" in key
    # each group's key letters are where that group shows the correct option (always option a in the pool)
    for v, data in layout["variants"].items():
        shown = [next(letter for letter, oid in q["options"].items() if oid == "a") for q in data["questions"]]
        row = " ".join(f"{n} {letter}" for n, letter in enumerate(shown, 1))
        assert row in key


def test_with_an_answer_sheet_each_shuffled_booklet_gets_its_question_booklet(shuffled):
    shuffled.answers, shuffled.shuffle = "sheet", "individual"
    shuffled.save()
    printed = booklet.print_exam(shuffled)
    booklets = pymupdf.open(printed.folder / "Klausurheft.pdf")
    footers = " ".join(" ".join(p.get_text().split()) for p in booklets)
    assert all(f"Heft {n:03d}" in footers for n in range(1, 5))
    starts = [i for i, p in enumerate(booklets) if "Shuffled" in p.get_text() and "Datum" in p.get_text()]
    assert len(starts) == 4 and all(i % 2 == 0 for i in starts)  # each booklet starts on a right-hand page
    _read_back(printed, printed.folder / "Antwortbogen.pdf")


def test_a_long_answer_area_runs_on_to_the_next_page(exam):
    """Forty lines do not fit on one page; they used to run off its foot, now they continue on the next one."""
    module = Module.around(exam.root)
    pool = module.open_pools()[0]
    task = pool.find(exam.questions[1].id)
    task.data["lines"] = 40
    task.save()
    bottom = (297 - booklet.SCAN_BOTTOM) * 72 / 25.4
    with pymupdf.open(stream=booklet.preview_exam(exam), filetype="pdf") as doc:
        lines = [(page.number, d["rect"]) for page in doc for d in page.get_drawings()
                 if d["rect"].width > 300 and d["rect"].height < 2]
    assert len(lines) >= 40 and len({n for n, _ in lines}) == 2 and all(r.y1 <= bottom + 1 for _, r in lines)


def test_the_letters_beside_the_options_can_be_left_out_where_nothing_needs_them(exam):
    assert exam.letters
    exam.hide_letters = True
    exam.save()
    exam = Exam.open(exam.root)
    assert exam.hide_letters and not exam.letters
    exam.shuffle = "options"
    assert exam.letters  # the answer key names the options of each booklet by their letters
    exam.shuffle, exam.answers = "none", "sheet"
    assert exam.letters  # the boxes of an answer sheet stand under the letters
    exam.answers = "inline"
    item = booklet.items_of(exam, Module.around(exam.root))[0]
    words, names = booklet.exam_words("en", [item]), {path: "figure" for path in item.figures}
    with_letters = booklet._question(item, {**words, "letters": True}, names, True, False)
    without = booklet._question(item, {**words, "letters": False}, names, True, False)
    assert 'luma(45%), "a"' in with_letters and 'luma(45%)' not in without and "letter: 0mm" in without
    printed = booklet.print_exam(exam, booklets=1)
    _read_back(printed, printed.folder / printed.files[0].name)


def test_the_cover_says_how_the_kinds_of_question_in_the_exam_are_scored(exam):
    def cover():
        with pymupdf.open(stream=booklet.preview_exam(exam), filetype="pdf") as doc:
            return " ".join(doc[0].get_text().split())

    words = booklet.WORDS["en"]
    kind = booklet.items_of(exam, Module.around(exam.root))[0].type
    text = cover()
    assert words["scoring_how"] in text and words["score_free_text"] in text and "Labelling" not in text
    if kind == "multiple":
        assert words["score_multiple_all"] in text and "Single choice" not in text
        exam.scoring = "partial"
        assert words["score_multiple_partial"] in cover()
    else:
        assert words["score_single"] in text and "Multiple choice" not in text


def test_an_anonymous_cover_asks_for_the_name_in_block_letters_last_name_first(exam):
    """So that the examiners can read the name and a machine could too (Nicolas, 2026-12-21)."""
    with pymupdf.open(stream=booklet.preview_exam(exam), filetype="pdf") as doc:
        page = doc[0]
        note = page.search_for(booklet.WORDS["en"]["name_note"])
        line = page.search_for("Name:")
    # right below the name line; by the lower edges, since the height of the boxes depends on the font installed
        assert note and line and 3 < note[0].y1 - line[0].y1 < 30


def test_an_answer_area_never_runs_on_with_fewer_than_two_lines(tmp_path):
    """Where the lines of a free-text answer run on to the next page, at least two of them go there with the
    examiners' strip, never the strip alone or a single line (Nicolas, 2026-12-16)."""
    import_pool(write_legacy(tmp_path / "legacy"), tmp_path / "pool")
    module = Module.create(tmp_path / "module", "Invented Module", "IM", pools=[tmp_path / "pool"])
    pool = module.open_pools()[0]
    exam = Exam.create(module, "Mock Exam", "2027-01-21", "en", "inline", author="")
    # stems and line counts of different lengths, so that page breaks fall at many places in the answer areas
    for n in range(40):
        task = pool.new_question("colours", "free_text", author="Examiner A")
        for lang in ("de", "en"):
            task.data["stem"][lang] = "Explain the mixing of colours. " * (1 + n % 5)
            task.data["expected"][lang] = "Yellow."
        task.data["status"] = "released"
        task.data["lines"] = 1 + (n * 5) % 9
        task.save()
        exam.add(module, pool.root, task.id, points=1)
    exam.save()
    _check_answer_areas(booklet.print_exam(exam).folder / "Exam booklet with answers.pdf")
    exam.answers = "sheet"  # the answer sheet sets the same answer areas under "Question 1", "Question 2" …
    exam.save()
    _check_answer_areas(booklet.print_exam(exam).folder / "Answer sheet.pdf")


def _check_answer_areas(pdf):
    for page in list(pymupdf.open(pdf))[1:]:
        words = page.get_text("blocks")
        strips = [b for b in words if "Examiners only" in b[4]]
        lines = [d["rect"] for d in page.get_drawings()
                 if d["rect"].height < 1.5 and d["rect"].width > 300]  # the answer lines, drawn as wide rules
        for strip in strips:
            # the point values 0, 1, ½ stand in the strip, above its label: the strip begins at them
            values = [b for b in words if re.fullmatch(r"[\d½\s]+", b[4]) and abs(b[3] - strip[3]) < 20]
            top = min([strip[1]] + [b[1] for b in values])
            above = [b for b in words if b[3] <= top and b not in values]
            nearest = max(above, key=lambda b: b[3])
            # lines between the text nearest above the strip and the strip itself, on this page
            own = [r for r in lines if nearest[3] < r.y0 < top]
            if own:  # the strip stands clearly apart from the last line above it (Nicolas, 2026-12-16)
                assert top - max(r.y0 for r in own) > 10, f"page {page.number + 1}: the strip touches the last line"
            if "Page" in nearest[4] or "Booklet" in nearest[4] or "Sheet" in nearest[4]:  # begun on an earlier page
                assert len(own) >= 2, f"page {page.number + 1}: {len(own)} line(s) ran on with the strip"
