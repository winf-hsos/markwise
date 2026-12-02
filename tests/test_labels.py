"""Labelling questions: a figure with markers, a term written for each, marked per marker by the examiner. Invented
questions, figures and ticks only."""

from __future__ import annotations

import cv2
import numpy as np
import pymupdf
import pytest

from markwise import booklet, editing, grading, scans
from markwise.checks import check_question
from markwise.exam import Exam
from markwise.importer import import_pool
from markwise.module import Module
from markwise.question import insert_field

from test_core import release_legacy, write_legacy
from test_scans import a_everywhere, filled_in, tick, write_pdf


def _figure(pool, name="shapes"):
    img = np.full((240, 480, 3), 255, np.uint8)
    cv2.circle(img, (100, 130), 60, (60, 60, 60), 3)
    cv2.rectangle(img, (200, 70), (320, 190), (60, 60, 60), 3)
    pool.images_dir.mkdir(exist_ok=True)
    cv2.imwrite(str(pool.images_dir / f"{name}.png"), img)
    return name


@pytest.fixture
def module(tmp_path):
    import_pool(write_legacy(tmp_path / "legacy"), tmp_path / "pool")
    release_legacy(tmp_path / "pool", "co-002")
    return Module.create(tmp_path / "module", "Invented Module", "IM", pools=[tmp_path / "pool"])


def labelling(pool, half_points=True):
    q = pool.new_question("colours", "labels", author="Examiner A")
    q.data["stem"]["en"], q.data["stem"]["de"] = "Label the shapes.", "Beschriften Sie die Formen."
    for label, (en, de, also) in zip(q.data["labels"], [("circle", "Kreis", "round"), ("square", "Quadrat", ""),
                                                       ("triangle", "Dreieck", "")]):
        label["answer"]["en"], label["answer"]["de"], label["accept"]["en"] = en, de, also
    q.data["half_points"] = half_points
    insert_field(q.data, "image", _figure(pool))
    q.data["status"] = "released"
    q.save()
    return q


def codes(q, pool):
    return {f.code for f in check_question(q, pool)}


def test_a_new_labelling_question_is_for_exams_and_asks_for_its_terms(module):
    pool = module.open_pools()[0]
    q = pool.new_question("colours", "labels", author="")
    assert q.quiz is False and q.exam is True and [label["id"] for label in q.labels] == ["a", "b", "c"]
    assert {"stem_missing", "label_answer_missing", "label_figure"} <= codes(q, pool)
    done = labelling(pool)
    assert {f.code for f in check_question(done, pool) if f.severity == "error"} == set()
    done.data["labels"][1]["id"] = "a"
    done.data["labels"][2]["id"] = "c)"
    assert {"label_ids", "label_id"} <= codes(done, pool)


def test_the_editor_changes_markers_by_their_id(module):
    pool = module.open_pools()[0]
    q = labelling(pool)
    new = [{"id": "a", "answer": {"en": "disc"}}, {"id": "d", "answer": {"en": "hexagon", "de": "Sechseck"}}]
    assert editing.apply(q.data, {"labels": new})
    assert [label["id"] for label in q.labels] == ["a", "d"]
    assert q.labels[0]["answer"] == {"en": "disc", "de": "Kreis"} and q.labels[0]["accept"]["en"] == "round"


def test_points_are_one_per_marker_and_odd_shares_are_flagged(module):
    pool = module.open_pools()[0]
    q = labelling(pool)
    exam = Exam.create(module, "Mock Exam", "2027-01-21", "en", "inline", author="")
    entry = exam.add(module, pool.root, q.id)
    assert entry.points == 3
    entry.points = 2
    assert "exam_label_points" in {f.code for f in exam.check(module)}


def test_the_answer_key_names_every_term_and_its_alternatives(module):
    pool = module.open_pools()[0]
    q = labelling(pool)
    exam = Exam.create(module, "Mock Exam", "2027-01-21", "en", "sheet", author="")
    exam.add(module, pool.root, q.id)
    exam.save()
    printed = booklet.print_exam(exam)
    key = next(p for p in printed.files if p.name == "Answer key.pdf")
    text = pymupdf.open(key).load_page(0).get_text()
    assert "circle (also: round)" in text and "square" in text
    sheet = next(p for p in printed.files if p.name == "Answer sheet.pdf")
    sheet_text = " ".join("".join(page.get_text() for page in pymupdf.open(sheet)).split())
    # what the examiner's boxes mean stands once on the answer sheet, not above every question
    assert "leave the grey boxes empty, they are for the examiners: from left to right for ✓ right, ½ half right and ✗ wrong" in sheet_text


def test_each_marker_is_read_marked_and_graded(module, tmp_path):
    pool = module.open_pools()[0]
    q = labelling(pool)
    exam = Exam.create(module, "Mock Exam", "2027-01-21", "en", "inline", author="")
    exam.examiners = ["Examiner A", "Examiner B"]
    exam.add(module, pool.root, "co-002")
    exam.add(module, pool.root, q.id)
    exam.save()
    marking = {"001": {"a": "r", "b": "h", "c": "w"}, "002": {"a": "r", "b": "r", "c": None}}

    def mark(img, layout, box, info, page):
        if box.kind == "label":
            lid, kind = box.option.split(":")
            if marking[info["booklet"]][lid] == kind:
                tick(img, layout, box)
        else:
            a_everywhere(img, layout, box, info, page)

    images, layout = filled_in(exam, mark)
    kinds = {b["kind"] for v in layout["variants"].values() for b in v["boxes"]}
    assert "label" in kinds
    result = scans.read_scan(exam, write_pdf(images, tmp_path / "scan.pdf"))
    # booklet 002 left marker c unmarked: a person decides, with the written line in the crop
    labels = [c for c in result["cases"] if c["kind"] == "label"]
    assert [(c["key"], c["option"], c["reading"]) for c in labels] == [("002/label:2:c", "c", "")]
    assert (scans.folder_of(exam) / labels[0]["crop"]).exists()
    booklets = {b["booklet"]: b for b in result["booklets"]}
    assert booklets["001"]["labels"][2] == {"a": 1.0, "b": 0.5, "c": 0.0}

    graded = grading.grade(exam)
    rows = {r["booklet"]: r for r in graded["rows"]}
    assert rows["001"]["scores"][2] == 1.5 and rows["002"]["scores"][2] is None
    assert graded["pending"]["unmarked"] == 1 and not graded["final"]
    with pytest.raises(scans.ScanError):
        scans.decide(exam, "002/label:2:c", "0.7")
    scans.decide(exam, "002/label:2:c", "0,5")
    graded = grading.grade(exam)
    rows = {r["booklet"]: r for r in graded["rows"]}
    assert rows["002"]["scores"][2] == 2.5 and graded["pending"]["unmarked"] == 0
    analysis = next(a for a in graded["analysis"] if a["number"] == 2)
    assert analysis["labels"] == [{"id": "a", "rate": 1.0}, {"id": "b", "rate": 0.75}, {"id": "c", "rate": 0.25}]
    assert grading.write_results(exam).exists()


def test_the_cover_says_once_what_every_question_of_a_kind_expects(module):
    """Hints and the meaning of the examiner's boxes stand once on the cover instead of at every question; with
    single and multiple choice mixed, each choice question keeps its own hint, so that the cover gives nothing away."""
    pool = module.open_pools()[0]
    q = labelling(pool)
    exam = Exam.create(module, "Mock Exam", "2027-01-21", "en", "inline", author="")
    exam.add(module, pool.root, "co-002")
    exam.add(module, pool.root, q.id)
    exam.save()

    def pages():
        with pymupdf.open(stream=booklet.preview_exam(exam), filetype="pdf") as doc:
            return [" ".join(page.get_text().split()) for page in doc]

    cover, *rest = pages()
    kind = booklet.item_of(pool, "co-002", "en").type
    assert f"In every choice question: {booklet.WORDS['en'][kind]}" in cover
    assert "from left to right for ✓ right, ½ half right and ✗ wrong" in cover
    body = " ".join(rest)
    assert booklet.WORDS["en"][kind] not in body and "next to each marker" not in body
    assert body.count("Examiners only") == 1  # beside the signs over the grey boxes, so that nobody writes there
    other = next(qid for qid, t in ((p.stem, booklet.item_of(pool, p.stem, "en").type)
                                    for p in pool.questions_dir.glob("*/*.yaml"))
                 if t in ("single", "multiple") and t != kind)
    exam.add(module, pool.root, other)
    exam.save()
    cover, *rest = pages()
    assert "In every choice question" not in cover and booklet.WORDS["en"][kind] in " ".join(rest)


def test_a_portrait_figure_leaves_room_for_every_marker_on_the_page(module):
    """A tall figure printed at the usual width pushed the rows of a labelling question past the bottom of the page,
    where they lay on top of each other; now a portrait figure stands left of the rows, at most as tall as allowed."""
    pool = module.open_pools()[0]
    img = np.full((900, 600, 3), 255, np.uint8)  # portrait, like a drawing of a lung
    cv2.rectangle(img, (100, 100), (500, 800), (60, 60, 60), 4)
    pool.images_dir.mkdir(exist_ok=True)
    cv2.imwrite(str(pool.images_dir / "tall.png"), img)
    exam = Exam.create(module, "Mock Exam", "2027-01-21", "en", "inline", author="")
    for markers in (4, 12):
        q = labelling(pool)
        q.data["labels"] = [dict(id=str(i + 1), answer={"de": "x", "en": "x"}, accept={"de": "", "en": ""})
                            for i in range(markers)]
        q.data["image"] = "tall"
        q.save()
        exam.add(module, pool.root, q.id)
    exam.save()
    bottom = (297 - booklet.SCAN_BOTTOM) * 72 / 25.4  # the scan margin at the foot of the page
    with pymupdf.open(stream=booklet.preview_exam(exam), filetype="pdf") as doc:
        rows = [(page.number, r) for page in doc for r in page.search_for(")")]
        figures = [r for page in doc for x in page.get_images() for r in page.get_image_rects(x[0]) if r.height > 100]
    assert len(rows) >= 16 and all(r.y1 < bottom for _, r in rows)
    assert len(figures) == 2 and all(r.height <= booklet.FIGURE_HEIGHT * 72 / 25.4 + 1 for r in figures)
    assert all(r.x0 > figures[0].x1 for _, r in rows if r.y0 > figures[0].y0)  # the rows stand right of it


def test_each_examiner_sign_stands_over_its_box(module):
    pool = module.open_pools()[0]
    q = labelling(pool)
    exam = Exam.create(module, "Mock Exam", "2027-01-21", "de", "inline", author="")
    exam.add(module, pool.root, q.id)
    exam.save()
    with pymupdf.open(stream=booklet.preview_exam(exam), filetype="pdf") as doc:
        page = next(p for p in list(doc)[1:] if p.search_for("✓"))  # the cover names the signs as well
        signs = [page.search_for(sign)[0] for sign in ("✓", "½", "✗")]
        size = booklet.BOX * 72 / 25.4
        boxes = [d["rect"] for d in page.get_drawings()
                 if d["rect"].y0 > signs[0].y1 and abs(d["rect"].width - size) < 0.5 and abs(d["rect"].height - size) < 0.5]
        first = sorted((b for b in boxes if abs(b.y0 - min(b.y0 for b in boxes)) < 1), key=lambda b: b.x0)
    assert len(first) == 3
    for sign, box in zip(signs, first):
        assert abs((sign.x0 + sign.x1) / 2 - (box.x0 + box.x1) / 2) < 0.6
        assert 0 < box.y0 - sign.y1 < 15  # right above the first row
