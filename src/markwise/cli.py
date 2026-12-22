"""Command-line interface. Every command can answer in JSON, so that agents use the same rules as people."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__, assist, catalog, editing, images, lifecycle
from .checks import ERROR, check_pool, check_vignettes, summarize
from .importer import import_pool
from .exam import ExamFrozen
from .module import Module
from .pool import Pool, PoolSettings
from .catalog import plain
from .question import TYPES, ConflictError


def _print_json(data) -> None:
    print(json.dumps(data, ensure_ascii=False, indent=2))


def _count(n: int, word: str) -> str:
    return f"{n} {word}" + ("" if n == 1 else "s")


def cmd_check(args) -> int:
    pool = Pool.open(args.pool)
    findings = check_pool(pool) + check_vignettes(pool)
    counts = summarize(findings)
    if args.json:
        _print_json({"pool": str(pool.root), "counts": counts, "findings": [f.to_dict() for f in findings]})
    else:
        shown = [f for f in findings if args.notes or f.severity != "note"]
        for f in shown:
            print(f"{f.severity:<8} {f.question or f.params.get('vignette') or '-':<10} {f.message}")
        totals = ", ".join(_count(counts[k], k) for k in ("error", "warning", "note"))
        print(f"{pool.settings.name}: {totals}" + ("" if args.notes or not counts["note"] else " (show notes with --notes)"))
    return 1 if counts[ERROR] else 0


def cmd_import(args) -> int:
    report = import_pool(args.source, args.target, update=args.update)
    if args.json:
        _print_json(report.to_dict())
    else:
        for label, items in report.to_dict().items():
            if items:
                print(f"{label.replace('_', ' ')}: {len(items)}")
                if label in ("changed_in_source", "conflicts", "problems"):
                    for item in items:
                        print(f"  {item}")
        if report.changed_in_source:
            print("Run again with --update to take over the changes from the source.")
    return 1 if report.conflicts or report.problems else 0


def cmd_import_quiz(args) -> int:
    from .quiz_import import import_quiz, legacy_levels
    pool = Pool.open(args.pool)
    levels = legacy_levels(args.levels_from) if args.levels_from else {}
    if args.concept and len(args.quiz) > 1:
        print("--concept and --name only go with a single quiz", file=sys.stderr)
        return 2
    reports = [import_quiz(pool, quiz, args.concept, args.name, levels).to_dict() for quiz in args.quiz]
    if args.json:
        _print_json(reports)
    else:
        for r in reports:
            print(f"{r['concept']} (quiz {r['quiz_status'] or 'without status'}): {len(r['created'])} created, "
                  f"{len(r['existing'])} already in the pool")
            for problem in r["problems"]:
                print(f"  {problem}")
    return 1 if any(r["problems"] for r in reports) else 0


def cmd_pool_init(args) -> int:
    pool = Pool.create(args.folder, PoolSettings(name=args.name, languages=args.languages.split(","),
                                                 id_prefix=args.prefix or ""))
    print(json.dumps({"pool": str(pool.root)}) if args.json else f"Pool created in {pool.root}")
    return 0


def cmd_pool_unwrap(args) -> int:
    from .importer import unwrap_pool
    report = unwrap_pool(Pool.open(args.pool), write=args.yes)
    if args.json:
        print(json.dumps(report))
    else:
        print(f"{len(report['questions'])} questions with {report['texts']} texts wrapped by hand"
              + (f"; {report['files']} files rewritten" if args.yes else "; nothing changed (add --yes to rewrite)"))
    return 0


def cmd_pool_languages(args) -> int:
    pool = Pool.open(args.pool)
    if args.languages:
        pool.set_languages([lang.strip() for lang in args.languages.split(",") if lang.strip()])
    print(json.dumps({"languages": pool.settings.languages}) if args.json else ", ".join(pool.settings.languages))
    return 0


FINDINGS = ("errors", "warnings", "none")


def _rows_for(path: str, lang: str) -> list[dict]:
    """Rows of a pool, or of every pool of a module when the folder holds a module.toml."""
    folder = Path(path)
    if (folder / "module.toml").exists() or folder.name == "module.toml":
        module = Module.open(folder)
        return [row for pool in module.open_pools() for row in catalog.rows(pool, lang)]
    return catalog.rows(Pool.open(folder), lang)


def _keep(row: dict, args) -> bool:
    for key in ("concept", "status", "type", "level", "vignette"):
        value = getattr(args, key, None)
        if value and row[key] != value:
            return False
    if args.use == "quiz" and not row["quiz"]:
        return False
    if args.use == "exam" and not row["exam"]:
        return False
    if args.findings == "errors" and not row["errors"]:
        return False
    if args.findings == "warnings" and not row["warnings"]:
        return False
    if args.findings == "none" and (row["errors"] or row["warnings"]):
        return False
    return not args.search or catalog.matches(row, args.search)


def _use(row: dict) -> str:
    return "both" if row["quiz"] and row["exam"] else "quiz" if row["quiz"] else "exam"


def cmd_question_list(args) -> int:
    rows = [row for row in _rows_for(args.pool, args.lang) if _keep(row, args)]
    if args.json:
        _print_json([{k: v for k, v in row.items() if k != "search"} for row in rows])
    else:
        for row in rows:
            marks = ("E" if row["errors"] else "W" if row["warnings"] else " ")
            stem = " ".join(row["stem"].split())
            stem = stem[:70] + ("…" if len(stem) > 70 else "")
            print(f"{marks} {row['id']:<10} {row['type']:<9} {row['level']:<10} {row['status']:<9} "
                  f"{_use(row):<8} {row['concept']:<28} {stem}")
        print(_count(len(rows), "question") + ("  (E = errors, W = warnings; see markwise check)" if any(r["errors"] or r["warnings"] for r in rows) else ""))
    return 0


def cmd_question_show(args) -> int:
    question = Pool.open(args.pool).find(args.id)
    print(question.path.read_text(encoding="utf-8"), end="")
    return 0


def cmd_question_new(args) -> int:
    pool = Pool.open(args.pool)
    if args.vignette and not pool.has_vignette(args.vignette):
        raise KeyError(f"no vignette {args.vignette} in {pool.root}")
    question = pool.new_question(args.concept, args.type)
    if args.vignette:
        question, _ = editing.save(pool, question.id, {"vignette": args.vignette})
    if args.json:
        _print_json(question.summary())
    else:
        print(f"{question.id} created: {question.path}")
    return 0


def _value_of(args) -> str:
    """The value as typed, or, with --from-file, the text of that file as a string (never read as a number)."""
    if getattr(args, "from_file", False):
        return json.dumps(Path(args.value).read_text(encoding="utf-8").rstrip("\n"), ensure_ascii=False)
    return args.value


def cmd_question_set(args) -> int:
    pool = Pool.open(args.pool)
    question, changed = editing.set_field(pool, args.id, args.field, _value_of(args))
    findings = [f for f in editing.check_fields(pool, args.id, {}) if f["severity"] != "note"]
    if args.json:
        _print_json({"id": question.id, "changed": changed, "status": question.status, "findings": findings})
    else:
        print(f"{question.id} {'changed' if changed else 'unchanged'}; status {question.status}")
        for f in findings:
            print(f"  {f['severity']:<8} {f['message']}")
    return 1 if any(f["severity"] == "error" for f in findings) else 0


def _lifecycle(args, step, *extra) -> int:
    pool = Pool.open(args.pool)
    question = step(pool, args.id, *extra)
    reviewers = ", ".join(str(r) for r in question.data.get("released_by") or [])
    if args.json:
        _print_json({"id": question.id, "status": question.status, "released_by": reviewers.split(", ") if reviewers else [],
                     "path": str(question.path)})
    else:
        print(f"{question.id}: {question.status}" + (f", released by {reviewers}" if reviewers else ""))
    return 0


def cmd_question_release(args) -> int:
    return _lifecycle(args, lifecycle.release, args.by)


def cmd_question_withdraw(args) -> int:
    return _lifecycle(args, lifecycle.withdraw, args.by)


def cmd_question_variant(args) -> int:
    return _lifecycle(args, lifecycle.create_variant, args.by)


def cmd_question_retire(args) -> int:
    return _lifecycle(args, lifecycle.retire)


def cmd_question_restore(args) -> int:
    return _lifecycle(args, lifecycle.restore)


def cmd_question_move(args) -> int:
    moved = editing.move_to_concept(Pool.open(args.pool), args.id, args.concept)
    if args.json:
        _print_json([{"id": q.id, "concept": q.concept, "path": str(q.path)} for q in moved])
    else:
        for q in moved:
            print(f"{q.id}: {q.concept} ({q.path})")
    return 0


def cmd_question_delete(args) -> int:
    if not args.yes:
        print("Deleting needs --yes. A question that is not a draft, or was in an exam, is retired instead.",
              file=sys.stderr)
        return 2
    result = lifecycle.delete(Pool.open(args.pool), args.id, args.variants, args.used_in_exam)
    if args.json:
        print(json.dumps(result))
    else:
        print(f"{args.id} {result['outcome']}")
        for v in result["variants"]:
            print(f"{v['id']} {v['outcome']}" + (f", now {v['new_id']}" if v.get("new_id") else ""))
    return 0


def cmd_concept_list(args) -> int:
    pool = Pool.open(args.pool)
    counts: dict[str, int] = {}
    for path in pool.question_files():
        counts[path.parent.name] = counts.get(path.parent.name, 0) + 1
    concepts = [{**c, "questions": counts.get(c["id"], 0)} for c in pool.concept_info()]
    if args.json:
        _print_json(concepts)
    else:
        for c in concepts:
            name = c["name"] if c["named"] else f"{c['name']} (no name yet)"
            print(f"{c['id']:<32} {c['questions']:>4}  {name}" + (f" — {c['description']}" if c["description"] else ""))
    return 0


def cmd_concept_add(args) -> int:
    pool = Pool.open(args.pool)
    cid = pool.add_concept(args.name, args.description or "")
    print(json.dumps({"id": cid}) if args.json else f"Concept {args.name!r} added as {cid}")
    return 0


def cmd_concept_edit(args) -> int:
    pool = Pool.open(args.pool)
    pool.update_concept(args.id, args.name, args.description)
    info = next(c for c in pool.concept_info() if c["id"] == args.id)
    print(json.dumps(info, ensure_ascii=False) if args.json else f"{args.id}: {info['name']}")
    return 0


def cmd_concept_delete(args) -> int:
    Pool.open(args.pool).delete_concept(args.id)
    print(json.dumps({"deleted": args.id}) if args.json else f"Concept {args.id} deleted")
    return 0


def _vignette_rows(path: str, lang: str) -> list[dict]:
    folder = Path(path)
    if (folder / "module.toml").exists() or folder.name == "module.toml":
        return [row for pool in Module.open(folder).open_pools() for row in catalog.vignette_rows(pool, lang)]
    return catalog.vignette_rows(Pool.open(folder), lang)


def cmd_vignette_list(args) -> int:
    rows = [r for r in _vignette_rows(args.pool, args.lang) if not args.search or args.search.lower() in r["search"]]
    if args.json:
        _print_json([{k: v for k, v in r.items() if k not in ("search", "modified")} for r in rows])
    else:
        for r in rows:
            marks = "E" if r["errors"] else "W" if r["warnings"] else " "
            print(f"{marks} {r['id']:<14} {_count(len(r['questions']), 'question'):>13}  {r['title']}")
        print(_count(len(rows), "vignette"))
    return 0


def cmd_vignette_show(args) -> int:
    vignette = Pool.open(args.pool).find_vignette(args.id)
    print(vignette.path.read_text(encoding="utf-8"), end="")
    return 0


def _vignette_answer(pool: Pool, vid: str, changed: bool | None = None) -> dict:
    detail = catalog.vignette_detail(pool, vid)
    answer = {"id": vid, "path": str(pool.vignette_path(vid)), "questions": [q["id"] for q in detail["questions"]],
              "findings": [f for f in detail["findings"] if f["severity"] != "note"]}
    return answer if changed is None else {"changed": changed, **answer}


def _print_vignette(answer: dict, verb: str) -> int:
    if not verb:
        _print_json(answer)
    else:
        print(f"{answer['id']} {verb}: {answer['path']}")
        for f in answer["findings"]:
            print(f"  {f['severity']:<8} {f['message']}")
    return 1 if any(f["severity"] == "error" for f in answer["findings"]) else 0


def cmd_vignette_new(args) -> int:
    pool = Pool.open(args.pool)
    lang = args.lang or pool.settings.languages[0]
    vignette = pool.new_vignette(args.title or "", lang=lang)
    fields = {}
    if args.text:
        fields["text"] = {**plain(vignette.data.get("text") or {}), lang: args.text}
    if fields:
        editing.save_vignette(pool, vignette.id, fields)
    return _print_vignette(_vignette_answer(pool, vignette.id), "" if args.json else "created")


def cmd_vignette_set(args) -> int:
    from . import vignette as vignettes

    pool = Pool.open(args.pool)
    vignette = pool.find_vignette(args.id)
    raw = _value_of(args)
    try:
        value = json.loads(raw)  # true, false, numbers, lists
    except json.JSONDecodeError:
        value = raw
    parts = args.field.split(".")
    if parts[0] not in vignettes.EDITABLE:
        raise ValueError(f"'{parts[0]}' cannot be changed here (editable: {', '.join(vignettes.EDITABLE)})")
    fields = {k: plain(vignette.data[k]) for k in vignettes.EDITABLE if k in vignette.data}
    if len(parts) == 1:
        fields[parts[0]] = value
    else:
        if not isinstance(fields.get(parts[0]), dict):
            fields[parts[0]] = {}  # a code given as one text becomes one per language
        target = fields[parts[0]]
        for part in parts[1:-1]:
            target = target.setdefault(part, {})
        target[parts[-1]] = value
    _, changed = editing.save_vignette(pool, args.id, fields)
    answer = _vignette_answer(pool, args.id, changed)
    return _print_vignette(answer, "" if args.json else ("changed" if changed else "unchanged"))


def cmd_vignette_delete(args) -> int:
    Pool.open(args.pool).delete_vignette(args.id)
    print(json.dumps({"deleted": args.id}) if args.json else f"Vignette {args.id} deleted")
    return 0


def _image_rows(path: str) -> list[dict]:
    folder = Path(path)
    if (folder / "module.toml").exists() or folder.name == "module.toml":
        return [row for pool in Module.open(folder).open_pools() for row in images.rows(pool)]
    return images.rows(Pool.open(folder))


def cmd_image_list(args) -> int:
    rows = [r for r in _image_rows(args.pool)
            if (not args.search or args.search.lower() in r["name"])
            and (args.unused is False or not r["used_by"]) and (args.missing is False or r["missing"])]
    if args.json:
        _print_json([{k: v for k, v in r.items() if k != "modified"} for r in rows])
    else:
        for r in rows:
            used = ", ".join(u["id"] for u in r["used_by"]) or "unused"
            print(f"{'!' if r['missing'] else ' '} {r['name']:<32} {'/'.join(r['files']) or 'missing':<14} {used}")
        print(_count(len(rows), "image") + ("  (! = no file)" if any(r["missing"] for r in rows) else ""))
    return 1 if any(r["missing"] for r in rows) else 0


def cmd_image_add(args) -> int:
    pool = Pool.open(args.pool)
    known = set(pool.image_names())
    name = pool.add_image(args.file)
    existing = name in known  # the same picture was there already: it keeps its name
    if args.name and not existing and args.name != name:
        name, _ = images.rename(pool, name, args.name)
    answer = {"name": name, "files": [p.name for p in images.files_of(pool, name)], "existing": existing}
    print(json.dumps(answer) if args.json else f"{name} {'is there already' if existing else 'added'}")
    return 0


def cmd_image_rename(args) -> int:
    name, changed = images.rename(Pool.open(args.pool), args.name, args.new)
    print(json.dumps({"name": name, "changed": changed}) if args.json
          else f"{args.name} is now {name}; {_count(len(changed), 'file')} changed")
    return 0


def cmd_image_replace(args) -> int:
    files = images.replace(Pool.open(args.pool), args.name, args.file)
    print(json.dumps({"name": args.name, "files": files}) if args.json else f"{args.name} replaced: {', '.join(files)}")
    return 0


def cmd_image_delete(args) -> int:
    files = images.delete(Pool.open(args.pool), args.name)
    print(json.dumps({"deleted": files}) if args.json else f"{args.name} deleted")
    return 0


def cmd_llm_key(args) -> int:
    import getpass
    if args.from_env and not assist.env_key():
        raise ValueError(f"{assist.ENV_VAR} is not set")
    key = assist.env_key() if args.from_env else args.key or getpass.getpass("OpenAI API key (not shown): ")
    models = assist.list_models(key.strip())
    assist.set_key(key.strip())
    print(json.dumps({"stored": True, "models": len(models)}) if args.json
          else f"Key stored in the Windows credential store; {len(models)} models available")
    return 0


def cmd_llm_models(args) -> int:
    models = assist.list_models()
    print(json.dumps(models) if args.json else "\n".join(models))
    return 0


def cmd_llm_use(args) -> int:
    from . import settings as user_settings
    current = user_settings.load()
    current.update({"llm_enabled": not args.off, **({"llm_model": args.model} if args.model else {})})
    user_settings.save(current)
    state = "off" if args.off else f"on, model {current.llm_model or '(none chosen)'}"
    print(json.dumps({"enabled": current.llm_enabled, "model": current.llm_model}) if args.json else f"Language model {state}")
    return 0


def _model_fields(pool: Pool, qid: str) -> dict:
    """A question as the language model sees it: for a variant, with the settings it inherits filled in."""
    from .catalog import plain
    question = pool.find(qid)
    return {**plain(question.data), **plain(question.inherited())}


def _print_changes(answer: dict) -> None:
    for finding in answer["findings"] or [{"about": "question", "text": "(nothing to report)"}]:
        print(f"- [{finding['about']}] {finding['text']}")
    for change in answer["changes"]:
        print(f"\n{change['field']} ({change['lang']}):\n  before: {change['before']}\n  after:  {change['text']}")


def cmd_assist_review(args) -> int:
    pool = Pool.open(args.pool)
    lang = args.lang or pool.settings.languages[0]
    fields = _model_fields(pool, args.id)
    known = catalog.detail(pool, args.id)["findings"]
    answer = assist.review(fields, pool.settings.languages, lang, "de", pool.settings.min_options,
                           assist.figures_for_model(pool, fields), known)
    if args.json:
        _print_json(answer)
    else:
        _print_changes(answer)
        if answer["level"]:
            print(f"\nlevel: {answer['level']['before'] or '(none)'} -> {answer['level']['proposed']}")
        for i, option in enumerate(answer["new_options"], 1):
            print(f"\nnew option {i}:")
            for code in pool.settings.languages:
                print(f"  [{code}] {option['text'].get(code, '')}\n       {option['feedback'].get(code, '')}")
            print(f"  misconception: {option['misconception']}")
    return 0


def cmd_assist_numbers(args) -> int:
    pool = Pool.open(args.pool)
    fields = _model_fields(pool, args.id)
    answer = assist.vary_numbers(fields, pool.settings.languages, "de", assist.figures_for_model(pool, fields))
    if args.json:
        _print_json(answer)
    else:
        print(f"Calculation:\n{answer['calculation']}\n")
        _print_changes(answer)
    return 0


def cmd_module_init(args) -> int:
    module = Module.create(args.folder, args.name, args.short_name, pools=args.pool or [], name_en=args.name_en or "")
    print(json.dumps({"module": str(module.root)}) if args.json else f"Module created in {module.root}")
    return 0


def cmd_exam_new(args) -> int:
    from .exam import Exam
    exam = Exam.create(Module.open(args.module), args.title, args.date, args.lang, args.answers)
    print(json.dumps({"exam": str(exam.root)}) if args.json else f"Exam created in {exam.root}")
    return 0


def _exam_report(exam) -> dict:
    from .draw import blueprint_counts
    from . import participants
    module = Module.around(exam.root)
    counts = blueprint_counts(exam, module)
    return {"title": exam.title, "date": exam.date, "semester": exam.semester, "language": exam.language,
            "answers": exam.answers, "examiners": exam.examiners, "points": exam.total_points(),
            "duration": exam.duration, "shuffle": exam.shuffle, "spares": exam.spares,
            "frozen": {"at": exam.frozen.at, "by": exam.frozen.by} if exam.frozen else None,
            "participants": len(participants.load(exam)),
            "blueprint": [{**row.to_toml(), **count} for row, count in zip(exam.blueprint, counts)],
            "questions": [{"pool": q.pool, "id": q.id, "points": q.points} for q in exam.questions],
            "sections": [{"id": s.id, "title": s.title, "note": s.note, "before": s.before,
                          "concepts": [{"pool": pool, "concept": concept} for pool, concept in s.concepts],
                          "points": exam.section_points(s)} for s in exam.sections],
            "vignettes": [{"pool": v.pool, "id": v.id, "before": v.before} for v in exam.vignettes],
            "findings": [f.to_dict() for f in exam.check(module)]}


def cmd_exam_show(args) -> int:
    from .exam import Exam
    report = _exam_report(Exam.open(args.exam))
    if args.json:
        _print_json(report)
    else:
        print(f"{report['title']}, {report['date']} ({report['semester']}), {report['language']}, answers: {report['answers']}")
        extras = [f"{report['duration']} minutes" if report["duration"] else "", f"shuffle: {report['shuffle']}",
                  f"{report['participants']} participants, {report['spares']} spares" if report["participants"] else "",
                  f"frozen {report['frozen']['at']} by {report['frozen']['by']}" if report["frozen"] else ""]
        print("  " + ", ".join(e for e in extras if e))
        for n, row in enumerate(report["blueprint"], 1):
            level = f" ({row['level']})" if row.get("level") else ""
            points = f", {row['points']:g} points each" if row.get("points") else ""
            print(f"  blueprint {n}: {row['count']} x {row['concept']}{level}{points}: has {row['has']}, "
                  f"pool offers {row['available']}")
        starts = {}
        for s in report["sections"]:
            starts.setdefault(s["before"], []).append(s)
        scenes = {}
        for v in report["vignettes"]:
            scenes.setdefault(v["before"], []).append(v)
        for i, q in enumerate(report["questions"]):
            for s in starts.pop(i, []):
                about = f", concept {s['concept']}" if s["concept"] else ""
                print(f"  {s['title'] or '(no title)'}  [{s['id']}{about}, {s['points']:g} points]")
            for v in scenes.pop(i, []):
                print(f"      vignette {v['id']}")
            print(f"  {i + 1:>2}. {q['id']:<12} {q['points']:>5g} points  ({q['pool']})")
        for rest in starts.values():
            for s in rest:
                print(f"  {s['title'] or '(no title)'}  [{s['id']}, no questions]")
        print(f"  {len(report['questions'])} questions, {report['points']:g} points")
        for f in report["findings"]:
            print(f"  {f['severity']:<8} {f['question'] or '-':<10} {f['message']}")
    return 1 if any(f["severity"] == "error" for f in report["findings"]) else 0


def cmd_exam_add(args) -> int:
    from .exam import Exam
    exam = Exam.open(args.exam)
    entry = exam.add(Module.around(exam.root), args.pool, args.id, args.points)
    exam.save()
    print(json.dumps({"id": entry.id, "points": entry.points}) if args.json else f"{entry.id} added with {entry.points:g} points")
    return 0


def cmd_exam_rename(args) -> int:
    from .exam import Exam
    exam = Exam.open(args.exam)
    exam.rename(Module.around(exam.root), args.title or exam.title, args.date or exam.date)
    print(json.dumps({"exam": str(exam.root)}) if args.json else f"Exam now in {exam.root}")
    return 0


def cmd_exam_section(args) -> int:
    from .exam import Exam, ExamQuestion, ExamSection
    exam = Exam.open(args.exam)
    items = exam.flat()
    if args.remove:
        if not any(isinstance(i, ExamSection) and i.id == args.remove for i in items):
            raise KeyError(f"the exam has no section {args.remove}")
        exam.set_flat([i for i in items if not (isinstance(i, ExamSection) and i.id == args.remove)])
        exam.save()
        print(json.dumps({"removed": args.remove}) if args.json else f"section {args.remove} removed")
        return 0
    if not args.title:
        raise ValueError("a new section needs --title")
    module = Module.around(exam.root)
    pool = exam.pool_ref(module, args.pool) if args.pool else (module.pools[0] if args.concept and module.pools else "")
    section = ExamSection(exam.new_section_id(), args.title, args.note or "",
                          concepts=[(pool, c) for c in dict.fromkeys(args.concept or [])])
    if args.before:
        at = next((n for n, i in enumerate(items) if isinstance(i, ExamQuestion) and i.id == args.before), None)
        if at is None:
            raise KeyError(f"{args.before} is not in the exam")
        items.insert(at, section)
    else:
        items.append(section)
    exam.set_flat(items)
    exam.save()
    print(json.dumps({"section": section.id}) if args.json else f"section {section.id} added")
    return 0


def cmd_exam_remove(args) -> int:
    from .exam import Exam, ExamQuestion
    exam = Exam.open(args.exam)
    before = len(exam.questions)
    exam.set_flat([item for item in exam.flat() if not (isinstance(item, ExamQuestion) and item.id == args.id)])
    if len(exam.questions) == before:
        raise KeyError(f"{args.id} is not in the exam")
    exam.save()
    print(json.dumps({"removed": args.id}) if args.json else f"{args.id} removed")
    return 0


def cmd_exam_settings(args) -> int:
    from .exam import Exam
    exam = Exam.open(args.exam)
    exam.ensure_open()
    if args.duration is not None:
        exam.duration = max(0, args.duration)
    if args.shuffle:
        exam.shuffle = args.shuffle
    if args.scoring:
        exam.scoring = args.scoring
    if args.spares is not None:
        exam.spares = max(0, args.spares)
    if args.examiner:
        exam.examiners = [e.strip() for e in args.examiner if e.strip()]
    exam.save()
    print(json.dumps({"duration": exam.duration, "shuffle": exam.shuffle, "scoring": exam.scoring,
                      "spares": exam.spares, "examiners": exam.examiners}) if args.json else
          f"{exam.duration or 'no'} minutes, shuffle {exam.shuffle}, scoring {exam.scoring}, {exam.spares} spares, "
          f"examiners: "
          f"{', '.join(exam.examiners) or '-'}")
    return 0


def cmd_exam_blueprint(args) -> int:
    from .exam import BlueprintRow, Exam
    from .question import LEVELS
    exam = Exam.open(args.exam)
    exam.ensure_open()
    module = Module.around(exam.root)
    if args.clear:
        exam.blueprint = []
    if args.concept:
        if args.level and args.level not in LEVELS:
            raise ValueError(f"unknown level {args.level}; one of {', '.join(LEVELS)}")
        pool = exam.pool_ref(module, args.pool) if args.pool else (module.pools[0] if module.pools else "")
        if not pool:
            raise ValueError("the module has no pool")
        if args.concept not in Pool.open(module.pool_root(pool)).concepts():
            raise KeyError(f"the pool has no concept {args.concept}")
        exam.blueprint.append(BlueprintRow(pool, args.concept, args.count, args.level or "", args.points or 0))
    exam.save()
    rows = [row.to_toml() for row in exam.blueprint]
    if args.json:
        _print_json(rows)
    else:
        for n, row in enumerate(rows, 1):
            print(f"  {n}. {row['count']} x {row['concept']}" + (f" ({row['level']})" if row.get("level") else ""))
    return 0


def cmd_exam_draw(args) -> int:
    import random
    from .draw import draw
    from .exam import Exam
    exam = Exam.open(args.exam)
    report = draw(exam, Module.around(exam.root), random.Random(args.seed) if args.seed is not None else None,
                  avoid_other_exams=not args.allow_other_exams)
    exam.save()
    shortfalls = [{"row": s.row + 1, "concept": exam.blueprint[s.row].concept, "wanted": s.wanted, "found": s.found}
                  for s in report.shortfalls]
    if args.json:
        _print_json({"drawn": report.drawn, "shortfalls": shortfalls})
    else:
        print(f"{report.drawn} questions drawn, {exam.total_points():g} points")
        for s in shortfalls:
            print(f"  row {s['row']} ({s['concept']}): {s['found']} of {s['wanted']}, the pool offers no more")
    return 0


def cmd_exam_redraw(args) -> int:
    from .draw import redraw
    from .exam import Exam
    exam = Exam.open(args.exam)
    index = next((n for n, q in enumerate(exam.questions) if q.id == args.id), None)
    if index is None:
        raise KeyError(f"{args.id} is not in the exam")
    module = Module.around(exam.root)
    new = redraw(exam, module, index)
    if new is None:
        raise ValueError(f"the pool has no other question for the place of {args.id}")
    exam.keep_vignettes_together(module)
    exam.save()
    print(json.dumps({"old": args.id, "new": new.id}) if args.json else f"{args.id} replaced by {new.id}")
    return 0


def cmd_exam_freeze(args) -> int:
    from .exam import Exam
    from .freeze import FreezeError, freeze, unfreeze
    exam = Exam.open(args.exam)
    if args.undo:
        unfreeze(exam)
        print(json.dumps({"frozen": False}) if args.json else "the exam reads its pools again and can be changed")
        return 0
    try:
        report = freeze(exam, Module.around(exam.root), args.by)
    except FreezeError as exc:
        raise ValueError(str(exc)) from None
    print(json.dumps({"frozen": True, "questions": report.questions, "folder": str(exam.root / exam.frozen.folder)})
          if args.json else f"{report.questions} questions frozen into {exam.root / exam.frozen.folder}")
    return 0


def cmd_exam_participants(args) -> int:
    from . import participants
    from .exam import Exam
    exam = Exam.open(args.exam)
    if args.remove:
        participants.remove(exam)
        print(json.dumps({"participants": 0}) if args.json else "participant list removed")
        return 0
    if not args.file:
        people = participants.load(exam)
        if args.json:
            _print_json([{"booklet": p.booklet, "student_number": p.student_number, "name": p.name} for p in people])
        else:
            print(f"{len(people)} participants in {participants.file_of(exam)}")
        return 0
    header, rows = participants.read_table(args.file)
    columns = participants.guess_columns(header)
    for fieldname, value in (("student_number", args.number), ("last_name", args.last_name),
                             ("first_name", args.first_name), ("name", args.name)):
        if value:
            columns[fieldname] = value
    if args.name:
        columns.pop("last_name", None)
        columns.pop("first_name", None)
    try:
        report = participants.import_people(exam, participants.rows_to_people(header, rows, columns))
    except participants.ParticipantError as exc:
        raise ValueError(f"{exc} (columns: {', '.join(header)})") from None
    if args.json:
        _print_json({"total": report.total, "added": report.added, "kept": report.kept, "removed": report.removed,
                     "columns": columns})
    else:
        print(f"{report.total} participants ({report.added} new, {report.kept} kept, {report.removed} no longer listed), "
              f"columns: {', '.join(f'{k}={v}' for k, v in columns.items())}")
    return 0


def cmd_exam_print(args) -> int:
    from .booklet import BookletError, print_exam
    from .exam import Exam
    exam = Exam.open(args.exam)
    if args.anonymous is not None and args.anonymous != exam.anonymous:
        exam.anonymous = args.anonymous
        exam.save()
    if args.split is not None and args.split != exam.booklet_files:
        exam.booklet_files = args.split
        exam.save()
    try:
        printed = print_exam(exam, booklets=args.booklets)
    except BookletError as exc:
        raise ValueError(str(exc)) from None
    if args.json:
        _print_json({"folder": str(printed.folder), "files": [str(p) for p in printed.files],
                     "pages_per_booklet": printed.pages_per_booklet, "booklets": printed.booklets,
                     "singles": str(printed.singles) if printed.singles else None, "single_files": printed.single_files})
    else:
        print(f"{printed.booklets} numbered booklets, {printed.pages_per_booklet} pages each to scan, in {printed.folder}")
        for path in printed.files:
            print(f"  {path.name}")
        if printed.singles:
            print(f"  {printed.singles.name}\\ ({printed.single_files} PDF, one per booklet)")
    return 0


def _scan_report(result: dict) -> None:
    booklets = result["booklets"]
    print(f"{result['pages']} pages read from {_count(len(result['sources']), 'file')}: "
          f"{len(booklets)} of {len(booklets) + len(result['unread'])} booklets, {result['open']} doubtful cases open")
    for problem in result["problems"]:
        where = (f"{problem['file']} p. {problem['page']}" if "page" in problem
                 else problem["file"] if "file" in problem else f"booklet {problem['booklet']}")
        detail = {k: v for k, v in problem.items() if k not in ("code", "file", "page")}
        if problem["code"] == "file_other_exam":  # the whole file: how many pages is enough
            detail["pages"] = len(problem["pages"])
        print(f"  ! {problem['code']} ({where}) {json.dumps(detail, ensure_ascii=False) if detail else ''}".rstrip())


def cmd_exam_scan(args) -> int:
    from . import scans
    from .exam import Exam
    exam = Exam.open(args.exam)
    try:
        if args.forget:
            result = scans.remove_scan(exam, args.forget)
        elif args.files:
            for file in args.files:
                def progress(n, total, name=Path(file).name):
                    if not args.json:
                        print(f"\r{name}: page {n} of {total}", end="", file=sys.stderr, flush=True)
                result = scans.read_scan(exam, file, progress)
                if not args.json:
                    print(file=sys.stderr)
        else:
            result = scans.summary(exam)
    except scans.ScanError as exc:
        raise ValueError(str(exc)) from None
    if args.json:
        _print_json(result)
    else:
        _scan_report(result)
    return 0


def cmd_exam_cases(args) -> int:
    from . import scans
    from .exam import Exam
    cases = scans.summary(Exam.open(args.exam))["cases"]
    if not args.all:
        cases = [c for c in cases if c["decided"] is None]
    if args.json:
        _print_json(cases)
        return 0
    folder = scans.folder_of(Exam.open(args.exam))
    for c in cases:
        what = (f"question {c['question']} box {c['option']}: {c['reason']}" if c["kind"] == "box"
                else f"student number read as '{c['reading']}'" if c["kind"] == "student"
                else f"points of question {c['question']}: ticked '{c['reading']}'")
        decided = f"  -> {c['decided'].get('state', c['decided'].get('value'))}" if c["decided"] else ""
        print(f"{c['key']:<18} page {c['page']}  {what}{decided}")
        if c["crop"]:
            print(f"{'':<18} {folder / c['crop']}")
    if not cases:
        print("no doubtful cases" + ("" if args.all else " open"))
    return 0


def cmd_exam_decide(args) -> int:
    from . import scans
    from .exam import Exam
    if args.value is None and not args.undo:
        raise ValueError("give the decision (ticked, empty, the digits or the points) or --undo")
    try:
        result = scans.decide(Exam.open(args.exam), args.key, None if args.undo else args.value, by=args.by or "")
    except scans.ScanError as exc:
        raise ValueError(str(exc)) from None
    print(json.dumps({"open": result["open"]}) if args.json else f"decided; {result['open']} doubtful cases open")
    return 0


def cmd_exam_grade(args) -> int:
    from . import grading
    from .exam import Exam
    exam = Exam.open(args.exam)
    try:
        if args.strike is not None or args.unstrike is not None:
            grading.strike(exam, args.strike or args.unstrike, args.strike is not None, by=args.by or "")
        if args.default_key:
            grading.set_key(exam, None, by=args.by or "")
        elif args.pass_share is not None or args.mean_less is not None or args.steps:
            key = grading.key_of(exam).to_dict()
            if args.pass_share is not None:
                key["pass_share"] = args.pass_share
            if args.mean_less is not None:
                key["mean_less"] = None if args.mean_less == "off" else args.mean_less
            if args.steps:
                values = args.steps.split(",")
                if len(values) != len(key["steps"]):
                    raise ValueError(f"--steps takes {len(key['steps'])} percentages, for the grades "
                                     f"{', '.join(key['steps'])}")
                key["steps"] = dict(zip(key["steps"], values))
            grading.set_key(exam, key, by=args.by or "")
        result = grading.grade(exam)
        written = grading.write_results(exam) if args.write else None
    except grading.GradingError as exc:
        raise ValueError(str(exc)) from None
    if args.json:
        _print_json({**result, "file": str(written) if written else None})
        return 0
    if not result["final"]:
        open_ = {k: v for k, v in result["pending"].items() if v}
        print(f"PROVISIONAL: {', '.join(f'{k} {v}' for k, v in open_.items()) or 'notes from the scans'}")
    key = result["key"]
    by_mean = "" if key["mean_less"] is None else (f", {100 - key['mean_less']:g} % of the mean "
                                                  f"{result['pass_by_mean']:g}")
    print(f"{result['participants']} participants, maximum {result['maximum']:g} points, mean {result['mean']:g}, "
          f"pass mark {result['pass_mark']:g} ({key['pass_share']:g} % of the maximum {result['pass_by_share']:g}"
          f"{by_mean}), passed {result['passed']}")
    if key["own"]:
        print("the exam's own grading key, not that of section 5 (3) AT: "
              + ", ".join(f"{g} from {t:g} %" for g, t in key["steps"].items()))
    if result["struck"]:
        print(f"struck: {', '.join(str(n) for n in result['struck'])}")
    for a in result["analysis"]:
        if a["flags"] or a["struck"]:
            print(f"  question {a['number']} ({a['id']}): facility {a['rate']}, discrimination {a['discrimination']}, "
                  f"{', '.join(a['flags'])}{' STRUCK' if a['struck'] else ''}")
    print("grades: " + ", ".join(f"{k}: {v}" for k, v in result["scale"].items() if v))
    if written:
        print(f"written: {written}")
    return 0


def cmd_module_show(args) -> int:
    module = Module.open(args.folder)
    data = {
        "name": module.name, "short_name": module.short_name, "name_en": module.name_en,
        "regulations": module.regulations,
        "pools": [{"ref": ref, "name": pool.settings.name, "path": str(pool.root)}
                  for ref, pool in zip(module.pools, module.open_pools())],
        "exams": [str(p) for p in module.exams()],
    }
    if args.json:
        _print_json(data)
    else:
        print(f"{module.name} ({module.short_name}), regulations {module.regulations}")
        if module.name_en:
            print(f"  in English: {module.name_en}")
        for pool in data["pools"]:
            print(f"  pool  {pool['name']}  {pool['path']}")
        for exam in data["exams"]:
            print(f"  exam  {exam}")
    return 0


def cmd_module_set(args) -> int:
    module = Module.open(args.folder)
    module.rename(module.name if args.name is None else args.name,
                  module.short_name if args.short_name is None else args.short_name,
                  module.name_en if args.name_en is None else args.name_en)
    module.save()
    data = {"name": module.name, "short_name": module.short_name, "name_en": module.name_en}
    if args.json:
        _print_json(data)
    else:
        print(f"{module.name} ({module.short_name})" + (f", in English: {module.name_en}" if module.name_en else ""))
    return 0


def cmd_module_add_pool(args) -> int:
    module = Module.open(args.folder)
    module.add_pool(args.pool)
    module.save()
    print(json.dumps({"pools": module.pools}) if args.json else f"{module.name} now draws from: {', '.join(module.pools)}")
    return 0


def cmd_module_remove_pool(args) -> int:
    module = Module.open(args.folder)
    module.remove_pool(args.pool)
    module.save()
    print(json.dumps({"pools": module.pools}) if args.json else f"{module.name} now draws from: {', '.join(module.pools) or 'no pool'}")
    return 0


def cmd_app(args) -> int:
    from .app import run
    run(dev=args.dev, debug=args.debug)
    return 0


def cmd_serve(args) -> int:
    from .app.server import serve
    serve(args.port)
    return 0


def cmd_shortcut(args) -> int:
    from .app import create_shortcut
    link = create_shortcut(Path(args.folder) if args.folder else None)
    print(json.dumps({"shortcut": str(link)}) if args.json else f"Start menu entry created: {link}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="markwise", description="Paper exams from the question pool to the grade.")
    parser.add_argument("--version", action="version", version=f"markwise {__version__}")
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--json", action="store_true", help="answer in JSON")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("check", parents=[common], help="check every question of a pool")
    p.add_argument("pool", help="pool folder or its pool.toml")
    p.add_argument("--notes", action="store_true", help="also list notes, not only errors and warnings")
    p.set_defaults(func=cmd_check)

    p = sub.add_parser("import", parents=[common], help="import a question bank in the earlier YAML format")
    p.add_argument("source", help="pool.toml of the earlier format")
    p.add_argument("target", help="folder of the Markwise pool (created if needed)")
    p.add_argument("--update", action="store_true", help="take over questions that changed in the source")
    p.set_defaults(func=cmd_import)

    p = sub.add_parser("import-quiz", parents=[common],
                       help="import quizzes of the Hands-on Computer Science platform (de.md and en.md per folder)")
    p.add_argument("pool", help="folder of the Markwise pool")
    p.add_argument("quiz", nargs="+", help="quiz folder(s), each with one Markdown file per language")
    p.add_argument("--concept", help="concept of the questions (default: the folder name without -quiz)")
    p.add_argument("--name", help="name of a new concept (default: the quiz title)")
    p.add_argument("--levels-from", help="a question folder of the earlier YAML format to take levels from by id")
    p.set_defaults(func=cmd_import_quiz)

    pool = sub.add_parser("pool", help="create pools and set their languages").add_subparsers(dest="action", required=True)
    p = pool.add_parser("init", parents=[common], help="create an empty pool")
    p.add_argument("folder")
    p.add_argument("--name", required=True)
    p.add_argument("--languages", default="de,en")
    p.add_argument("--prefix", help="prefix of new identifiers (default: made from the name)")
    p.set_defaults(func=cmd_pool_init)
    p = pool.add_parser("unwrap", parents=[common],
                        help="join text lines wrapped by hand into paragraphs, as Markdown reads them")
    p.add_argument("pool")
    p.add_argument("--yes", action="store_true", help="rewrite the files (without it, only count)")
    p.set_defaults(func=cmd_pool_unwrap)
    p = pool.add_parser("languages", parents=[common], help="show or change the languages of a pool")
    p.add_argument("pool")
    p.add_argument("languages", nargs="?", help="comma-separated, for example de,en; without it the languages are shown")
    p.set_defaults(func=cmd_pool_languages)

    question = sub.add_parser("question", help="list, show, create, delete questions").add_subparsers(
        dest="action", required=True)
    p = question.add_parser("list", parents=[common], help="list questions of a pool or of all pools of a module")
    p.add_argument("pool", help="pool folder, or a module folder for all its pools")
    p.add_argument("--search", help="words that must all occur in text, options, feedback or identifier")
    p.add_argument("--findings", choices=FINDINGS, help="only questions with errors, with warnings, or without findings")
    p.add_argument("--lang", default="de", help="language of the question text shown (default de)")
    p.add_argument("--concept")
    p.add_argument("--status")
    p.add_argument("--type", choices=TYPES)
    p.add_argument("--level")
    p.add_argument("--vignette", help="only the questions that refer to this vignette")
    p.add_argument("--use", choices=("exam", "quiz"), help="questions meant for exams, or for quizzes (both count for each)")
    p.set_defaults(func=cmd_question_list)
    p = question.add_parser("show", parents=[common])
    p.add_argument("pool")
    p.add_argument("id")
    p.set_defaults(func=cmd_question_show)
    p = question.add_parser("new", parents=[common], help="create a question from the template of its type")
    p.add_argument("pool")
    p.add_argument("--concept", required=True)
    p.add_argument("--type", choices=TYPES, default="single")
    p.add_argument("--vignette", help="the vignette the question refers to")
    p.set_defaults(func=cmd_question_new)
    p = question.add_parser("set", parents=[common], help="change one field, for example level, stem.de or options.b.correct")
    p.add_argument("pool")
    p.add_argument("id")
    p.add_argument("field", help="dotted path: level, exam, quiz, variant_of, stem.de, code_language, options.b.text.en, options.b.correct …")
    p.add_argument("value", help="the new value; true, false and numbers are understood, everything else is text")
    p.add_argument("--from-file", action="store_true", help="the value is the path of a UTF-8 file whose text is set")
    p.set_defaults(func=cmd_question_set)
    for name, func, text, by in (
        ("release", cmd_question_release, "release a question as examiner (adds you to released_by)", True),
        ("withdraw", cmd_question_withdraw, "take back your release; without any left the question is a draft", True),
        ("variant", cmd_question_variant, "create an exam variant of a quiz question, as a copy to vary", True),
        ("retire", cmd_question_retire, "keep a question but take it out of every new exam", False),
        ("restore", cmd_question_restore, "take a retired question back, as a draft", False),
    ):
        p = question.add_parser(name, parents=[common], help=text)
        p.add_argument("pool")
        p.add_argument("id")
        if by:
            p.add_argument("--by", help="the examiner's name (default: from the settings, else the Windows user)")
        p.set_defaults(func=func)
    p = question.add_parser("move", parents=[common], help="put a question, with its exam variants, under another concept")
    p.add_argument("pool")
    p.add_argument("id")
    p.add_argument("concept", help="the identifier of the concept, as `concept list` shows it")
    p.set_defaults(func=cmd_question_move)
    p = question.add_parser("delete", parents=[common], help="delete a draft, retire anything else")
    p.add_argument("pool")
    p.add_argument("id")
    p.add_argument("--yes", action="store_true", help="confirm")
    p.add_argument("--used-in-exam", action="store_true", help="the question was in an exam: retire it")
    p.add_argument("--variants", choices=lifecycle.VARIANT_CHOICES,
                   help="for a question with variants: delete them too, or detach them as questions of their own")
    p.set_defaults(func=cmd_question_delete)

    concept = sub.add_parser("concept", help="list, add and rename the concepts of a pool").add_subparsers(
        dest="action", required=True)
    p = concept.add_parser("list", parents=[common])
    p.add_argument("pool")
    p.set_defaults(func=cmd_concept_list)
    p = concept.add_parser("add", parents=[common], help="add a concept; its identifier is made from the name")
    p.add_argument("pool")
    p.add_argument("name", help="the name in plain words, for example 'Zahlensysteme und Codes'")
    p.add_argument("--description", help="a short description")
    p.set_defaults(func=cmd_concept_add)
    p = concept.add_parser("edit", parents=[common], help="rename or describe a concept; identifier and folder stay")
    p.add_argument("pool")
    p.add_argument("id")
    p.add_argument("--name")
    p.add_argument("--description")
    p.set_defaults(func=cmd_concept_edit)
    p = concept.add_parser("delete", parents=[common], help="delete a concept that has no questions")
    p.add_argument("pool")
    p.add_argument("id")
    p.set_defaults(func=cmd_concept_delete)

    vignette = sub.add_parser("vignette", help="list, create, change and delete the vignettes of a pool"
                              ).add_subparsers(dest="action", required=True)
    p = vignette.add_parser("list", parents=[common], help="list vignettes of a pool, or of all pools of a module")
    p.add_argument("pool", help="a pool folder, or a module folder for all its pools")
    p.add_argument("--search", help="words in identifier, title or text")
    p.add_argument("--lang", default="de", help="language of the titles shown")
    p.set_defaults(func=cmd_vignette_list)
    p = vignette.add_parser("show", parents=[common], help="print a vignette file")
    p.add_argument("pool")
    p.add_argument("id")
    p.set_defaults(func=cmd_vignette_show)
    p = vignette.add_parser("new", parents=[common], help="create a vignette (<prefix>-vig-001, …)")
    p.add_argument("pool")
    p.add_argument("--title", help="the title in the language of --lang")
    p.add_argument("--text", help="the text in the language of --lang")
    p.add_argument("--lang", help="language of title and text (default: the pool's first language)")
    p.set_defaults(func=cmd_vignette_new)
    p = vignette.add_parser("set", parents=[common], help="change one field, for example title.en, text.de or code.de")
    p.add_argument("pool")
    p.add_argument("id")
    p.add_argument("field", help="dotted path: title.de, text.en, image, images, image_columns, code.de, code_language")
    p.add_argument("value", help="the new value; numbers and lists are understood, everything else is text")
    p.add_argument("--from-file", action="store_true", help="the value is the path of a UTF-8 file whose text is set")
    p.set_defaults(func=cmd_vignette_set)
    p = vignette.add_parser("delete", parents=[common], help="delete a vignette that no question refers to")
    p.add_argument("pool")
    p.add_argument("id")
    p.set_defaults(func=cmd_vignette_delete)

    image = sub.add_parser("image", help="list, add, rename, replace and delete the figures of a pool"
                           ).add_subparsers(dest="action", required=True)
    p = image.add_parser("list", parents=[common], help="figures with the questions and vignettes showing them")
    p.add_argument("pool", help="a pool folder, or a module folder for all its pools")
    p.add_argument("--search", help="part of the name")
    p.add_argument("--unused", action="store_true", help="only figures nothing shows")
    p.add_argument("--missing", action="store_true", help="only names questions use but no file has")
    p.set_defaults(func=cmd_image_list)
    p = image.add_parser("add", parents=[common], help="copy a PNG, SVG or JPEG file into the pool")
    p.add_argument("pool")
    p.add_argument("file")
    p.add_argument("--name", help="the name questions use (default: made from the file name)")
    p.set_defaults(func=cmd_image_add)
    p = image.add_parser("rename", parents=[common], help="rename a figure; questions and vignettes follow")
    p.add_argument("pool")
    p.add_argument("name")
    p.add_argument("new")
    p.set_defaults(func=cmd_image_rename)
    p = image.add_parser("replace", parents=[common], help="put another picture behind a figure, keeping its name")
    p.add_argument("pool")
    p.add_argument("name")
    p.add_argument("file")
    p.set_defaults(func=cmd_image_replace)
    p = image.add_parser("delete", parents=[common], help="delete a figure that nothing shows")
    p.add_argument("pool")
    p.add_argument("name")
    p.set_defaults(func=cmd_image_delete)

    llm = sub.add_parser("llm", help="set up help from a language model (OpenAI)").add_subparsers(dest="action", required=True)
    p = llm.add_parser("key", parents=[common], help="check and store the API key in the Windows credential store")
    p.add_argument("--key", help="the key (otherwise asked for without showing it)")
    p.add_argument("--from-env", action="store_true", help="take the key from the environment variable OPENAI_API_KEY")
    p.set_defaults(func=cmd_llm_key)
    p = llm.add_parser("models", parents=[common], help="list the models the key can use")
    p.set_defaults(func=cmd_llm_models)
    p = llm.add_parser("use", parents=[common], help="switch the help on (with a model) or off")
    p.add_argument("--model")
    p.add_argument("--off", action="store_true")
    p.set_defaults(func=cmd_llm_use)

    helper = sub.add_parser("assist", help="suggestions from the language model; nothing is changed").add_subparsers(
        dest="action", required=True)
    p = helper.add_parser("review", parents=[common],
                          help="check the question with its answers and complete it: changes per field and language, "
                               "missing translations and feedback, missing wrong options")
    p.add_argument("pool")
    p.add_argument("id")
    p.add_argument("--lang", help="language to check (default: the pool's first)")
    p.set_defaults(func=cmd_assist_review)
    p = helper.add_parser("numbers", parents=[common],
                          help="propose other numbers for a free-text calculation, with the answer worked out again")
    p.add_argument("pool")
    p.add_argument("id")
    p.set_defaults(func=cmd_assist_numbers)
    exam = sub.add_parser("exam", help="put exams together, by hand or by a blueprint, freeze and print them"
                          ).add_subparsers(dest="action", required=True)
    p = exam.add_parser("new", parents=[common], help="create an exam in its folder below the module")
    p.add_argument("module")
    p.add_argument("--title", required=True)
    p.add_argument("--date", required=True, help="YYYY-MM-DD; the semester follows from it")
    p.add_argument("--lang", default="de", choices=["de", "en"])
    p.add_argument("--answers", default="sheet", choices=["sheet", "inline"],
                   help="a separate answer sheet, or the boxes right below each question")
    p.set_defaults(func=cmd_exam_new)
    p = exam.add_parser("show", parents=[common], help="show an exam with its questions, points and findings")
    p.add_argument("exam")
    p.set_defaults(func=cmd_exam_show)
    p = exam.add_parser("add", parents=[common], help="add a question; points follow from its time unless given")
    p.add_argument("exam")
    p.add_argument("pool")
    p.add_argument("id")
    p.add_argument("--points", type=float)
    p.set_defaults(func=cmd_exam_add)
    p = exam.add_parser("remove", parents=[common], help="take a question out of the exam")
    p.add_argument("exam")
    p.add_argument("id")
    p.set_defaults(func=cmd_exam_remove)
    p = exam.add_parser("section", parents=[common],
                        help="add a section (Teil A, Teil B …) before a question or at the end, or remove one")
    p.add_argument("exam")
    p.add_argument("--title")
    p.add_argument("--note", help="a few words for the students below the title")
    p.add_argument("--before", metavar="ID", help="the question the section starts with (default: at the end)")
    p.add_argument("--remove", metavar="SECTION", help="remove this section; its questions stay")
    p.add_argument("--concept", action="append",
                   help="a concept the section draws from (its questions are checked against them); may be repeated")
    p.add_argument("--pool", help="the pool of those concepts, if the module has several (default: its first)")
    p.set_defaults(func=cmd_exam_section)
    p = exam.add_parser("rename", parents=[common], help="give an exam a new title or date; its folder follows")
    p.add_argument("exam")
    p.add_argument("--title")
    p.add_argument("--date", help="YYYY-MM-DD; the exam moves to the semester it falls in")
    p.set_defaults(func=cmd_exam_rename)
    p = exam.add_parser("print", parents=[common],
                        help="typeset the booklets, the answer sheet and the answer key as PDF into the exam folder")
    p.add_argument("exam")
    p.add_argument("--booklets", type=int, default=1,
                   help="without a participant list, or with --anonymous: how many anonymous booklets, each with its "
                        "own number (default: 1)")
    named = p.add_mutually_exclusive_group()
    named.add_argument("--anonymous", dest="anonymous", action="store_true", default=None,
                       help="anonymous booklets even with a participant list; the names come from the list by the "
                            "student number ticked (remembered for the exam)")
    named.add_argument("--named", dest="anonymous", action="store_false",
                       help="one booklet with name per participant again")
    apart = p.add_mutually_exclusive_group()
    apart.add_argument("--split", dest="split", action="store_true", default=None,
                       help="also write each booklet as a PDF of its own into a subfolder, so that a printer staples "
                            "each job by itself (remembered for the exam)")
    apart.add_argument("--no-split", dest="split", action="store_false", help="no single booklets any more")
    p.set_defaults(func=cmd_exam_print)
    p = exam.add_parser("scan", parents=[common],
                        help="read scanned booklets (PDF from the copier) into the exam; without files, show the state")
    p.add_argument("exam")
    p.add_argument("files", nargs="*", help="scanned PDFs; each is copied into the exam's folder Scans")
    p.add_argument("--forget", metavar="FILE", help="forget the pages of a scan read by mistake")
    p.set_defaults(func=cmd_exam_scan)
    p = exam.add_parser("cases", parents=[common], help="list the doubtful cases of the scans, with their image crops")
    p.add_argument("exam")
    p.add_argument("--all", action="store_true", help="the decided cases as well")
    p.set_defaults(func=cmd_exam_cases)
    p = exam.add_parser("decide", parents=[common],
                        help="decide a doubtful case: ticked or empty for a box, the digits of a student number, "
                             "the points of a free-text answer")
    p.add_argument("exam")
    p.add_argument("key", help="the case as 'exam cases' lists it, for example 001/q2b")
    p.add_argument("value", nargs="?")
    p.add_argument("--by", help="who decided, for the log")
    p.add_argument("--undo", action="store_true", help="take the decision back")
    p.set_defaults(func=cmd_exam_decide)
    p = exam.add_parser("grade", parents=[common],
                        help="points, pass mark and grades by section 5 (3) AT from the scans, with the item analysis")
    p.add_argument("exam")
    p.add_argument("--strike", type=int, metavar="N", help="strike question N as faulty, for everybody (letter d)")
    p.add_argument("--unstrike", type=int, metavar="N", help="count question N again")
    p.add_argument("--pass-share", type=float, metavar="PERCENT", help="pass mark in per cent of the maximum")
    p.add_argument("--mean-less", metavar="PERCENT|off",
                   help="also passed when at most this many per cent below the mean, or off")
    p.add_argument("--steps", metavar="P,P,...",
                   help="from which per cent of the points above the pass mark the grades 1.0, 1.3, ... 3.7 start")
    p.add_argument("--default-key", action="store_true", help="pass mark and grade steps of the regulations again")
    p.add_argument("--by", help="who struck or set the key, for the log")
    p.add_argument("--write", action="store_true", help="write the results workbook into the exam folder")
    p.set_defaults(func=cmd_exam_grade)
    p = exam.add_parser("settings", parents=[common], help="duration, shuffling, spare booklets and examiners")
    p.add_argument("exam")
    p.add_argument("--duration", type=int, help="minutes")
    p.add_argument("--shuffle", choices=["none", "groups", "individual", "options"],
                   help="groups A to D, an order per booklet, or the options only")
    p.add_argument("--scoring", choices=["all", "partial"],
                   help="multiple choice with several correct options: all or nothing (default), or partly")
    p.add_argument("--spares", type=int, help="anonymous booklets after the personalised ones")
    p.add_argument("--examiner", action="append", help="an examiner (repeatable; replaces the list)")
    p.set_defaults(func=cmd_exam_settings)
    p = exam.add_parser("blueprint", parents=[common], help="add a row to the blueprint, or clear it")
    p.add_argument("exam")
    p.add_argument("--concept")
    p.add_argument("--count", type=int, default=1)
    p.add_argument("--level", help="remember, understand or apply (default: any)")
    p.add_argument("--points", type=float, help="points per question (default: from its time)")
    p.add_argument("--pool", help="the pool of the concept, if the module has several (default: its first)")
    p.add_argument("--clear", action="store_true", help="remove all rows first")
    p.set_defaults(func=cmd_exam_blueprint)
    p = exam.add_parser("draw", parents=[common],
                        help="replace the questions by questions drawn by the blueprint; sections stay")
    p.add_argument("exam")
    p.add_argument("--allow-other-exams", action="store_true",
                   help="also draw questions in the module's other exams of the semester")
    p.add_argument("--seed", type=int, help="for a reproducible draw")
    p.set_defaults(func=cmd_exam_draw)
    p = exam.add_parser("redraw", parents=[common], help="swap one question for another of its concept")
    p.add_argument("exam")
    p.add_argument("id")
    p.set_defaults(func=cmd_exam_redraw)
    p = exam.add_parser("freeze", parents=[common],
                        help="copy the questions into the exam folder; the exam cannot be changed afterwards")
    p.add_argument("exam")
    p.add_argument("--by", help="who freezes it (default: the name in the settings)")
    p.add_argument("--undo", action="store_true", help="unfreeze: remove the copies, the exam reads its pools again")
    p.set_defaults(func=cmd_exam_freeze)
    p = exam.add_parser("participants", parents=[common],
                        help="import the participant list from the examination system's export (CSV or Excel)")
    p.add_argument("exam")
    p.add_argument("file", nargs="?", help="the export; without it, show how many are listed")
    p.add_argument("--number", metavar="COLUMN", help="the column with the student number")
    p.add_argument("--last-name", metavar="COLUMN")
    p.add_argument("--first-name", metavar="COLUMN")
    p.add_argument("--name", metavar="COLUMN", help="one column with the whole name")
    p.add_argument("--remove", action="store_true", help="remove the list; booklets are anonymous again")
    p.set_defaults(func=cmd_exam_participants)

    module = sub.add_parser("module", help="create and show modules").add_subparsers(dest="action", required=True)
    p = module.add_parser("init", parents=[common], help="create module.toml in the module folder")
    p.add_argument("folder")
    p.add_argument("--name", required=True)
    p.add_argument("--short-name", required=True)
    p.add_argument("--name-en", help="the name an English exam prints")
    p.add_argument("--pool", action="append", help="a pool the module draws from (repeatable)")
    p.set_defaults(func=cmd_module_init)
    p = module.add_parser("show", parents=[common])
    p.add_argument("folder")
    p.set_defaults(func=cmd_module_show)
    p = module.add_parser("set", parents=[common], help="change the module's name, short name or English name")
    p.add_argument("folder")
    p.add_argument("--name")
    p.add_argument("--short-name")
    p.add_argument("--name-en", help="the name an English exam prints; an empty value removes it")
    p.set_defaults(func=cmd_module_set)
    p = module.add_parser("add-pool", parents=[common], help="let the module draw from another pool")
    p.add_argument("folder")
    p.add_argument("pool")
    p.set_defaults(func=cmd_module_add_pool)
    p = module.add_parser("remove-pool", parents=[common], help="detach a pool from the module (the pool stays)")
    p.add_argument("folder")
    p.add_argument("pool")
    p.set_defaults(func=cmd_module_remove_pool)

    p = sub.add_parser("app", help="open the app window")
    p.add_argument("--dev", action="store_true", help="load the interface from the Vite development server")
    p.add_argument("--debug", action="store_true", help="allow the developer tools in the window")
    p.set_defaults(func=cmd_app)

    p = sub.add_parser("serve", help="serve the core on 127.0.0.1 for developing the interface in a browser")
    p.add_argument("--port", type=int, default=8765)
    p.set_defaults(func=cmd_serve)

    p = sub.add_parser("shortcut", parents=[common], help="create a Start menu entry for the app window")
    p.add_argument("--folder", help="create it in this folder instead of the Start menu")
    p.set_defaults(func=cmd_shortcut)
    return parser


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")  # question texts contain umlauts; Windows consoles default to cp1252
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except (FileNotFoundError, FileExistsError, KeyError, ValueError, ConflictError, lifecycle.LifecycleError,
            assist.AssistError, ExamFrozen) as exc:
        message = exc.args[0] if exc.args else str(exc)
        if getattr(args, "json", False):
            _print_json({"error": str(message)})
        else:
            print(f"markwise: {message}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
