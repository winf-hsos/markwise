"""Undo and redo for the app: what a change did to the files of a module and its pools, step by step.

Every change the interface makes ends up in files: questions, vignettes and concepts in the pools, exams,
participants and scan decisions in the module. Instead of teaching each change how to take itself back, the
history watches those files. Before a change it brings its memory of them up to date (taking in, without a step,
whatever changed elsewhere), after the change it compares again, and the files that differ, with their content
before and after, make one step. Undoing a step writes the content before back, redoing it the content after.

A step is only taken back while its files are as it left them: if one was changed elsewhere since, nothing is
written and the history is dropped, so that undo never overwrites work done outside the app. The history lives in
memory and ends with the app; printed PDFs, scans and other large files are not part of it.
"""

from __future__ import annotations

import os
import threading
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

TEXT_SUFFIXES = {".toml", ".yaml", ".yml", ".json", ".csv"}  # the files changes write
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp"}  # figures, in a pool's folder images only
SKIPPED_FOLDERS = {".git", "__pycache__", "node_modules", ".venv"}
LIMIT = 50  # steps kept


class UndoConflict(Exception):
    """A file of the step was changed elsewhere since the step; `files` names them."""

    def __init__(self, files: list[Path]):
        super().__init__(", ".join(str(f) for f in files))
        self.files = files


@dataclass
class Step:
    label: str  # what the change was, as the interface names it: the name of the call
    roots: tuple[Path, ...]
    changes: list[tuple[Path, bytes | None, bytes | None]] = field(default_factory=list)  # path, before, after
    # folders the change moved, old and new place: an exam whose title changed takes its prints and scans along,
    # so its folder moves back as a whole; `changes` name their files at the new place
    moves: list[tuple[Path, Path]] = field(default_factory=list)


def _moved(path: Path, moves: list[tuple[Path, Path]], backwards: bool) -> Path:
    """Where a path at the new place of a moved folder is at its old place (`backwards`), or the other way round."""
    for old, new in moves:
        start, end = (new, old) if backwards else (old, new)
        if path == start or start in path.parents:
            return end / path.relative_to(start)
    return path


def _pair_moves(changes: list, moves: list[tuple[Path, Path]]) -> list:
    """Files that only moved with their folder are no change of their own; one that also changed on the way, such
    as the exam.toml with the new title, stays as a change at the new place, from its content at the old one."""
    by_path = {c[0]: c for c in changes}
    for old, new in moves:
        for path, before, after in list(by_path.values()):
            if after is None and before is not None and (path == old or old in path.parents):
                target = by_path.get(new / path.relative_to(old))
                if target and target[1] is None:
                    del by_path[path]
                    if target[2] == before:
                        del by_path[target[0]]
                    else:
                        by_path[target[0]] = (target[0], before, target[2])
    return sorted(by_path.values(), key=lambda c: c[0])


def _tracked(path: Path) -> bool:
    suffix = path.suffix.lower()
    return suffix in TEXT_SUFFIXES or (suffix in IMAGE_SUFFIXES and path.parent.name == "images")


def _walk(root: Path) -> Iterable[os.DirEntry]:
    try:
        entries = list(os.scandir(root))
    except OSError:
        return
    for entry in entries:
        try:
            if entry.is_dir(follow_symlinks=False):
                if entry.name not in SKIPPED_FOLDERS:
                    yield from _walk(Path(entry.path))
            elif entry.is_file(follow_symlinks=False):
                yield entry
        except OSError:
            continue


def _read(path: Path) -> bytes | None:
    try:
        return path.read_bytes()
    except FileNotFoundError:
        return None


def _inside(path: Path, roots: Iterable[Path]) -> bool:
    return any(path == root or root in path.parents for root in roots)


class History:
    def __init__(self, limit: int = LIMIT):
        self.limit = limit
        self.lock = threading.RLock()
        self.known: dict[Path, tuple[int, int, bytes]] = {}  # path -> (mtime_ns, size, content) as last seen
        self.done: list[Step] = []
        self.undone: list[Step] = []

    # --- remembering the files ---------------------------------------------------------------------------

    def _sync(self, roots: tuple[Path, ...]) -> set[Path]:
        """Bring the memory of the files under `roots` up to date; returns the paths that differ from before."""
        seen: dict[Path, tuple[int, int]] = {}
        for root in roots:
            for entry in _walk(root):
                path = Path(entry.path)
                if _tracked(path):
                    try:
                        st = entry.stat()
                    except OSError:
                        continue
                    seen[path] = (st.st_mtime_ns, st.st_size)
        changed: set[Path] = set()
        for path, stamp in seen.items():
            old = self.known.get(path)
            if old is None or old[:2] != stamp:
                data = _read(path)
                if data is None:
                    continue
                if old is None or old[2] != data:
                    changed.add(path)
                self.known[path] = (*stamp, data)
        for path in [p for p in self.known if p not in seen and _inside(p, roots)]:
            del self.known[path]
            changed.add(path)
        return changed

    def _content(self, path: Path) -> bytes | None:
        found = self.known.get(path)
        return found[2] if found else None

    # --- recording a change --------------------------------------------------------------------------------

    def record(self, label: str, roots: Iterable[Path], change: Callable[[], Any],
               moves: Callable[[Any], list[tuple[Path, Path]]] | None = None) -> Any:
        """Run a change and keep what it did to the files under `roots` as one step; `moves` says, from the
        change's answer, which folders it moved."""
        roots = tuple(dict.fromkeys(Path(r).resolve() for r in roots))
        if not roots:
            return change()
        with self.lock:
            self._sync(roots)  # what changed elsewhere is taken in, not recorded
            before = {path: value[2] for path, value in self.known.items() if _inside(path, roots)}
            result = None
            try:
                result = change()
                return result
            finally:
                changes = [(path, before.get(path), self._content(path)) for path in sorted(self._sync(roots))]
                changes = [c for c in changes if c[1] != c[2]]
                try:
                    moved = [(Path(a).resolve(), Path(b).resolve()) for a, b in (moves(result) if moves else [])]
                except Exception:  # an answer without a path: nothing moved
                    moved = []
                moved = [(a, b) for a, b in moved if a != b and b.is_dir() and not a.exists()]
                changes = _pair_moves(changes, moved)
                if changes or moved:
                    self.done.append(Step(label, roots, changes, moved))
                    del self.done[:-self.limit]
                    self.undone.clear()

    # --- undo and redo -------------------------------------------------------------------------------------

    def state(self) -> dict:
        return {"undo": self.done[-1].label if self.done else None, "redo": self.undone[-1].label if self.undone else None}

    def undo(self) -> Step | None:
        return self._move(self.done, self.undone, backwards=True)

    def redo(self) -> Step | None:
        return self._move(self.undone, self.done, backwards=False)

    def clear(self) -> None:
        with self.lock:
            self.done.clear()
            self.undone.clear()

    def _move(self, source: list[Step], target: list[Step], backwards: bool) -> Step | None:
        with self.lock:
            if not source:
                return None
            step = source[-1]
            self._sync(step.roots)
            # before redoing, the moved folders are still at their old place
            expected = [(path if backwards else _moved(path, step.moves, True), after if backwards else before)
                        for path, before, after in step.changes]
            differ = [path for path, content in expected if _read(path) != content]
            differ += [new if backwards else old for old, new in step.moves
                       if not (new if backwards else old).is_dir() or (old if backwards else new).exists()]
            if differ:
                self.clear()  # older steps build on this one; none of them can be taken back safely either
                raise UndoConflict(differ)
            if not backwards:
                for old, new in step.moves:
                    new.parent.mkdir(parents=True, exist_ok=True)
                    old.rename(new)
            for path, before, after in step.changes:
                self._write(path, before if backwards else after, step.roots)
            if backwards:
                for old, new in reversed(step.moves):
                    if new.is_dir():
                        old.parent.mkdir(parents=True, exist_ok=True)
                        new.rename(old)
            self._sync(step.roots)
            source.pop()
            target.append(step)
            return step

    def _write(self, path: Path, content: bytes | None, roots: tuple[Path, ...]) -> None:
        if content is None:
            path.unlink(missing_ok=True)
            folder = path.parent  # a folder emptied by the step, such as an exam's old place after a rename, goes too
            while folder not in roots and _inside(folder, roots) and folder.is_dir() and not any(folder.iterdir()):
                folder.rmdir()
                folder = folder.parent
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
