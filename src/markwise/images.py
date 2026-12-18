"""The figures of a pool, looked after in one place: which questions and vignettes show them, and renaming,
replacing and deleting them without breaking a reference.

A figure is named without its extension, the way questions and vignettes refer to it (`image: ipo-chain`). Its
files are `images/<name>.svg`, `.png`, `.jpg` or `.jpeg`; when there is more than one, they are kept together.
A frozen exam has copies of its figures in its own folder and is never touched here.
"""

from __future__ import annotations

import re
import shutil
from collections import defaultdict
from pathlib import Path

from .pool import IMAGE_TYPES, Pool, slugify

NAME = re.compile(r"^[a-z0-9][a-z0-9-]*$")


class ImageError(ValueError):
    """A step that cannot be done; `code` names the reason for the interface, `params` fills its message."""

    def __init__(self, code: str, message: str, **params):
        super().__init__(message)
        self.code = code
        self.params = {k: str(v) for k, v in params.items()}


def files_of(pool: Pool, name: str) -> list[Path]:
    """Every file of the figure, SVG first."""
    return [p for ext in IMAGE_TYPES if (p := pool.images_dir / f"{name}{ext}").is_file()]


def usage(pool: Pool, questions: list | None = None) -> dict[str, list[dict]]:
    """The questions and vignettes that show each figure, by figure name; names without a file are included."""
    if questions is None:
        questions, _ = pool.load()
    vignettes, _ = pool.load_vignettes()
    used: dict[str, list[dict]] = defaultdict(list)
    for q in questions:
        for name in dict.fromkeys(q.images):
            used[name].append({"kind": "question", "id": q.id, "status": q.status})
    for vid, v in sorted(vignettes.items()):
        for name in dict.fromkeys(v.images):
            used[name].append({"kind": "vignette", "id": vid, "status": ""})
    return dict(used)


def _pixels(path: Path) -> tuple[int, int] | None:
    if path.suffix.lower() == ".svg":
        return None
    try:
        import pymupdf

        pix = pymupdf.Pixmap(str(path))
        return pix.width, pix.height
    except Exception:  # a broken file shows without its size
        return None


def rows(pool: Pool, questions: list | None = None) -> list[dict]:
    """One row per figure of the pool, and one per name that questions use but no file has (`missing`)."""
    used = usage(pool, questions)
    out = []
    for name in sorted(set(pool.image_names()) | set(used)):
        files = files_of(pool, name)
        refs = used.get(name, [])
        size = _pixels(files[-1]) if files else None
        out.append({
            "name": name, "pool": str(pool.root), "pool_name": pool.settings.name,
            "files": [p.name for p in files], "bytes": sum(p.stat().st_size for p in files),
            "width": size[0] if size else None, "height": size[1] if size else None,
            "used_by": refs, "released": [r["id"] for r in refs if r["status"] in ("released", "piloted")],
            "missing": not files, "modified": max((p.stat().st_mtime for p in files), default=0),
        })
    return out


def _check_name(name: str) -> str:
    if not NAME.match(name):
        raise ImageError("image_name", f"'{name}' is not a usable name: small letters, digits and hyphens", name=name)
    return name


def _point(data, old: str, new: str) -> bool:
    """Let `image` or `images` of one question or vignette name the figure by its new name."""
    changed = False
    if str(data.get("image") or "") == old:
        data["image"] = new
        changed = True
    many = data.get("images")
    if isinstance(many, list):
        for i, name in enumerate(many):
            if str(name) == old:
                many[i] = new
                changed = True
    return changed


def rename(pool: Pool, old: str, new: str) -> tuple[str, list[str]]:
    """Give a figure a new name, made like an identifier, and let every question and vignette of the pool use it.
    Returns the new name and the identifiers changed. Exams that are not frozen find it through their questions."""
    new = _check_name(slugify(new) if new.strip() else "")
    files = files_of(pool, old)
    if not files:
        raise ImageError("image_missing", f"no figure '{old}' in {pool.images_dir}", name=old)
    if new == old:
        return new, []
    if files_of(pool, new):
        raise ImageError("image_exists", f"there is already a figure '{new}'", name=new)
    questions, _ = pool.load()
    vignettes, _ = pool.load_vignettes()
    touched = [q for q in questions if old in q.images] + [v for v in vignettes.values() if old in v.images]
    for path in files:
        path.rename(path.with_name(new + path.suffix))
    for item in touched:
        _point(item.data, old, new)
        item.save(force=True)
    return new, [item.id for item in touched]


def replace(pool: Pool, name: str, source: Path | str) -> list[str]:
    """Put another picture behind a figure, keeping its name, so that everything showing it shows the new one.
    Returns the file names now there."""
    source = Path(source)
    if not source.is_file():
        raise ImageError("image_source", f"{source} is not a file", path=source)
    if source.suffix.lower() not in IMAGE_TYPES:
        raise ImageError("image_type", f"{source.name} is not a PNG, SVG or JPEG image", name=source.name)
    old = files_of(pool, name)
    if not old:
        raise ImageError("image_missing", f"no figure '{name}' in {pool.images_dir}", name=name)
    target = pool.images_dir / f"{name}{source.suffix.lower()}"
    data = source.read_bytes()  # read first: the source may be one of the old files
    for path in old:
        path.unlink()
    target.write_bytes(data)
    return [p.name for p in files_of(pool, name)]


def delete(pool: Pool, name: str) -> list[str]:
    """Remove a figure that no question or vignette shows; one in use stays, so that nothing breaks."""
    files = files_of(pool, name)
    if not files:
        raise ImageError("image_missing", f"no figure '{name}' in {pool.images_dir}", name=name)
    users = usage(pool).get(name, [])
    if users:
        raise ImageError("image_in_use", f"'{name}' is shown by {', '.join(u['id'] for u in users)}",
                         name=name, ids=", ".join(u["id"] for u in users))
    for path in files:
        path.unlink()
    return [p.name for p in files]
