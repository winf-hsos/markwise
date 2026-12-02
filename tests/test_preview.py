"""The preview of an exam: one sample booklet in memory, served to the browser on 127.0.0.1 under a random address.
Invented questions only."""

from __future__ import annotations

import json
import urllib.error
import urllib.request

import pymupdf
import pytest

from markwise import booklet
from markwise.app.preview import PreviewServer, exam_version
from markwise.exam import Exam
from markwise.importer import import_pool
from markwise.module import Module

from test_core import release_legacy, write_legacy


@pytest.fixture
def exam(tmp_path):
    import_pool(write_legacy(tmp_path / "legacy"), tmp_path / "pool")
    release_legacy(tmp_path / "pool", "co-002")
    module = Module.create(tmp_path / "module", "Invented Module", "IM", pools=[tmp_path / "pool"])
    exam = Exam.create(module, "Mock Exam", "2027-01-21", "en", "inline", author="")
    exam.add(module, tmp_path / "pool", "co-002")
    exam.save()
    return exam


def text_of(pdf: bytes) -> str:
    with pymupdf.open(stream=pdf, filetype="pdf") as doc:
        return "".join(page.get_text() for page in doc)


def test_the_preview_is_one_sample_and_leaves_the_print_folder_alone(exam):
    pdf = booklet.preview_exam(exam, stamp="21.01.2027 09:00:00")
    text = text_of(pdf)
    assert "Preview, not for handing out" in text and "09:00:00" in text and "is the sky?" in text and "Question 1" not in text
    assert not (exam.root / "Print").exists()
    exam.answers = "sheet"
    exam.save()
    assert "Answers" in text_of(booklet.preview_exam(exam))  # question booklet followed by the answer sheet
    assert "Answer key" in text_of(booklet.preview_exam(exam, part="key"))


def get(url: str, host: str = "") -> tuple[int, bytes, str]:
    request = urllib.request.Request(url, headers={"Host": host} if host else {})
    try:
        with urllib.request.urlopen(request, timeout=60) as answer:
            return answer.status, answer.read(), answer.headers.get("Content-Type", "")
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read(), exc.headers.get("Content-Type", "")


def test_the_server_answers_only_under_the_exam_address(exam, tmp_path):
    server = PreviewServer()
    try:
        url = server.url_for(str(exam.root))
        assert url.startswith("http://127.0.0.1:") and server.url_for(str(exam.root)) == url
        status, body, kind = get(url)
        assert status == 200 and "Mock Exam" in body.decode("utf-8") and kind.startswith("text/html")
        # the pages come as images, so that no PDF viewer of the browser is needed; the PDF is there as well
        rendered = json.loads(get(url + "render?part=booklet")[1])
        assert rendered["pages"] >= 2 and rendered["errors"] == 0
        status, body, kind = get(url + f"page/booklet/1.png?r={rendered['number']}")
        assert status == 200 and kind == "image/png" and body.startswith(b"\x89PNG")
        assert get(url + f"page/booklet/{rendered['pages'] + 1}.png")[0] == 404
        status, body, kind = get(url + "booklet.pdf")
        assert status == 200 and kind == "application/pdf" and body.startswith(b"%PDF")
        assert json.loads(get(url + "render?part=key")[1])["pages"] == 1
        version = json.loads(get(url + "state")[1])["version"]
        # another address, another host or another file gives nothing
        port = url.split(":")[2].split("/")[0]
        assert get(f"http://127.0.0.1:{port}/preview/guessed/")[0] == 404
        assert get(url, host="evil.example")[0] == 404
        assert get(url + "exam.toml")[0] == 404
        # a changed question shows as a new version, and a renamed exam keeps its address
        question = next((tmp_path / "pool" / "questions").glob("*/co-002.yaml"))
        question.write_text(question.read_text(encoding="utf-8") + "\n", encoding="utf-8")
        assert json.loads(get(url + "state")[1])["version"] != version
        module = Module.around(exam.root)
        before = str(exam.root)
        exam.rename(module, "Second Mock Exam", exam.date)
        exam.save()
        server.moved(before, str(exam.root))
        assert get(url)[0] == 200 and exam_version(exam.root)
    finally:
        server.stop()
