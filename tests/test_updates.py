"""Looking for newer releases and fetching one, with invented answers instead of GitHub."""

from __future__ import annotations

import hashlib
import io
import subprocess
import sys
import zipfile
from pathlib import Path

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


# --- replacing the program folder ---------------------------------------------------------------------------------



def release_zip(path, files):
    with zipfile.ZipFile(path, "w") as archive:
        for name, text in files.items():
            archive.writestr(name, text)
    return path


def test_fetch_checks_the_sha256_that_github_gives(tmp_path):
    body = b"PK" + b"x" * 10
    latest = updates.check("0.1.0", fetch=lambda: [release("v0.2.0")])["latest"]
    opener = lambda request, timeout: Answer(body)  # noqa: E731
    latest["digest"] = "sha256:" + hashlib.sha256(body).hexdigest()
    assert updates.fetch(latest, opener=opener, folder=tmp_path).read_bytes() == body
    latest["digest"] = "sha256:" + "0" * 64
    with pytest.raises(updates.UpdateError) as caught:
        updates.fetch(latest, opener=opener, folder=tmp_path / "again")
    assert caught.value.code == "update_incomplete" and not list((tmp_path / "again").iterdir())


def test_the_release_is_unpacked_next_to_the_program_folder(tmp_path):
    program = tmp_path / "Markwise"
    program.mkdir()
    (tmp_path / "Markwise.neu").mkdir()
    (tmp_path / "Markwise.neu" / "stale.txt").write_text("from an update that broke off")
    archive = release_zip(tmp_path / "r.zip", {"Markwise/Markwise.exe": "new", "Markwise/_internal/lib.dll": "x"})
    staged = updates.stage(archive, program)
    assert staged == tmp_path / "Markwise.neu" and (staged / "Markwise.exe").read_text() == "new"
    assert (staged / "_internal" / "lib.dll").exists() and not (staged / "stale.txt").exists()
    assert sorted(p.name for p in tmp_path.iterdir()) == ["Markwise", "Markwise.neu", "r.zip"]
    with pytest.raises(updates.UpdateError) as caught:
        updates.stage(release_zip(tmp_path / "empty.zip", {"read-me.txt": "no program"}), program)
    assert caught.value.code == "update_broken" and not (tmp_path / "Markwise.neu").exists()


def fake_selftest(answer):
    def run(argv, **kwargs):
        (Path(argv[2]) / "selftest.txt").write_text(answer, encoding="utf-8")
    return run


def test_only_a_version_that_passes_its_self_test_is_handed_over(tmp_path):
    program = tmp_path / "Markwise"
    program.mkdir()
    archive = release_zip(tmp_path / "r.zip", {"Markwise/Markwise.exe": "new"})
    started, phases = [], []
    updates.install(archive, program, "0.6.0", pid=4711, phase=phases.append,
                    run=fake_selftest("ok markwise 0.6.1: 2 booklets\n"), start=lambda argv, **kw: started.append(argv))
    assert phases == ["unpack", "check", "restart"]
    assert started == [[str(tmp_path / "Markwise.neu" / "Markwise.exe"), "--finish-update", str(program),
                        "--after", "4711", "--from", "0.6.0"]]
    started.clear()
    with pytest.raises(updates.UpdateError) as caught:
        updates.install(archive, program, run=fake_selftest("failed\nTraceback …"), start=lambda argv, **kw: started.append(argv))
    assert caught.value.code == "update_selftest" and not started and not (tmp_path / "Markwise.neu").exists()


def test_the_new_program_understands_what_the_old_one_starts_it_with(tmp_path, monkeypatch):
    started, finished = [], []
    updates.hand_over(tmp_path / "Markwise.neu", tmp_path / "Markwise", "0.6.0", pid=4711,
                      start=lambda argv, **kw: started.append(argv))
    monkeypatch.setattr(updates, "finish", lambda *args: finished.append(args))
    assert updates.command(started[0]) == 0
    assert finished == [(tmp_path / "Markwise", 4711, "0.6.0")]
    assert updates.command(["Markwise.exe"]) is None and updates.command(["Markwise.exe", "--finish-update"]) is None


def folders(tmp_path):
    program, new = tmp_path / "Markwise", tmp_path / "Markwise.neu"
    for folder, text in ((program, "old"), (new, "new")):
        (folder / "_internal").mkdir(parents=True)
        (folder / "Markwise.exe").write_text(text)
        (folder / f"{text}.txt").write_text(text)
    return program, new


def test_the_new_version_takes_the_place_of_the_old_once_it_has_ended(tmp_path):
    program, new = folders(tmp_path)
    old = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(0.5)"])  # still running at first
    started = []
    report = updates.finish(program, old.pid, "0.6.0", me=new, start=started.append, home=tmp_path / "home")
    assert old.poll() is not None and report["ok"] and report["from"] == "0.6.0"
    assert (program / "new.txt").exists() and not (program / "old.txt").exists()
    assert not (tmp_path / "Markwise.alt").exists() and started == [program / "Markwise.exe"]
    assert updates.take_report(tmp_path / "home")["ok"] and updates.take_report(tmp_path / "home") is None
    updates.clean_up(program, tries=1)
    assert sorted(p.name for p in tmp_path.iterdir()) == ["Markwise", "home"]


def test_a_console_open_in_the_program_folder_does_not_stop_the_update(tmp_path):
    program, new = folders(tmp_path)
    console = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"], cwd=program)
    started = []
    try:
        report = updates.finish(program, 2**31 - 1, "0.6.0", me=new, start=started.append, home=tmp_path / "home")
    finally:
        console.kill()
        console.wait()
    assert report["ok"], report["error"]
    assert (program / "new.txt").exists() and not (program / "old.txt").exists() and started


def test_a_failed_copy_puts_the_old_version_back_and_starts_it(tmp_path):
    program, new = folders(tmp_path)
    started = []
    report = updates.finish(program, 2**31 - 1, "0.6.0", me=tmp_path / "missing", start=started.append,
                            home=tmp_path / "home")
    assert not report["ok"] and report["error"]
    assert (program / "old.txt").exists() and not (tmp_path / "Markwise.alt").exists()
    assert started == [program / "Markwise.exe"]


def test_an_old_version_that_does_not_end_is_left_alone(tmp_path):
    program, new = folders(tmp_path)
    old = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
    started = []
    try:
        report = updates.finish(program, old.pid, "0.6.0", me=new, start=started.append, home=tmp_path / "home",
                                wait=0.3)
    finally:
        old.kill()
        old.wait()
    assert not report["ok"] and "did not end" in report["error"]
    assert (program / "old.txt").exists() and not started
