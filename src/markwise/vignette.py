"""A vignette: a situation, a case or a scenario, told in text and figures, that several questions refer to.

A vignette is a YAML file of its own in the pool's `vignettes` folder; a question names it in its field `vignette`.
Questions without one stay as they are. In an exam the vignette is printed once, before the first of its questions,
and its questions stay together as a block, also when the booklets are shuffled. A vignette has no points and no
release of its own: only questions are released and scored.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ruamel.yaml.comments import CommentedMap

from . import yamlio
from .question import ConflictError, today

# Order of the known fields when Markwise writes a new file.
FIELD_ORDER = (
    "id", "title", "time_seconds", "created_by", "created_at", "changed_by", "changed_at",
    "text", "image", "images", "image_columns", "code", "code_language",
)
# Fields the editor owns; id names the file, and the authorship fields are written by Markwise itself.
EDITABLE = ("title", "time_seconds", "text", "image", "images", "image_columns", "code", "code_language")
# Fields that disappear from the file when the editor leaves them empty.
OPTIONAL = ("time_seconds", "image", "images", "image_columns", "code", "code_language")
DEFAULT_SECONDS = 120  # reading a vignette, when nobody chose otherwise


class Vignette:
    def __init__(self, data: CommentedMap, path: Path | None = None):
        self.data = data
        self.path = path
        self._mtime_ns = path.stat().st_mtime_ns if path and path.exists() else None

    @classmethod
    def load(cls, path: Path) -> "Vignette":
        return cls(yamlio.load(path), path)

    def get(self, key: str, default: Any = None) -> Any:
        return self.data.get(key, default)

    @property
    def id(self) -> str:
        return str(self.data.get("id", ""))

    def title(self, lang: str) -> str:
        value = self.data.get("title")
        return str(value.get(lang, "") or "") if isinstance(value, dict) else str(value or "")

    def text(self, lang: str) -> str:
        value = self.data.get("text")
        return str(value.get(lang, "") or "") if isinstance(value, dict) else ""

    def code(self, lang: str) -> str:
        value = self.data.get("code")
        return str(value.get(lang, "") or "") if isinstance(value, dict) else str(value or "")

    @property
    def time_seconds(self) -> int:
        value = self.data.get("time_seconds")
        return value if isinstance(value, int) and not isinstance(value, bool) else 0

    @property
    def images(self) -> list[str]:
        many = self.data.get("images")
        if isinstance(many, list):
            return [str(name) for name in many if name]
        one = self.data.get("image")
        return [str(one)] if one else []

    @property
    def image_columns(self) -> int:
        value = self.data.get("image_columns")
        return value if isinstance(value, int) and not isinstance(value, bool) and value > 0 else 1

    def changed_on_disk(self) -> bool:
        if self.path is None or self._mtime_ns is None:
            return False
        return not self.path.exists() or self.path.stat().st_mtime_ns != self._mtime_ns

    def save(self, path: Path | None = None, force: bool = False) -> None:
        target = path or self.path
        if target is None:
            raise ValueError("no file to save the vignette to")
        if not force and target == self.path and self.changed_on_disk():
            raise ConflictError(f"{target} changed on disk since it was loaded")
        target.parent.mkdir(parents=True, exist_ok=True)
        yamlio.dump(self.data, target)
        self.path = target
        self._mtime_ns = target.stat().st_mtime_ns


def insert_field(data: CommentedMap, key: str, value) -> None:
    """Put a new field where it belongs in the usual order."""
    rank = FIELD_ORDER.index(key)
    position = len(data)
    for i, existing in enumerate(data):
        if existing in FIELD_ORDER and FIELD_ORDER.index(existing) > rank:
            position = i
            break
    data.insert(position, key, value)


def template(vid: str, languages: list[str], title: str = "", author: str = "", lang: str = "") -> CommentedMap:
    """An empty vignette, ready to be filled in; the title, when given, in the language it was typed in."""
    texts = lambda: CommentedMap((code, "") for code in languages)  # noqa: E731
    data = CommentedMap(id=vid)
    data["title"] = texts()
    data["title"][lang if lang in languages else languages[0]] = title.strip()
    data["title"].fa.set_flow_style()
    data["time_seconds"] = DEFAULT_SECONDS
    if author:
        data["created_by"] = author
        data["created_at"] = today()
    data["text"] = texts()
    return data
