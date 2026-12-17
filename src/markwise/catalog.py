"""The questions of one or more pools as rows for lists and searches, shared by the app window and the command line."""

from __future__ import annotations

import base64
from collections import defaultdict
from pathlib import Path
from ruamel.yaml.comments import CommentedMap, CommentedSeq

from .checks import ERROR, NOTE, WARNING, Finding, check_pool, check_question, check_vignette
from .pool import Pool
from .question import INHERITED, Question


def plain(value):
    """A YAML value as plain Python data, for JSON."""
    if isinstance(value, (CommentedMap, dict)):
        return {str(k): plain(v) for k, v in value.items()}
    if isinstance(value, (CommentedSeq, list)):
        return [plain(v) for v in value]
    if isinstance(value, (str, int, float, bool)) or value is None:
        return str(value) if isinstance(value, str) else value
    return str(value)


def data_url(path: Path) -> str:
    """An image as a data URL, because the window cannot load files from the pool folder directly."""
    kind = {".svg": "svg+xml", ".jpg": "jpeg", ".jpeg": "jpeg"}.get(path.suffix.lower(), path.suffix.lower().lstrip("."))
    return f"data:image/{kind};base64," + base64.b64encode(path.read_bytes()).decode()


def _text(value, lang: str, fallback: list[str]) -> str:
    """A {lang: text} value in the wanted language, else in the first language that has it."""
    if not isinstance(value, dict):
        return str(value or "")
    for code in [lang, *fallback]:
        if str(value.get(code) or "").strip():
            return str(value[code])
    return ""


def _search_text(q: Question, *extra: str) -> str:
    parts = [q.id, q.concept, *extra]
    stem = q.get("stem")
    if isinstance(stem, dict):
        parts.extend(str(v) for v in stem.values())
    code = q.get("code")
    parts.extend(str(v) for v in code.values()) if isinstance(code, dict) else parts.append(str(code or ""))
    parts.append(str(q.get("coverage") or ""))
    for option in q.options:
        if isinstance(option, dict):
            for key in ("text", "feedback"):
                if isinstance(option.get(key), dict):
                    parts.extend(str(v) for v in option[key].values())
    return " ".join(parts).lower()


def rows(pool: Pool, lang: str = "de") -> list[dict]:
    """One row per question of the pool, with its findings counted."""
    questions, load_errors = pool.load()
    findings = check_pool(pool, (questions, load_errors))
    counts: dict[str, dict[str, int]] = defaultdict(lambda: {ERROR: 0, WARNING: 0, NOTE: 0})
    for f in findings:
        if f.question:
            counts[f.question][f.severity] += 1
    variants = defaultdict(list)
    for q in questions:
        if q.variant_of:
            variants[q.variant_of].append(q.id)
    languages = pool.settings.languages
    names = {c["id"]: c["name"] for c in pool.concept_info()}
    found, _ = pool.load_vignettes()
    titles = {vid: vignette_title(v, lang, languages) for vid, v in found.items()}
    result = []
    for q in questions:
        result.append({
            "id": q.id,
            "pool": str(pool.root),
            "pool_name": pool.settings.name,
            "concept": q.concept,
            "concept_name": names.get(q.concept, q.concept),
            "type": q.type,
            "level": q.level,
            "time_seconds": q.get("time_seconds"),
            "status": q.status,
            "released_by": [str(r) for r in q.data.get("released_by") or []],
            "exam": q.exam,
            "quiz": q.quiz,
            "variant_of": q.variant_of,
            "vignette": str(q.get("vignette") or "") or None,
            "vignette_title": titles.get(str(q.get("vignette") or ""), str(q.get("vignette") or "")) or None,
            "modified": q.path.stat().st_mtime,
            "variants": variants.get(q.id, []),
            "stem": _text(q.get("stem"), lang, languages),
            # the text in each language that has one, for pages that show another language than the interface
            "stems": {code: str(q.get("stem")[code]) for code in languages
                      if isinstance(q.get("stem"), dict) and str(q.get("stem").get(code) or "").strip()},
            "options": len(q.options),
            "errors": counts[q.id][ERROR],
            "warnings": counts[q.id][WARNING],
            "path": str(q.path),
            "search": _search_text(q, names.get(q.concept, "")),
        })
    for e in load_errors:
        result.append({
            "id": e.path.stem, "pool": str(pool.root), "pool_name": pool.settings.name,
            "concept": e.path.parent.name, "concept_name": e.path.parent.name, "type": "", "level": "", "status": "", "exam": False, "quiz": False,
            "modified": e.path.stat().st_mtime,
            "variant_of": None, "variants": [], "stem": "", "options": 0, "errors": 1, "warnings": 0,
            "path": str(e.path), "search": e.path.stem.lower(), "unreadable": e.message,
        })
    return result


def concept_overview(pool: Pool, lang: str = "de") -> list[dict]:
    """Every concept of the pool with its name, description and what its questions are like."""
    by_concept: dict[str, list[dict]] = defaultdict(list)
    for row in rows(pool, lang):
        by_concept[row["concept"]].append(row)
    result = []
    for concept in pool.concept_info():
        items = [r for r in by_concept.get(concept["id"], []) if r["status"] != "retired"]
        count = lambda key, value: sum(1 for r in items if r[key] == value)  # noqa: E731
        result.append({
            **concept,
            "pool": str(pool.root),
            "pool_name": pool.settings.name,
            "questions": len(items),
            "retired": len(by_concept.get(concept["id"], [])) - len(items),
            "levels": {v: count("level", v) for v in ("remember", "understand", "apply")},
            "types": {v: count("type", v) for v in ("single", "multiple", "free_text", "labels")},
            "statuses": {v: count("status", v) for v in ("draft", "released", "piloted")},
            "quiz": sum(1 for r in items if r["quiz"]),
            "exam": sum(1 for r in items if r["exam"]),
            "both": sum(1 for r in items if r["quiz"] and r["exam"]),
            "without_variant": sum(1 for r in items if r["quiz"] and not r["exam"] and r["type"] in ("single", "multiple")
                                   and not r["variants"]),
            "with_errors": sum(1 for r in items if r["errors"]),
            "with_warnings": sum(1 for r in items if r["warnings"] and not r["errors"]),
        })
    return result


def matches(row: dict, search: str) -> bool:
    """Every word of the search must occur somewhere in the question."""
    return all(word in row["search"] for word in search.lower().split())


def variant_findings(q: Question, pool: Pool) -> list[Finding]:
    """The checks of check_pool that concern a single exam variant, without reading the whole pool."""
    if not q.variant_of or q.status == "retired":
        return []
    out = []
    original = list(pool.questions_dir.glob(f"*/{q.variant_of}.yaml"))
    if not original:
        out.append(Finding(ERROR, q.id, f"variant_of '{q.variant_of}' does not exist", str(q.path),
                           "variant_missing", {"id": q.variant_of}))
    elif original[0].parent.name != q.concept:
        out.append(Finding(ERROR, q.id, f"variant_of '{q.variant_of}' belongs to another concept", str(q.path),
                           "variant_concept", {"id": q.variant_of}))
    return out


def detail(pool: Pool, qid: str) -> dict:
    """Everything about one question for the preview and the editor, with its findings and file time."""
    question = pool.find(qid)
    findings = [f.to_dict() for f in check_question(question, pool) + variant_findings(question, pool)]
    figures = []
    for name in question.images:
        found = pool.image_file(name)
        figures.append({"name": name, "data": data_url(found) if found else None})
    concept = next((c for c in pool.concept_info() if c["id"] == question.concept), None)
    return {
        "id": question.id,
        "concept_name": concept["name"] if concept else question.concept,
        "concept_description": concept["description"] if concept else "",
        "pool": str(pool.root),
        "pool_name": pool.settings.name,
        "languages": pool.settings.languages,
        "path": str(question.path),
        # As text: nanoseconds exceed the integers JavaScript can hold exactly.
        "mtime_ns": str(question.path.stat().st_mtime_ns),
        "modified": question.path.stat().st_mtime,
        "data": plain(question.data),
        # For a variant: the parent's settings it can inherit (used where it sets none of its own), and the parent.
        "inherited": plain({key: question.parent.data[key] for key in INHERITED if key in question.parent.data})
                     if question.variant_of and question.parent is not None else {},
        "parent": {"id": question.parent.id, "stem": _text(question.parent.get("stem"), "de", pool.settings.languages)}
                  if question.variant_of and question.parent is not None else None,
        "findings": findings,
        "figures": figures,
        "image_columns": question.image_columns,
        "vignette": _vignette_view(pool, str(question.get("vignette") or "")),
        "vignettes": [{"id": vid, "title": vignette_title(v, "de", pool.settings.languages)}
                      for vid, v in sorted(pool.load_vignettes()[0].items())],
    }


def vignette_title(v, lang: str, languages: list[str]) -> str:
    """A vignette's title in the language asked for, else in another one, else its identifier."""
    return _text(v.get("title"), lang, languages) or v.id


def _figures_of(pool: Pool, names: list[str]) -> list[dict]:
    return [{"name": name, "data": data_url(found) if (found := pool.image_file(name)) else None} for name in names]


def _vignette_view(pool: Pool, vid: str) -> dict | None:
    """What a question's preview shows of its vignette above the question."""
    if not vid:
        return None
    if not pool.has_vignette(vid):
        return {"id": vid, "missing": True}
    v = pool.find_vignette(vid)
    return {"id": vid, "data": plain(v.data), "figures": _figures_of(pool, v.images), "image_columns": v.image_columns}


def vignette_rows(pool: Pool, lang: str = "de", questions: list | None = None) -> list[dict]:
    """One row per vignette of the pool, with the questions that refer to it."""
    if questions is None:
        questions, _ = pool.load()
    found, errors = pool.load_vignettes()
    languages = pool.settings.languages
    refs: dict[str, list[str]] = defaultdict(list)
    for q in questions:
        if q.get("vignette"):
            refs[str(q.get("vignette"))].append(q.id)
    out = []
    for vid, v in sorted(found.items()):
        findings = check_vignette(v, pool)
        text = v.get("text")
        out.append({
            "id": vid, "pool": str(pool.root), "pool_name": pool.settings.name,
            "title": vignette_title(v, lang, languages),
            "titles": {code: str(v.get("title")[code]) for code in languages
                       if isinstance(v.get("title"), dict) and str(v.get("title").get(code) or "").strip()},
            "text": _text(text, lang, languages),
            "time_seconds": v.get("time_seconds"),
            "questions": refs.get(vid, []),
            "errors": sum(1 for f in findings if f.severity == ERROR),
            "warnings": sum(1 for f in findings if f.severity == WARNING),
            "modified": v.path.stat().st_mtime, "path": str(v.path),
            "search": " ".join([vid, *(str(x) for x in (v.get("title") or {}).values()),
                                *(str(x) for x in (text or {}).values())]).lower()
            if isinstance(v.get("title"), dict) and isinstance(text, dict) else vid.lower(),
        })
    for e in errors:
        out.append({"id": e.path.stem, "pool": str(pool.root), "pool_name": pool.settings.name, "title": e.path.stem,
                    "titles": {}, "text": "", "time_seconds": None, "questions": refs.get(e.path.stem, []), "errors": 1,
                    "warnings": 0, "modified": e.path.stat().st_mtime, "path": str(e.path), "search": e.path.stem,
                    "unreadable": e.message})
    return out


def vignette_detail(pool: Pool, vid: str) -> dict:
    """Everything about one vignette for its editor: its fields, figures, findings, questions and file time."""
    v = pool.find_vignette(vid)
    questions = [{"id": q.id, "status": q.status, "stem": _text(q.get("stem"), "de", pool.settings.languages),
                  "stems": plain(q.get("stem")) if isinstance(q.get("stem"), dict) else {}}
                 for q in pool.questions_of_vignette(vid)]
    return {
        "id": vid, "pool": str(pool.root), "pool_name": pool.settings.name, "languages": pool.settings.languages,
        "path": str(v.path), "mtime_ns": str(v.path.stat().st_mtime_ns), "modified": v.path.stat().st_mtime,
        "data": plain(v.data), "figures": _figures_of(pool, v.images), "image_columns": v.image_columns,
        "findings": [f.to_dict() for f in check_vignette(v, pool)],
        "questions": questions,
        # a released question shows this vignette as it is: a change reaches it without a new release
        "released": [q["id"] for q in questions if q["status"] in ("released", "piloted")],
    }
