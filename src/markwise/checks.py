"""Rules every question of a pool has to follow."""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import asdict, dataclass, field
from pathlib import Path

from . import formulas
from .pool import Pool
from .question import LABEL_ID, LEVELS, STATUSES, TYPES, Question

ERROR, WARNING, NOTE = "error", "warning", "note"

# An option this many times longer than the average of the others may give the answer away.
LENGTH_FACTOR = 1.8
LENGTH_MIN_CHARS = 25
QUIZ_MIN_OPTIONS = 2  # a question only for quizzes: a choice needs two options at least
MAX_LABELS = 12  # markers in one figure: more fit neither the figure nor the page


@dataclass
class Finding:
    severity: str
    question: str | None
    message: str
    path: str | None = None
    code: str = ""  # names the rule, so that the interface can say it in the person's language
    params: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return asdict(self)


def _texts(value, languages: list[str]) -> list[str]:
    """Languages missing or empty in a {lang: text} mapping."""
    if not isinstance(value, dict):
        return list(languages)
    return [lang for lang in languages if not str(value.get(lang) or "").strip()]


def check_question(q: Question, pool: Pool) -> list[Finding]:
    s = pool.settings
    out: list[Finding] = []

    def add(severity: str, code: str, message: str, **params) -> None:
        out.append(Finding(severity, q.id or q.path.stem, message, str(q.path), code,
                           {k: str(v) for k, v in params.items()}))

    for key in ("id", "concept", "type", "level", "status", "stem"):
        if q.get(key) is None:
            add(ERROR, "field_missing", f"field '{key}' is missing", field=key)
    if q.path is not None:
        if q.id and q.id != q.path.stem:
            add(ERROR, "id_file", f"id '{q.id}' differs from the file name '{q.path.stem}'", id=q.id, file=q.path.stem)
        if q.concept and q.concept != q.path.parent.name:
            add(ERROR, "concept_folder", f"concept '{q.concept}' differs from the folder '{q.path.parent.name}'",
                concept=q.concept, folder=q.path.parent.name)
    if q.concept and s.concepts is not None and q.concept not in s.concepts:
        add(ERROR, "concept_unlisted", f"concept '{q.concept}' is not listed in pool.toml", concept=q.concept)
    if q.get("type") is not None and q.type not in TYPES:
        add(ERROR, "type_invalid", f"type '{q.type}' is not one of {', '.join(TYPES)}", value=q.type)
    if q.get("level") is not None and q.level not in LEVELS:
        add(ERROR, "level_invalid", f"level '{q.level}' is not one of {', '.join(LEVELS)}", value=q.level)
    if "status" in q.data and q.status not in STATUSES:
        add(ERROR, "status_invalid", f"status '{q.status}' is not one of {', '.join(STATUSES)}", value=q.status)
    if "quiz" in q.data and not isinstance(q.data["quiz"], bool):
        add(ERROR, "quiz_bool", "quiz must be true or false")
    if "exam" in q.data and not isinstance(q.data["exam"], bool):
        add(ERROR, "exam_bool", "exam must be true or false")
    elif not q.exam and not q.quiz:
        add(ERROR, "no_use", "the question is meant neither for exams nor for quizzes")

    if q.status == "retired":
        return out  # retired questions only need to stay readable

    seconds = q.get("time_seconds")
    if seconds is None:
        add(NOTE, "no_time", "no time for answering is set")
    elif not isinstance(seconds, int) or isinstance(seconds, bool) or not 5 <= seconds <= 3600:
        add(ERROR, "time_invalid", "time_seconds must be a whole number of seconds from 5 to 3600")

    # Formulas: a `$$` left open, or a formula the booklet could not set (unbalanced braces, an open environment).
    texts = [q.data.get(key) for key in ("stem", "expected", "marking_notes", "takeaway")]
    texts += [o.get(key) for o in (q.data.get("options") or []) if isinstance(o, dict) for key in ("text", "feedback")]
    for value in texts:
        for lang, text in (value.items() if isinstance(value, dict) else []):
            pieces = formulas.split(str(text or ""))
            if any(kind == formulas.TEXT and "$$" in piece for kind, piece in pieces):
                add(ERROR, "formula_open", f"a formula set apart with $$ is not closed ({lang})", lang=lang)
            for kind, latex in pieces:
                if kind in (formulas.INLINE, formulas.DISPLAY) and formulas.problems(latex):
                    add(ERROR, "formula_invalid", f"the formula {latex} cannot be read ({lang})",
                        formula=latex if len(latex) <= 40 else latex[:37] + "…", lang=lang)

    missing = _texts(q.data.get("stem"), s.languages)
    if "stem" in q.data and missing:
        add(ERROR, "stem_missing", f"question text missing in {', '.join(missing)}", langs=", ".join(missing))

    code = q.data.get("code")
    if isinstance(code, dict) and (missing := _texts(code, s.languages)):
        add(WARNING, "code_missing", f"code missing in {', '.join(missing)}", langs=", ".join(missing))

    for image in q.images:
        if pool.image_file(image) is None:
            add(ERROR, "image_missing", f"image '{image}' not found in images/", image=image)
    vignette = str(q.data.get("vignette") or "")
    if vignette and not pool.has_vignette(vignette):
        add(ERROR, "vignette_missing", f"vignette '{vignette}' not found in vignettes/", id=vignette)
    columns = q.data.get("image_columns")
    if columns is not None and (not isinstance(columns, int) or isinstance(columns, bool) or not 1 <= columns <= 4):
        add(ERROR, "image_columns", "image_columns must be a number from 1 to 4")

    if q.type in ("single", "multiple"):
        _check_options(q, pool, add)
    elif q.type == "free_text":
        if "half_points" in q.data and not isinstance(q.get("half_points"), bool):
            add(ERROR, "half_points_bool", "half_points must be true or false")
        if missing := _texts(q.get("expected"), s.languages):
            add(WARNING, "expected_missing", f"expected answer missing in {', '.join(missing)}", langs=", ".join(missing))
    elif q.type == "labels":
        _check_labels(q, pool, add)
    return out


def _check_labels(q: Question, pool: Pool, add) -> None:
    """A labelling question: markers as printed in the figure, each with the term expected for it."""
    if "half_points" in q.data and not isinstance(q.get("half_points"), bool):
        add(ERROR, "half_points_bool", "half_points must be true or false")
    if "labels" not in q.data:
        add(ERROR, "field_missing", "field 'labels' is missing", field="labels")
        return
    labels = q.labels
    if not 1 <= len(labels) <= MAX_LABELS:
        add(ERROR, "label_count", f"{len(labels)} markers, allowed are 1 to {MAX_LABELS}", count=len(labels),
            max=MAX_LABELS)
    if not all(isinstance(label, dict) for label in labels):
        add(ERROR, "label_shape", "every marker must be a mapping with id, answer and accept")
        return
    ids = [str(label.get("id") or "") for label in labels]
    bad = [i for i in ids if not re.match(LABEL_ID, i)]
    if bad:
        add(ERROR, "label_id", f"markers are one to three letters or digits, not {', '.join(repr(b) for b in bad)}",
            ids=", ".join(bad) or "''")
    if len(set(ids)) != len(ids):
        add(ERROR, "label_ids", "markers are not unique")
    for label in labels:
        if missing := _texts(label.get("answer"), pool.settings.languages):
            add(ERROR, "label_answer_missing", f"marker {label.get('id')}: term missing in {', '.join(missing)}",
                label=label.get("id"), langs=", ".join(missing))
    if not q.images:
        add(WARNING, "label_figure", "a labelling question needs the figure with its markers")
    if q.quiz:
        add(NOTE, "label_quiz", "quizzes show choice questions only")


def _check_options(q: Question, pool: Pool, add) -> None:
    s = pool.settings
    options = q.options
    if "options" not in q.data:
        add(ERROR, "field_missing", "field 'options' is missing", field="options")
        return
    if not (s.min_options <= len(options) <= s.max_options):
        if not q.exam and QUIZ_MIN_OPTIONS <= len(options) <= s.max_options:
            # The lower bound is the exam rule of § 5 (3) a AT; a question only for quizzes may have fewer.
            add(NOTE, "option_count_quiz", f"{len(options)} options: enough for a quiz, too few for an exam "
                f"(at least {s.min_options})", count=len(options), min=s.min_options)
        else:
            add(ERROR, "option_count", f"{len(options)} options, allowed are {s.min_options} to {s.max_options}",
                count=len(options), min=s.min_options, max=s.max_options)
    ids = [str(o.get("id")) for o in options if isinstance(o, dict)]
    if len(ids) != len(options):
        add(ERROR, "option_shape", "every option must be a mapping with id, correct, text and feedback")
        return
    if len(set(ids)) != len(ids):
        add(ERROR, "option_ids", "option ids are not unique")
    for o in options:
        oid = o.get("id")
        if not isinstance(o.get("correct"), bool):
            add(ERROR, "correct_bool", f"option {oid}: correct must be true or false", option=oid)
        if missing := _texts(o.get("text"), s.languages):
            add(ERROR, "option_text_missing", f"option {oid}: text missing in {', '.join(missing)}",
                option=oid, langs=", ".join(missing))
        # The feedback on an option is optional: an empty one is no finding.

    n_correct = len(q.correct_ids)
    if q.type == "single" and n_correct != 1:
        add(ERROR, "single_correct", f"single choice needs exactly one correct option, has {n_correct}", count=n_correct)
    if q.type == "multiple" and n_correct < 1:
        add(ERROR, "multiple_correct", "multiple choice needs at least one correct option")

    lang = s.languages[0]
    lengths = {str(o.get("id")): len(str((o.get("text") or {}).get(lang, ""))) for o in options}
    for oid, length in lengths.items():
        others = [v for k, v in lengths.items() if k != oid]
        if others and length >= LENGTH_MIN_CHARS and length > LENGTH_FACTOR * (sum(others) / len(others)):
            add(WARNING, "option_long", f"option {oid} is much longer than the others and may give itself away", option=oid)


def check_vignette(v, pool: Pool) -> list[Finding]:
    """What a vignette needs: a title and a text in every language of the pool, its figures, a sensible time."""
    s = pool.settings
    out: list[Finding] = []

    def add(severity: str, code: str, message: str, **params) -> None:
        out.append(Finding(severity, None, message, str(v.path) if v.path else None, code,
                           {"vignette": v.id, **{k: str(val) for k, val in params.items()}}))

    if v.path is not None and v.id != v.path.stem:
        add(ERROR, "id_file", f"id '{v.id}' differs from the file name '{v.path.stem}'", id=v.id, file=v.path.stem)
    if missing := _texts(v.get("title"), s.languages):
        add(WARNING, "vignette_title_missing", f"title missing in {', '.join(missing)}", langs=", ".join(missing))
    if missing := _texts(v.get("text"), s.languages):
        add(ERROR, "vignette_text_missing", f"text missing in {', '.join(missing)}", langs=", ".join(missing))
    seconds = v.get("time_seconds")
    if seconds is not None and (not isinstance(seconds, int) or isinstance(seconds, bool) or not 5 <= seconds <= 3600):
        add(ERROR, "time_invalid", "time_seconds must be a whole number of seconds from 5 to 3600")
    for image in v.images:
        if pool.image_file(image) is None:
            add(ERROR, "image_missing", f"image '{image}' not found in images/", image=image)
    code = v.get("code")
    if isinstance(code, dict) and (missing := _texts(code, s.languages)):
        add(WARNING, "code_missing", f"code missing in {', '.join(missing)}", langs=", ".join(missing))
    for lang, text in (v.get("text").items() if isinstance(v.get("text"), dict) else []):
        for kind, latex in formulas.split(str(text or "")):
            if kind in (formulas.INLINE, formulas.DISPLAY) and formulas.problems(latex):
                add(ERROR, "formula_invalid", f"the formula {latex} cannot be read ({lang})",
                    formula=latex if len(latex) <= 40 else latex[:37] + "…", lang=lang)
    return out


def check_pool(pool: Pool, loaded: tuple | None = None) -> list[Finding]:
    """Check every question; `loaded` is the result of pool.load() when the caller has it already."""
    questions, load_errors = loaded if loaded is not None else pool.load()
    findings = [Finding(ERROR, e.path.stem, e.message, str(e.path), "unreadable") for e in load_errors]
    for q in questions:
        findings.extend(check_question(q, pool))

    by_id: dict[str, list[Question]] = defaultdict(list)
    for q in questions:
        by_id[q.id].append(q)
    for qid, same in by_id.items():
        if qid and len(same) > 1:
            paths = ", ".join(str(q.path) for q in same)
            findings.append(Finding(ERROR, qid, f"id used by {len(same)} files: {paths}", None, "id_duplicate",
                                    {"count": str(len(same))}))

    has_variant = {q.variant_of for q in questions if q.variant_of and q.status != "retired"}
    for q in questions:
        if q.status == "retired":
            continue
        if q.variant_of:
            original = by_id.get(q.variant_of)
            if not original:
                findings.append(Finding(ERROR, q.id, f"variant_of '{q.variant_of}' does not exist", str(q.path),
                                        "variant_missing", {"id": q.variant_of}))
            elif original[0].concept != q.concept:
                findings.append(Finding(ERROR, q.id, f"variant_of '{q.variant_of}' belongs to another concept", str(q.path),
                                        "variant_concept", {"id": q.variant_of}))
            if q.variant_of == q.id:
                findings.append(Finding(ERROR, q.id, "a question cannot be a variant of itself", str(q.path), "variant_self"))
        elif q.quiz and not q.exam and q.type in ("single", "multiple") and q.id not in has_variant:
            findings.append(Finding(NOTE, q.id, "quiz question without an exam variant", str(q.path), "no_variant"))

    known = set(pool.concepts())
    for concept in sorted(known - {q.concept for q in questions}):
        findings.append(Finding(NOTE, None, f"concept '{concept}' has no questions", None, "concept_empty",
                                {"concept": concept}))
    return findings


def check_vignettes(pool: Pool) -> list[Finding]:
    """Check every vignette of the pool; a file that cannot be read is an error of its own."""
    found, errors = pool.load_vignettes()
    findings = [Finding(ERROR, None, e.message, str(e.path), "unreadable", {"vignette": e.path.stem}) for e in errors]
    for v in found.values():
        findings.extend(check_vignette(v, pool))
    return findings


def summarize(findings: list[Finding]) -> dict[str, int]:
    counts = {ERROR: 0, WARNING: 0, NOTE: 0}
    for f in findings:
        counts[f.severity] += 1
    return counts
