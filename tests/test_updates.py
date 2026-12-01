"""Looking for newer releases and fetching one, with invented answers instead of GitHub."""

from __future__ import annotations

import io

import pytest

from markwise import updates


def release(tag, *, draft=False, prerelease=True, asset="Markwise-{v}.zip", size=12):
    version = tag.lstrip("v")
    assets = [{"name": asset.format(v=version), "browser_download_url": f"https://example.invalid/{version}.zip",
               "size": size}] if asset else []
    return {"tag_name": tag, "name": f"Markwise {version}", "body": "Neu: alles.", "draft": draft,
            "prerelease": prerelease, "html_url": f"{updates.RELEASE_PAGES}/tag/{tag}",
            "published_at": "2027-01-10T10:00:00Z", "assets": assets}


def test_versions_compare_by_their_numbers():
    assert updates.parse_version("v0.10.0") > updates.parse_version("0.9.3")
    assert updates.parse_version("v1.2.0-beta") == (1, 2, 0) and updates.parse_version("nightly") is None


def test_the_newest_release_with_a_zip_counts_and_drafts_do_not():
    found = [release("v0.1.0"), release("v0.3.0", draft=True), release("v0.2.1", asset=""), release("v0.2.0")]
    result = updates.check("0.1.0", fetch=lambda: found)
    assert result["newer"] and result["latest"]["version"] == "0.2.0" and result["latest"]["asset"] == "Markwise-0.2.0.zip"
    assert updates.check("0.2.0", fetch=lambda: found)["newer"] is False


def test_no_connection_finds_nothing_and_says_so():
    def offline():
        raise OSError("no route to host")

    result = updates.check("0.1.0", fetch=offline)
    assert (result["newer"], result["latest"], result["error"]) == (False, None, "offline")


class Answer(io.BytesIO):
    headers = {"Content-Length": "12"}

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


def test_download_saves_the_zip_and_the_steps_next_to_it(tmp_path):
    latest = updates.check("0.1.0", fetch=lambda: [release("v0.2.0")])["latest"]
    seen = []
    path = updates.download(latest, tmp_path, progress=lambda done, total: seen.append((done, total)),
                            opener=lambda request, timeout: Answer(b"PK" + b"x" * 10))
    assert path == tmp_path / "Markwise-0.2.0.zip" and path.read_bytes().startswith(b"PK") and seen[-1] == (12, 12)
    steps = (tmp_path / "Markwise 0.2.0 - so aktualisieren.txt").read_text(encoding="utf-8-sig")
    assert "Alle extrahieren" in steps and str(path) in steps and "%APPDATA%\\Markwise" in steps
    # a second time the ZIP is there already and is not fetched again
    assert updates.download(latest, tmp_path, opener=lambda request, timeout: pytest.fail("fetched again")) == path


def test_a_broken_download_leaves_nothing_behind(tmp_path):
    latest = updates.check("0.1.0", fetch=lambda: [release("v0.2.0", size=99)])["latest"]
    with pytest.raises(updates.UpdateError) as failed:
        updates.download(latest, tmp_path, opener=lambda request, timeout: Answer(b"PK" + b"x" * 10))
    assert failed.value.code == "update_incomplete" and list(tmp_path.iterdir()) == []


def test_the_steps_name_the_program_folder_when_markwise_runs_as_the_program(tmp_path, monkeypatch):
    monkeypatch.setattr(updates.sys, "frozen", True, raising=False)
    monkeypatch.setattr(updates.sys, "executable", str(tmp_path / "Programme" / "Markwise" / "Markwise.exe"))
    latest = updates.check("0.1.0", fetch=lambda: [release("v0.2.0")])["latest"]
    text = updates.steps(latest, tmp_path / "Markwise-0.2.0.zip", "de")
    assert str(tmp_path / "Programme" / "Markwise alt") in text and f"\n   {tmp_path / 'Programme'}\n" in text
    english = updates.steps(latest, tmp_path / "Markwise-0.2.0.zip", "en")
    assert "Extract All" in english and str(tmp_path / "Programme" / "Markwise old") in english


def test_the_interface_checks_and_refuses_to_download_without_a_release(monkeypatch, tmp_path):
    from markwise.app.api import Api
    monkeypatch.setenv("MARKWISE_HOME", str(tmp_path / "home"))
    monkeypatch.setattr(updates, "fetch_releases", lambda: [release("v0.1.0")])
    api = Api()
    answer = api.check_update()["data"]
    assert answer["newer"] is False and answer["program_folder"] == ""  # run from the repository
    assert api.download_update()["code"] == "update_none"
