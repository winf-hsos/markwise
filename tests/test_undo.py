"""Undo and redo: what a change through the app did to the files is taken back step by step, never over work done
elsewhere in the meantime."""

from __future__ import annotations

import pytest

from markwise import settings as user_settings
from markwise.app.api import Api
from markwise.exam import Exam
from markwise.importer import import_pool
from markwise.module import Module

from test_core import write_legacy


@pytest.fixture
def module(tmp_path):
    import_pool(write_legacy(tmp_path / "legacy"), tmp_path / "pool")
    module = Module.create(tmp_path / "module", "Invented Module", "IM", pools=[tmp_path / "pool"])
    current = user_settings.load()
    current.current_module = str(module.root)
    user_settings.save(current)
    return module


def _exam(api, module):
    pool = module.open_pools()[0]
    exam = Exam.create(module, "Probe", "2027-01-21", "en", author="")
    exam.add(module, pool.root, "co-001")
    exam.save()
    return exam, pool


def test_a_change_is_undone_and_redone(module):
    api = Api()
    exam, pool = _exam(api, module)
    file = exam.root / "exam.toml"
    first = file.read_bytes()
    entries = api.get_exam(str(exam.root))["data"]["entries"]
    entries[0]["points"] = 3
    answer = api.update_exam(str(exam.root), {"entries": entries})
    assert answer["undo"] == {"undo": "update_exam", "redo": None}
    changed = file.read_bytes()
    assert changed != first

    undone = api.undo()["data"]
    assert undone["label"] == "update_exam" and undone["files"] == [str(file.resolve())]
    assert undone["state"] == {"undo": None, "redo": "update_exam"}
    assert file.read_bytes() == first
    assert api.redo()["data"]["state"] == {"undo": "update_exam", "redo": None}
    assert file.read_bytes() == changed
    assert api.redo()["data"]["label"] is None  # nothing left to redo

    # a new change after an undo leaves nothing to redo
    api.undo()
    entries[0]["points"] = 2
    assert api.update_exam(str(exam.root), {"entries": entries})["undo"] == {"undo": "update_exam", "redo": None}


def test_a_new_question_disappears_again_and_changes_elsewhere_stay(module):
    api = Api()
    pool = module.open_pools()[0]
    before = set(pool.question_files())
    created = api.create_question(str(pool.root), "colours", "single")["data"]
    new = set(pool.question_files()) - before
    assert len(new) == 1
    # a change made elsewhere afterwards, but before the next change through the app, is no step of its own
    other = module.root / "notes.json"
    other.write_text("{}", encoding="utf-8")
    entries = api.save_question(str(pool.root), created["id"], {"level": "apply"})
    assert "undo" in entries
    api.undo()  # the level
    api.undo()  # the question
    assert set(pool.question_files()) == before
    assert other.exists()  # not part of any step
    api.redo()
    assert set(pool.question_files()) == before | new


def test_undo_refuses_when_a_file_was_changed_elsewhere_since(module):
    api = Api()
    exam, _ = _exam(api, module)
    entries = api.get_exam(str(exam.root))["data"]["entries"]
    entries[0]["points"] = 4
    api.update_exam(str(exam.root), {"entries": entries})
    file = exam.root / "exam.toml"
    file.write_text(file.read_text(encoding="utf-8") + "\n# changed by hand\n", encoding="utf-8")
    answer = api.undo()
    assert answer["code"] == "undo_conflict" and answer["params"]["files"] == "exam.toml"
    assert "# changed by hand" in file.read_text(encoding="utf-8")  # nothing was written
    assert api.undo_state()["data"] == {"undo": None, "redo": None}  # the history is dropped


def test_a_new_title_moves_the_exam_folder_back_as_a_whole(module):
    api = Api()
    exam, _ = _exam(api, module)
    old = exam.root
    (old / "Print").mkdir()
    (old / "Print" / "Exam booklet.pdf").write_bytes(b"%PDF-1.7 invented")
    answer = api.update_exam(str(old), {"title": "Final exam"})
    new = __import__("pathlib").Path(answer["data"]["path"])
    assert new != old and not old.exists()

    undone = api.undo()["data"]
    assert undone["moves"] == [[str(old.resolve()), str(new.resolve())]]
    assert old.is_dir() and not new.exists()
    assert (old / "Print" / "Exam booklet.pdf").read_bytes() == b"%PDF-1.7 invented"  # the print came back with it
    assert Exam.open(old).title == "Probe"

    api.redo()
    assert new.is_dir() and not old.exists()
    assert Exam.open(new).title == "Final exam" and (new / "Print" / "Exam booklet.pdf").exists()


def test_nothing_is_recorded_without_an_open_module(tmp_path, module):
    current = user_settings.load()
    current.current_module = ""
    user_settings.save(current)
    api = Api()
    pool = module.open_pools()[0]
    answer = api.create_question(str(pool.root), "colours", "single")
    assert answer["undo"] == {"undo": None, "redo": None}
