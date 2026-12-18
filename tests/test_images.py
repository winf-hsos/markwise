"""Figures looked after in one place: where they are shown, renaming, replacing and deleting. Invented data only."""

from __future__ import annotations

import json

import pymupdf
import pytest

from markwise import editing, images
from markwise.app.api import Api
from markwise.cli import main
from markwise.importer import import_pool
from markwise.module import Module

from test_core import write_legacy

PNG = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 2, 3)).tobytes("png")  # 2 x 3 pixels
SVG = '<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10"><rect width="10" height="10"/></svg>'


@pytest.fixture
def setup(tmp_path):
    import_pool(write_legacy(tmp_path / "legacy"), tmp_path / "pool")
    module = Module.create(tmp_path / "module", "Invented Module", "IM", pools=[tmp_path / "pool"])
    pool = module.open_pools()[0]
    (tmp_path / "chart.png").write_bytes(PNG)
    (tmp_path / "other.svg").write_text(SVG, encoding="utf-8")
    chart = pool.add_image(tmp_path / "chart.png")
    spare = pool.add_image(tmp_path / "other.svg")
    one = pool.new_question("colours", "single", author="Examiner A")
    one.data["image"] = chart
    one.save()
    two = pool.new_question("colours", "single", author="Examiner A")
    two.data["images"] = [spare, chart]
    two.save()
    v = pool.new_vignette("Shop", author="Examiner A", lang="en")
    editing.save_vignette(pool, v.id, {"images": [chart]}, author="Examiner A")
    return module, pool, chart, spare, one.id, two.id, v.id, tmp_path


def test_rows_say_where_each_figure_is_shown(setup):
    module, pool, chart, spare, one, two, vid, _ = setup
    two_q = pool.find(two)
    two_q.data["images"] = [spare, chart, "gone"]
    two_q.save()
    rows = {r["name"]: r for r in images.rows(pool)}
    assert [u["id"] for u in rows[chart]["used_by"]] == [one, two, vid]
    assert rows[chart]["files"] == ["chart.png"] and (rows[chart]["width"], rows[chart]["height"]) == (2, 3)
    assert rows["gone"]["missing"] and rows["gone"]["files"] == []
    assert rows[spare]["used_by"][0]["kind"] == "question" and rows[spare]["width"] is None


def test_renaming_carries_every_reference_along(setup):
    module, pool, chart, spare, one, two, vid, _ = setup
    name, changed = images.rename(pool, chart, "Balken Diagramm")
    assert name == "balken-diagramm" and sorted(changed) == sorted([one, two, vid])
    assert pool.find(one).images == ["balken-diagramm"] and pool.find(two).images == [spare, "balken-diagramm"]
    assert pool.find_vignette(vid).images == ["balken-diagramm"]
    assert not images.files_of(pool, chart) and images.files_of(pool, name)
    with pytest.raises(images.ImageError) as taken:
        images.rename(pool, name, spare)
    assert taken.value.code == "image_exists"
    with pytest.raises(images.ImageError):
        images.rename(pool, name, "  ")


def test_replacing_keeps_the_name_and_deleting_only_what_nothing_shows(setup):
    module, pool, chart, spare, one, two, vid, tmp = setup
    assert images.replace(pool, chart, tmp / "other.svg") == ["chart.svg"]
    assert pool.image_file(chart).suffix == ".svg" and pool.find(one).images == [chart]
    with pytest.raises(images.ImageError) as used:
        images.delete(pool, spare)
    assert used.value.code == "image_in_use" and two in used.value.params["ids"]
    lonely = pool.add_image(tmp / "chart.png")  # the PNG is no longer in the pool, so it comes in again
    assert images.delete(pool, lonely) == [f"{lonely}.png"] and not images.files_of(pool, lonely)


def test_the_window_lists_and_changes_figures(setup):
    module, pool, chart, spare, one, two, vid, tmp = setup
    api = Api()
    listed = api.list_figures(str(module.root))["data"]
    row = next(f for f in listed["figures"] if f["name"] == chart)
    assert row["data"].startswith("data:image/png") and len(row["used_by"]) == 3
    assert api.rename_image(str(pool.root), chart, "bars")["data"]["name"] == "bars"
    assert api.delete_image(str(pool.root), "bars")["code"] == "image_in_use"
    assert api.replace_image(str(pool.root), "bars", str(tmp / "nope.png"))["code"] == "image_source"


def test_the_command_line_looks_after_figures(setup, capsys):
    module, pool, chart, spare, one, two, vid, tmp = setup

    def run(*argv):
        capsys.readouterr()
        code = main([*argv, "--json"])
        return code, json.loads(capsys.readouterr().out)

    code, rows = run("image", "list", str(module.root))
    before = {r["name"] for r in rows if not r["used_by"]}  # the imported pool brings figures of its own
    assert code == 0 and {chart, spare} <= {r["name"] for r in rows}
    code, added = run("image", "add", str(pool.root), str(tmp / "chart.png"), "--name", "Neues Bild")
    assert added["name"] == chart and added["existing"]  # the same picture is there already: not copied, not renamed
    (tmp / "new.png").write_bytes(pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 4, 4)).tobytes("png"))
    code, added = run("image", "add", str(pool.root), str(tmp / "new.png"), "--name", "Neues Bild")
    assert added == {"name": "neues-bild", "files": ["neues-bild.png"], "existing": False}
    assert {r["name"] for r in run("image", "list", str(pool.root), "--unused")[1]} == before | {"neues-bild"}
    assert run("image", "rename", str(pool.root), chart, "bars")[1]["name"] == "bars"
    assert run("image", "replace", str(pool.root), "bars", str(tmp / "other.svg"))[1]["files"] == ["bars.svg"]
    code, refused = run("image", "delete", str(pool.root), "bars")
    assert code == 2 and "error" in refused
    assert run("image", "delete", str(pool.root), "neues-bild")[1] == {"deleted": ["neues-bild.png"]}
