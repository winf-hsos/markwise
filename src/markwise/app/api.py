"""What the interface may ask the core. The same object serves the app window (pywebview) and `markwise serve`.

Every public method returns {"data": ...} or {"error": "...", "code": "...", "params": {...}}, so that the
interface gets a message it can translate instead of a stack trace.
"""

from __future__ import annotations

import functools
import os
import sys
from pathlib import Path

from .. import __version__, assist, booklet, catalog, editing, images, lifecycle, participants, scans, undo
from .. import settings as user_settings
from ..draw import blueprint_counts, draw, redraw
from ..exam import (ANSWER_MODES, SCORING_MODES, SHUFFLE_MODES, BlueprintRow, Exam, ExamQuestion, ExamSection,
                    ExamVignette, exams_of)
from ..freeze import FreezeError, freeze, unfreeze
from ..importer import import_pool
from ..module import EXAM_PATHS, MODULE_FILE, Module
from ..pool import LANGUAGES, POOL_FILE, Pool, PoolSettings
from ..question import TYPES, ConflictError


CHART_FOLDERS = {"de": "Grafiken", "en": "Charts"}  # where a chart of the results is saved, in the exam folder
_PREVIEW = None  # the preview server, started with the first preview


class Refusal(Exception):
    """A request the core turns down for a reason the person can fix; `code` names it for the interface."""

    def __init__(self, code: str, message: str, **params):
        super().__init__(message)
        self.code = code
        self.params = {k: str(v) for k, v in params.items()}


def _answer(method):
    @functools.wraps(method)
    def wrapper(*args, **kwargs):
        try:
            return {"data": method(*args, **kwargs)}
        except Refusal as exc:
            return {"error": str(exc), "code": exc.code, "params": exc.params}
        except Exception as exc:  # the interface shows the message; nothing may crash the window
            return {"error": str(exc.args[0]) if exc.args else exc.__class__.__name__}
    return wrapper


def _undoable(moves=None):
    """A change the person can take back with Ctrl+Z: what it does to the files of the current module and its pools
    becomes one step of the history (see `undo`). The answer tells the interface what can be undone and redone now.
    `moves` names the folders the change moved, from its arguments and answer."""
    def wrap(method):
        @functools.wraps(method)
        def wrapper(self, *args, **kwargs):
            try:
                roots = self._undo_roots()
            except Exception:  # no module open, or it cannot be read: the change happens without a step
                roots = []
            answer = self._history.record(method.__name__, roots, lambda: method(self, *args, **kwargs),
                                          (lambda result: moves(args, result)) if moves else None)
            if isinstance(answer, dict):
                answer["undo"] = self._history.state()
            return answer
        return wrapper
    return wrap


def _exam_moved(args, answer) -> list[tuple[str, str]]:
    """An exam whose title or date changed has moved its folder."""
    path = (answer or {}).get("data", {}).get("path")
    return [(args[0], path)] if path and args else []


def _norm(path: str | Path) -> str:
    return str(Path(path).expanduser().resolve())


def _pool_entry(path: str) -> dict:
    folder = Path(path)
    if not (folder / POOL_FILE).exists():
        return {"path": path, "exists": False, "name": folder.name}
    pool = Pool.open(folder)
    return {"path": path, "exists": True, "name": pool.settings.name, "languages": pool.settings.languages,
            "questions": len(pool.question_files())}


def _module_entry(path: str) -> dict:
    folder = Path(path)
    if not (folder / MODULE_FILE).exists():
        return {"path": path, "exists": False, "name": folder.name, "short_name": "?", "pools": []}
    module = Module.open(folder)
    pools = [_pool_entry(str(module.pool_root(ref))) for ref in module.pools]
    return {"path": path, "exists": True, "name": module.name, "short_name": module.short_name,
            "name_en": module.name_en, "regulations": module.regulations, "pools": pools}


def _remember_module(path: str, make_current: bool = True) -> None:
    current = user_settings.load()
    current.modules = [path] + [p for p in current.modules if p != path]
    if make_current:
        current.current_module = path
    user_settings.save(current)


def _check_pool_spec(spec: dict) -> Path:
    """Refuse a pool choice before anything is written, so that a refusal never leaves half a module behind."""
    mode, path = spec.get("mode"), (spec.get("path") or "").strip()
    if mode not in ("new", "existing", "import"):
        raise Refusal("pool_mode_unknown", f"unknown way to choose a pool: {mode!r}")
    if not path:
        raise Refusal("pool_folder_missing", "choose a folder for the question pool")
    folder = Path(path)
    if mode == "new":
        if (folder / POOL_FILE).exists():
            raise Refusal("pool_exists", f"{folder} already holds a question pool", path=folder)
        if not (spec.get("name") or "").strip():
            raise Refusal("pool_name_missing", "the question pool needs a name")
        if not [lang for lang in spec.get("languages") or [] if lang in LANGUAGES]:
            raise Refusal("pool_languages_missing", "choose at least one language")
    elif mode == "existing" and not (folder / POOL_FILE).exists():
        raise Refusal("pool_not_found", f"{folder} holds no question pool (pool.toml is missing)", path=folder)
    elif mode == "import" and not Path((spec.get("source") or "").strip()).is_file():
        raise Refusal("import_source_missing", "choose the pool.toml of the question bank to import")
    return folder


def _prepare_pool(spec: dict) -> tuple[Path, dict]:
    """Create, open or import the pool a module draws from. Returns its folder and what was done."""
    folder = _check_pool_spec(spec)
    if spec["mode"] == "new":
        languages = [lang for lang in spec["languages"] if lang in LANGUAGES]
        pool = Pool.create(folder, PoolSettings(name=spec["name"].strip(), languages=languages))
        return pool.root, {"pool": "created"}
    if spec["mode"] == "existing":
        return folder, {"pool": "opened"}
    report = import_pool(Path(spec["source"].strip()), folder)
    return folder, {"pool": "imported", "created": len(report.created), "conflicts": len(report.conflicts),
                    "problems": report.problems}


class Api:
    def __init__(self, window=None):
        self._window = window  # the pywebview window, for file dialogs; None when served over HTTP
        self._scan_progress = None  # while scans are read: which file and page
        self._update = None  # the last answer from GitHub about newer releases, and when it came
        self._update_at = 0.0
        self._update_progress = None  # while a release is downloaded or put in place: phase, bytes done and in all
        self._restarting = False  # the new version has been handed over; the window closes and the process ends
        self._history = undo.History()  # what Ctrl+Z takes back

    # --- undo and redo -----------------------------------------------------------------
    #
    # Changes made through the interface can be taken back step by step, and taken back steps done again, while
    # the app runs (see `markwise.undo`). Each answer says which files the step touched, so that the pages read
    # again what they show.

    def _undo_roots(self) -> list[Path]:
        path = user_settings.load().current_module
        if not path or not (Path(path) / MODULE_FILE).exists():
            return []
        module = Module.open(path)
        return [module.root, *(module.pool_root(ref) for ref in module.pools)]

    @_answer
    def undo_state(self) -> dict:
        return self._history.state()

    @_answer
    def undo(self) -> dict:
        return self._undo_move(self._history.undo)

    @_answer
    def redo(self) -> dict:
        return self._undo_move(self._history.redo)

    def _undo_move(self, move) -> dict:
        try:
            step = move()
        except undo.UndoConflict as exc:
            raise Refusal("undo_conflict", f"changed elsewhere since: {exc}", files=", ".join(f.name for f in exc.files)) from exc
        if step is None:
            return {"label": None, "files": [], "moves": [], "state": self._history.state()}
        return {"label": step.label, "files": [str(c[0]) for c in step.changes],
                "moves": [[str(a), str(b)] for a, b in step.moves], "state": self._history.state()}

    # --- basics ----------------------------------------------------------------------

    @_answer
    def info(self) -> dict:
        from .. import updates
        program = updates.program_folder()
        return {"version": __version__, "settings_file": str(user_settings.settings_file()),
                "dialogs": self._window is not None, "program_folder": str(program) if program else ""}

    @_answer
    def get_settings(self) -> dict:
        return user_settings.load().to_dict()

    @_answer
    def update_settings(self, changes: dict) -> dict:
        current = user_settings.load()
        current.update(changes)
        user_settings.save(current)
        return current.to_dict()

    @_answer
    def workspace(self) -> dict:
        current = user_settings.load()
        return {
            "modules": [_module_entry(p) for p in current.modules],
            "pools": [_pool_entry(p) for p in current.pools],
        }

    # --- folders -----------------------------------------------------------------------

    @_answer
    def pick_folder(self, start: str = "") -> str | None:
        """Windows folder dialog; None if cancelled. Only in the app window."""
        if self._window is None:
            raise Refusal("no_dialogs", "folder dialogs only work in the app window")
        import webview
        result = self._window.create_file_dialog(webview.FileDialog.FOLDER, directory=start or "")
        return _norm(result[0]) if result else None

    @_answer
    def pick_file(self, start: str = "", kind: str = "pool") -> str | None:
        """Windows file dialog for a pool.toml, an image, a table or a PDF; None if cancelled. Only in the app window."""
        if self._window is None:
            raise Refusal("no_dialogs", "file dialogs only work in the app window")
        import webview
        types = {"pool": ("Markwise (pool.toml)",), "image": ("Images (*.png;*.svg;*.jpg;*.jpeg)",),
                 "table": ("Tables (*.csv;*.xlsx;*.txt)",), "pdf": ("PDF (*.pdf)",)}.get(kind, ())
        result = self._window.create_file_dialog(webview.FileDialog.OPEN, directory=start or "",
                                                 file_types=(*types, "All files (*.*)"))
        return _norm(result[0]) if result else None

    @_answer
    def inspect_folder(self, path: str) -> dict:
        """What a folder holds, so that the interface can say what opening it will do."""
        folder = Path(path)
        return {
            "path": _norm(folder) if path else "",
            "exists": folder.is_dir(),
            "module": (folder / MODULE_FILE).exists(),
            "pool": (folder / POOL_FILE).exists(),
            "empty": folder.is_dir() and not any(folder.iterdir()),
            "name": folder.name,
        }

    @_answer
    def reveal(self, path: str) -> None:
        """Show a folder in Windows Explorer."""
        if not Path(path).is_dir():
            raise Refusal("folder_missing", f"{path} does not exist", path=path)
        if sys.platform == "win32":
            os.startfile(path)  # noqa: S606 (opens Explorer on a folder the person chose)

    # --- modules -----------------------------------------------------------------------

    @_answer
    def create_module(self, spec: dict) -> dict:
        folder = Path((spec.get("folder") or "").strip())
        name, short_name = (spec.get("name") or "").strip(), (spec.get("short_name") or "").strip()
        if not name:
            raise Refusal("module_name_missing", "the module needs a name")
        if not short_name:
            raise Refusal("module_short_missing", "the module needs a short name")
        if not str(folder) or str(folder) == ".":
            raise Refusal("module_folder_missing", "choose a folder for the module")
        if (folder / MODULE_FILE).exists():
            raise Refusal("module_exists", f"{folder} already holds a module", path=folder)
        _check_pool_spec(spec.get("pool") or {})
        pool_root, outcome = _prepare_pool(spec["pool"])
        language = user_settings.load().language
        module = Module.create(folder, name, short_name, pools=[pool_root], exam_path=EXAM_PATHS.get(language, EXAM_PATHS["en"]),
                               name_en=(spec.get("name_en") or "").strip())
        path = _norm(module.root)
        _remember_module(path)
        return {"module": _module_entry(path), **outcome}

    @_undoable()
    @_answer
    def rename_module(self, path: str, spec: dict) -> dict:
        """Change the module's name, short name and English name; the English one is what English exams print."""
        folder = Path(path)
        if not (folder / MODULE_FILE).exists():
            raise Refusal("no_module", f"{folder} holds no module (module.toml is missing)", path=folder)
        name, short_name = (spec.get("name") or "").strip(), (spec.get("short_name") or "").strip()
        if not name:
            raise Refusal("module_name_missing", "the module needs a name")
        if not short_name:
            raise Refusal("module_short_missing", "the module needs a short name")
        module = Module.open(folder)
        module.rename(name, short_name, spec.get("name_en") or "")
        module.save()
        return _module_entry(path)

    @_answer
    def open_module(self, path: str) -> dict:
        folder = Path(path)
        if not (folder / MODULE_FILE).exists():
            if (folder / POOL_FILE).exists():
                raise Refusal("is_pool", f"{folder} is a question pool, not a module", path=folder)
            raise Refusal("no_module", f"{folder} holds no module (module.toml is missing)", path=folder)
        path = _norm(folder)
        _remember_module(path)
        return _module_entry(path)

    @_answer
    def set_current_module(self, path: str) -> dict:
        current = user_settings.load()
        if path not in current.modules:
            raise Refusal("module_not_listed", f"{path} is not in the list of modules", path=path)
        current.current_module = path
        user_settings.save(current)
        return current.to_dict()

    @_answer
    def forget_module(self, path: str) -> dict:
        """Remove a module from the list; its folder and files stay untouched."""
        current = user_settings.load()
        current.modules = [p for p in current.modules if p != path]
        if current.current_module == path:
            current.current_module = current.modules[0] if current.modules else ""
        user_settings.save(current)
        return current.to_dict()

    @_undoable()
    @_answer
    def add_pool(self, module_path: str, pool_spec: dict) -> dict:
        module = Module.open(module_path)
        folder = _check_pool_spec(pool_spec)
        if folder.resolve() in [module.pool_root(ref) for ref in module.pools]:
            raise Refusal("pool_already_added", "the module already draws from this pool")
        pool_root, outcome = _prepare_pool(pool_spec)
        module.add_pool(pool_root)
        module.save()
        return {"module": _module_entry(module_path), **outcome}

    @_undoable()
    @_answer
    def set_pool_languages(self, pool_path: str, languages: list) -> dict:
        """Change the languages of a pool; reports how many questions then lack a text in an added language."""
        pool = Pool.open(pool_path)
        if not [lang for lang in languages if lang in LANGUAGES]:
            raise Refusal("pool_languages_missing", "choose at least one language")
        added = [lang for lang in LANGUAGES if lang in languages and lang not in pool.settings.languages]
        pool.set_languages(languages)
        questions, _ = pool.load()
        untranslated = sum(1 for q in questions if any(not str((q.data.get("stem") or {}).get(lang) or "").strip()
                                                       for lang in added))
        return {**_pool_entry(str(pool.root)), "added": added, "untranslated": untranslated}

    @_undoable()
    @_answer
    def remove_pool(self, module_path: str, pool_path: str) -> dict:
        """Detach a pool from the module; the pool itself stays untouched."""
        module = Module.open(module_path)
        module.remove_pool(pool_path)
        module.save()
        return _module_entry(module_path)

    # --- questions ---------------------------------------------------------------------

    @_answer
    def list_questions(self, module_path: str) -> dict:
        """All questions in the pools of a module, as rows for the list."""
        module = Module.open(module_path)
        language = user_settings.load().language
        pools, rows, vignettes = [], [], []
        for ref in module.pools:
            root = module.pool_root(ref)
            if not (root / POOL_FILE).exists():
                pools.append({"path": str(root), "name": root.name, "exists": False})
                continue
            pool = Pool.open(root)
            pools.append({"path": str(root), "name": pool.settings.name, "exists": True,
                          "languages": pool.settings.languages, "concepts": pool.concept_info()})
            rows.extend(catalog.rows(pool, language))
            vignettes.extend(catalog.vignette_rows(pool, language))
        return {"pools": pools, "questions": rows, "vignettes": vignettes}

    @_answer
    def get_question(self, pool_path: str, qid: str) -> dict:
        return catalog.detail(Pool.open(pool_path), qid)

    @_answer
    def open_file(self, path: str) -> None:
        """Open a question file in the program Windows uses for YAML files. Only files inside an opened pool."""
        target = Path(path).resolve()
        if target.suffix not in (".yaml", ".toml") or not target.is_file():
            raise Refusal("file_missing", f"{path} is not a question file", path=path)
        allowed = []
        for module_path in user_settings.load().modules:
            if (Path(module_path) / MODULE_FILE).exists():
                module = Module.open(module_path)
                allowed.extend(module.pool_root(ref) for ref in module.pools)
        if not any(root == target or root in target.parents for root in allowed):
            raise Refusal("file_outside", f"{path} is not in a pool of an opened module", path=path)
        if sys.platform == "win32":
            os.startfile(target)  # noqa: S606 (a question file inside an opened pool)

    @_undoable()
    @_answer
    def create_question(self, pool_path: str, concept: str, qtype: str, new_concept: dict | None = None,
                        vignette: str = "") -> dict:
        """A new question from the template of its type, in an existing concept or in a new one given by
        name and short description (its identifier is made from the name), referring to `vignette` if given."""
        pool = Pool.open(pool_path)
        if qtype not in TYPES:
            raise Refusal("type_unknown", f"unknown type {qtype!r}")
        if new_concept:
            concept = self._add_concept(pool, new_concept.get("name", ""), new_concept.get("description", ""))
        if concept not in pool.concepts():
            raise Refusal("concept_unknown", f"the pool has no concept {concept}", concept=concept)
        question = pool.new_question(concept, qtype)
        if vignette and pool.has_vignette(vignette):
            editing.save(pool, question.id, {"vignette": vignette})
        return catalog.detail(pool, question.id)

    @staticmethod
    def _add_concept(pool: Pool, name: str, description: str) -> str:
        if not name.strip():
            raise Refusal("concept_name_missing", "the concept needs a name")
        if any(c["name"].lower() == name.strip().lower() for c in pool.concept_info()):
            raise Refusal("concept_exists", f"a concept named {name} exists already", name=name.strip())
        return pool.add_concept(name, description)

    @_undoable()
    @_answer
    def add_concept(self, pool_path: str, name: str, description: str = "") -> dict:
        pool = Pool.open(pool_path)
        cid = self._add_concept(pool, name, description)
        return next(c for c in pool.concept_info() if c["id"] == cid)

    @_undoable()
    @_answer
    def update_concept(self, pool_path: str, cid: str, name: str, description: str) -> dict:
        """Rename or describe a concept; its identifier, folder and questions stay."""
        pool = Pool.open(pool_path)
        if not name.strip():
            raise Refusal("concept_name_missing", "the concept needs a name")
        if any(c["name"].lower() == name.strip().lower() and c["id"] != cid for c in pool.concept_info()):
            raise Refusal("concept_exists", f"a concept named {name} exists already", name=name.strip())
        pool.update_concept(cid, name, description)
        return next(c for c in pool.concept_info() if c["id"] == cid)

    @_answer
    def concept_overview(self, module_path: str) -> list:
        """The concepts of all pools of a module, each with a summary of its questions."""
        module = Module.open(module_path)
        language = user_settings.load().language
        result = []
        for ref in module.pools:
            root = module.pool_root(ref)
            if (root / POOL_FILE).exists():
                result.extend(catalog.concept_overview(Pool.open(root), language))
        return result

    @_undoable()
    @_answer
    def delete_concept(self, pool_path: str, cid: str) -> None:
        """Remove a concept without questions."""
        try:
            Pool.open(pool_path).delete_concept(cid)
        except ValueError:
            raise Refusal("concept_not_empty", f"the concept {cid} still has questions", id=cid) from None

    @_answer
    def list_concepts(self, pool_path: str) -> list:
        """The concepts of a pool with their names, descriptions and number of questions."""
        pool = Pool.open(pool_path)
        counts: dict[str, int] = {}
        for path in pool.question_files():
            counts[path.parent.name] = counts.get(path.parent.name, 0) + 1
        return [{**c, "questions": counts.get(c["id"], 0)} for c in pool.concept_info()]

    @_answer
    def check_question(self, pool_path: str, qid: str, fields: dict) -> list:
        """Findings for the fields as they stand in the editor, before saving."""
        return editing.check_fields(Pool.open(pool_path), qid, fields)

    @_undoable()
    @_answer
    def save_question(self, pool_path: str, qid: str, fields: dict, mtime_ns: str | None = None,
                      force: bool = False) -> dict:
        pool = Pool.open(pool_path)
        try:
            question, changed = editing.save(pool, qid, fields, int(mtime_ns) if mtime_ns else None, force)
        except ConflictError:
            raise Refusal("conflict", "the file was changed elsewhere since you opened it", id=qid) from None
        return {"changed": changed, "question": catalog.detail(pool, question.id)}

    # --- vignettes: a situation several questions refer to ---------------------------

    @_answer
    def get_vignette(self, pool_path: str, vid: str) -> dict:
        try:
            return catalog.vignette_detail(Pool.open(pool_path), vid)
        except KeyError:
            raise Refusal("vignette_missing", f"the pool has no vignette {vid}", id=vid) from None

    @_undoable()
    @_answer
    def create_vignette(self, pool_path: str, title: str = "", lang: str = "") -> dict:
        pool = Pool.open(pool_path)
        return catalog.vignette_detail(pool, pool.new_vignette(title, lang=lang).id)

    @_undoable()
    @_answer
    def save_vignette(self, pool_path: str, vid: str, fields: dict, mtime_ns: str | None = None,
                      force: bool = False) -> dict:
        pool = Pool.open(pool_path)
        try:
            vignette, changed = editing.save_vignette(pool, vid, fields, int(mtime_ns) if mtime_ns else None, force)
        except ConflictError:
            raise Refusal("conflict", "the file was changed elsewhere since you opened it", id=vid) from None
        except KeyError:
            raise Refusal("vignette_missing", f"the pool has no vignette {vid}", id=vid) from None
        return {"changed": changed, "vignette": catalog.vignette_detail(pool, vignette.id)}

    @_undoable()
    @_answer
    def delete_vignette(self, pool_path: str, vid: str) -> None:
        """Remove a vignette that no question refers to."""
        try:
            Pool.open(pool_path).delete_vignette(vid)
        except ValueError:
            raise Refusal("vignette_in_use", f"questions still refer to the vignette {vid}", id=vid) from None
        except KeyError:
            raise Refusal("vignette_missing", f"the pool has no vignette {vid}", id=vid) from None

    @_answer
    def list_images(self, pool_path: str) -> list:
        """The figures in the pool's images folder: name (as questions use it) and a preview."""
        pool = Pool.open(pool_path)
        return [{"name": name, "data": catalog.data_url(pool.image_file(name))} for name in pool.image_names()]

    @_answer
    def list_figures(self, module_path: str) -> dict:
        """The figures of every pool of the module, with a preview and the questions and vignettes showing them."""
        module = Module.open(module_path)
        pools, figures = [], []
        for ref in module.pools:
            root = module.pool_root(ref)
            if not (root / POOL_FILE).exists():
                continue
            pool = Pool.open(root)
            pools.append({"path": str(root), "name": pool.settings.name})
            for row in images.rows(pool):
                found = pool.image_file(row["name"])
                figures.append({**row, "data": catalog.data_url(found) if found else None})
        return {"pools": pools, "figures": figures}

    @staticmethod
    def _figure_step(step, *args):
        try:
            return step(*args)
        except images.ImageError as exc:
            raise Refusal(exc.code, str(exc), **exc.params) from None

    @_undoable()
    @_answer
    def rename_image(self, pool_path: str, old: str, new: str) -> dict:
        """Give a figure a new name; every question and vignette of the pool follows."""
        name, changed = self._figure_step(images.rename, Pool.open(pool_path), old, new)
        return {"name": name, "changed": changed}

    @_undoable()
    @_answer
    def replace_image(self, pool_path: str, name: str, source: str) -> dict:
        """Put another picture behind a figure, keeping its name."""
        pool = Pool.open(pool_path)
        files = self._figure_step(images.replace, pool, name, (source or "").strip())
        return {"name": name, "files": files, "data": catalog.data_url(pool.image_file(name))}

    @_undoable()
    @_answer
    def delete_image(self, pool_path: str, name: str) -> dict:
        """Remove a figure that nothing shows."""
        return {"deleted": self._figure_step(images.delete, Pool.open(pool_path), name)}

    @_undoable()
    @_answer
    def add_image(self, pool_path: str, source: str) -> dict:
        """Copy an image file into the pool, so that questions can show it."""
        source_path = Path((source or "").strip())
        if not source_path.is_file():
            raise Refusal("image_missing", "choose an image file", path=source)
        pool = Pool.open(pool_path)
        try:
            name = pool.add_image(source_path)
        except ValueError:
            raise Refusal("image_type", f"{source_path.name} is not a PNG, SVG or JPEG image", name=source_path.name) from None
        return {"name": name, "data": catalog.data_url(pool.image_file(name))}

    # --- release, variants, retiring ---------------------------------------------------

    @staticmethod
    def _step(step, pool_path: str, qid: str, *args) -> dict:
        pool = Pool.open(pool_path)
        try:
            question = step(pool, qid, *args)
        except lifecycle.LifecycleError as exc:
            raise Refusal(exc.code, str(exc), id=qid) from None
        return catalog.detail(pool, question.id)

    @_undoable()
    @_answer
    def release_question(self, pool_path: str, qid: str) -> dict:
        return self._step(lifecycle.release, pool_path, qid)

    @_undoable()
    @_answer
    def release_questions(self, items: list[dict]) -> dict:
        """Release the drafts among [{pool, id}], for example every question the list shows; questions with errors
        stay drafts and are named in `refused`."""
        by_pool: dict[str, list[str]] = {}
        for item in items:
            by_pool.setdefault(str(item["pool"]), []).append(str(item["id"]))
        released, refused = [], []
        for pool_path, qids in by_pool.items():
            done, kept = lifecycle.release_drafts(Pool.open(pool_path), qids)
            released += [{"pool": pool_path, "id": qid} for qid in done]
            refused += [{"pool": pool_path, "id": qid, "code": code} for qid, code in kept.items()]
        return {"released": released, "refused": refused}

    @_undoable()
    @_answer
    def withdraw_release(self, pool_path: str, qid: str) -> dict:
        return self._step(lifecycle.withdraw, pool_path, qid)

    @_undoable()
    @_answer
    def create_variant(self, pool_path: str, qid: str) -> dict:
        return self._step(lifecycle.create_variant, pool_path, qid)

    @_undoable()
    @_answer
    def retire_question(self, pool_path: str, qid: str) -> dict:
        return self._step(lifecycle.retire, pool_path, qid)

    @_undoable()
    @_answer
    def restore_question(self, pool_path: str, qid: str) -> dict:
        return self._step(lifecycle.restore, pool_path, qid)

    @_undoable()
    @_answer
    def move_question(self, pool_path: str, qid: str, concept: str) -> dict:
        """Put a question, with its exam variants, under another concept; its identifier stays."""
        pool = Pool.open(pool_path)
        try:
            moved = editing.move_to_concept(pool, qid, concept)
        except editing.MoveError as exc:
            raise Refusal(exc.code, str(exc), id=qid, concept=concept) from None
        detail = catalog.detail(pool, qid)
        detail["moved"] = [q.id for q in moved]
        return detail

    @_undoable()
    @_answer
    def delete_question(self, pool_path: str, qid: str, variants: str | None = None) -> dict:
        """Delete a draft; anything else is retired, so that its identifier is never given again. A draft with
        variants is refused until `variants` says whether they are deleted too or become questions of their own."""
        pool = Pool.open(pool_path)
        try:
            return lifecycle.delete(pool, qid, variants)
        except lifecycle.LifecycleError as exc:
            ids = [q.id for q in pool.load()[0] if q.variant_of == qid]
            raise Refusal(exc.code, str(exc), id=qid, count=len(ids), ids=", ".join(sorted(ids))) from None

    @_answer
    def whoami(self) -> str:
        """The name Markwise notes on releases and changes."""
        from ..question import default_author
        return default_author()

    # --- help from a language model ----------------------------------------------------

    @staticmethod
    def _assist(step, *args):
        try:
            return step(*args)
        except assist.AssistError as exc:
            raise Refusal(exc.code, str(exc)) from None

    @_answer
    def llm_status(self) -> dict:
        current = user_settings.load()
        try:
            has_key = bool(assist.get_key())
        except Exception:  # no credential store available
            has_key = False
        found = "" if has_key else assist.env_key()
        return {"enabled": current.llm_enabled, "model": current.llm_model, "has_key": has_key,
                "env_key": assist.masked(found) if found else "", "env_var": assist.ENV_VAR}

    @_answer
    def set_llm_key(self, key: str) -> list:
        """Check the key with the provider, store it in the Windows credential store, return the models."""
        key = (key or "").strip()
        if not key:
            raise Refusal("llm_no_key", "enter an API key")
        models = self._assist(assist.list_models, key)
        assist.set_key(key)
        return models

    @_answer
    def use_env_llm_key(self) -> list:
        """Like set_llm_key with the key from the environment, which never passes through the interface."""
        key = assist.env_key()
        if not key:
            raise Refusal("llm_no_key", f"{assist.ENV_VAR} is not set")
        models = self._assist(assist.list_models, key)
        assist.set_key(key)
        return models

    @_answer
    def remove_llm_key(self) -> None:
        assist.remove_key()

    @_answer
    def llm_models(self) -> list:
        return self._assist(assist.list_models)

    @_answer
    def assist_review(self, pool_path: str, fields: dict, lang: str, known: list | None = None) -> dict:
        """Check a question with its answers and complete it: languages, feedback and missing wrong options.
        `known` are the findings of Markwise's own check as the editor shows them, for the model to act on."""
        pool = Pool.open(pool_path)
        return self._assist(assist.review, fields, pool.settings.languages, lang, user_settings.load().language,
                            pool.settings.min_options, assist.figures_for_model(pool, fields), known or [])

    @_answer
    def assist_vary_numbers(self, pool_path: str, fields: dict) -> dict:
        pool = Pool.open(pool_path)
        return self._assist(assist.vary_numbers, fields, pool.settings.languages, user_settings.load().language,
                            assist.figures_for_model(pool, fields))

    # --- exams -------------------------------------------------------------------------

    @staticmethod
    def _exam_entry(exam: Exam) -> dict:
        return {"path": str(exam.root), "title": exam.title, "date": exam.date, "semester": exam.semester,
                "language": exam.language, "answers": exam.answers, "questions": len(exam.questions),
                "points": exam.total_points(), "frozen": bool(exam.frozen),
                "printed": any(f["name"] == booklet.LAYOUT_FILE for f in booklet.printed_files(exam))}

    @_answer
    def list_exams(self, module_path: str) -> list:
        """The exams of a module, newest first."""
        return [self._exam_entry(e) for e in sorted(exams_of(Module.open(module_path)), key=lambda e: e.date, reverse=True)]

    @_undoable()
    @_answer
    def create_exam(self, module_path: str, spec: dict) -> dict:
        if not (spec.get("title") or "").strip():
            raise Refusal("exam_title_missing", "the exam needs a title")
        if not spec.get("date"):
            raise Refusal("exam_date_missing", "the exam needs a date")
        try:
            exam = Exam.create(Module.open(module_path), spec["title"], spec["date"], spec.get("language") or "de",
                               spec.get("answers") or "sheet")
        except FileExistsError:
            raise Refusal("exam_exists", "an exam with this date and title exists already") from None
        return self._exam_detail(exam)

    def _exam_detail(self, exam: Exam) -> dict:
        # Questions and blueprint rows name their pool by the module's folder, also once the exam is frozen, so that
        # the page finds them among the pool's questions; what the booklet shows is read from the exam's own copy.
        module = Module.around(exam.root)
        entries = [{"section": item.id, "title": item.title, "note": item.note,
                    "concepts": [{"pool": str(module.pool_root(pool)), "concept": concept} for pool, concept in item.concepts]}
                   if isinstance(item, ExamSection)
                   else {"vignette": item.id, "pool": str(module.pool_root(item.pool))} if isinstance(item, ExamVignette)
                   else {"pool": str(module.pool_root(item.pool)), "id": item.id, "points": item.points}
                   for item in exam.flat_together(module)]
        counts = blueprint_counts(exam, module)
        blueprint = [{"pool": str(module.pool_root(row.pool)), "concept": row.concept, "count": row.count,
                      "level": row.level, "points": row.points, **count} for row, count in zip(exam.blueprint, counts)]
        frozen = ({"at": exam.frozen.at, "by": exam.frozen.by, "folder": str(exam.root / exam.frozen.folder)}
                  if exam.frozen else None)
        people = participants.load(exam)
        return {**self._exam_entry(exam), "examiners": exam.examiners, "entries": entries,
                "duration": exam.duration, "shuffle": exam.shuffle, "scoring": exam.scoring, "hide_letters": exam.hide_letters, "hide_parts": exam.hide_parts, "letters": exam.letters, "spares": exam.spares, "anonymous": exam.anonymous, "booklet_files": exam.booklet_files, "blueprint": blueprint,
                "frozen": frozen, "participants": len(people),
                "participants_file": str(participants.file_of(exam)) if people else "",
                "findings": [f.to_dict() for f in exam.check(module)], "printed": booklet.printed_files(exam)}

    @_answer
    def get_exam(self, exam_path: str) -> dict:
        return self._exam_detail(Exam.open(exam_path))

    @_undoable(_exam_moved)
    @_answer
    def update_exam(self, exam_path: str, fields: dict) -> dict:
        """Change an exam: its settings, examiners, and its questions as [{pool, id, points}] in their order, with
        sections as {section, title, note} where they start."""
        exam = Exam.open(exam_path)
        module = Module.around(exam.root)
        # Freezing fixes the questions, their points and order, how they score, the examiners and the shuffling;
        # how the answers are given and how many spare booklets are printed stay open until printing.
        fixed = {"title", "date", "language", "examiners", "entries", "duration", "shuffle", "blueprint", "scoring"}
        if exam.frozen and fixed & set(fields):
            raise Refusal("exam_frozen", f"{exam.title} is frozen; unfreeze it to change it")
        if "title" in fields or "date" in fields:
            title = str(fields.get("title", exam.title)).strip()
            if not title:
                raise Refusal("exam_title_missing", "the exam needs a title")
            if not fields.get("date", exam.date):
                raise Refusal("exam_date_missing", "the exam needs a date")
            before = str(exam.root)
            try:
                exam.rename(module, title, str(fields.get("date") or exam.date))
                if _PREVIEW is not None:
                    _PREVIEW.moved(before, str(exam.root))
            except FileExistsError:
                raise Refusal("exam_exists", "an exam with this date and title exists already") from None
            except PermissionError:
                raise Refusal("exam_folder_busy", "a file in the exam folder is open in another program") from None
        if fields.get("language") in ("de", "en"):
            exam.language = fields["language"]
        if fields.get("answers") in ANSWER_MODES:
            exam.answers = fields["answers"]
        if "examiners" in fields:
            exam.examiners = [str(e).strip() for e in fields["examiners"] if str(e).strip()]
        if "duration" in fields:
            exam.duration = max(0, int(fields["duration"] or 0))
        if fields.get("shuffle") in SHUFFLE_MODES:
            exam.shuffle = fields["shuffle"]
        if fields.get("scoring") in SCORING_MODES:
            exam.scoring = fields["scoring"]
        if "spares" in fields:
            exam.spares = max(0, int(fields["spares"] or 0))
        if "anonymous" in fields:
            exam.anonymous = bool(fields["anonymous"])
        if "booklet_files" in fields:
            exam.booklet_files = bool(fields["booklet_files"])
        if "hide_letters" in fields:
            exam.hide_letters = bool(fields["hide_letters"])
        if "hide_parts" in fields:
            exam.hide_parts = bool(fields["hide_parts"])
        if "blueprint" in fields:
            rows = []
            for row in fields["blueprint"]:
                if not row.get("concept"):
                    continue
                rows.append(BlueprintRow(exam.pool_ref(module, row["pool"]), str(row["concept"]),
                                         max(0, int(row.get("count") or 0)), str(row.get("level") or ""),
                                         float(row.get("points") or 0)))
            exam.blueprint = rows
        if "entries" in fields:
            items: list[ExamQuestion | ExamSection | ExamVignette] = []
            for e in fields["entries"]:
                if e.get("vignette"):
                    items.append(ExamVignette(exam.pool_ref(module, e["pool"]), str(e["vignette"])))
                elif "section" in e:
                    # several concepts as a list; one as `pool` and `concept`, as the page sent it before
                    chosen = e.get("concepts") if isinstance(e.get("concepts"), list) \
                        else [{"pool": e.get("pool"), "concept": e.get("concept")}] if e.get("concept") else []
                    concepts = list(dict.fromkeys((exam.pool_ref(module, c["pool"]), str(c["concept"]))
                                                  for c in chosen if c.get("concept") and c.get("pool")))
                    items.append(ExamSection(str(e["section"] or exam.new_section_id()), str(e.get("title") or ""),
                                             str(e.get("note") or ""), concepts=concepts))
                else:
                    items.append(ExamQuestion(exam.pool_ref(module, e["pool"]), str(e["id"]), float(e["points"])))
            exam.set_flat(items)
            exam.keep_vignettes_together(module)
        exam.save()
        return self._exam_detail(exam)

    @_undoable()
    @_answer
    def assign_vignette(self, exam_path: str, pool_path: str, qid: str, vignette: str) -> dict:
        """Let a question of the exam refer to a vignette, or to none with "": the question changes in its pool, and
        in the exam it moves to the end of the vignette's block, or right behind the block it leaves."""
        exam, module = self._open_exam(exam_path)
        ref = exam.pool_ref(module, pool_path)
        if not any((q.pool, q.id) == (ref, qid) for q in exam.questions):
            raise Refusal("question_not_in_exam", f"{qid} is not in the exam", id=qid)
        pool = Pool.open(pool_path)
        if vignette and not pool.has_vignette(vignette):
            raise Refusal("vignette_missing", f"the pool has no vignette {vignette}", id=vignette)
        editing.save(pool, qid, {"vignette": vignette})
        exam.place_in_vignette(module, ref, qid, vignette)
        exam.save()
        return self._exam_detail(exam)

    @staticmethod
    def _open_exam(exam_path: str) -> tuple[Exam, Module]:
        exam = Exam.open(exam_path)
        if exam.frozen:
            raise Refusal("exam_frozen", f"{exam.title} is frozen; unfreeze it to change it")
        return exam, Module.around(exam.root)

    @_undoable()
    @_answer
    def draw_exam(self, exam_path: str, avoid_other_exams: bool = True) -> dict:
        """Replace the exam's questions by questions drawn by its blueprint; sections stay."""
        exam, module = self._open_exam(exam_path)
        if not exam.blueprint:
            raise Refusal("blueprint_empty", "the exam has no blueprint to draw by")
        report = draw(exam, module, avoid_other_exams=avoid_other_exams)
        exam.save()
        return {**self._exam_detail(exam), "drawn": report.drawn,
                "shortfalls": [{"concept": exam.blueprint[s.row].concept, "wanted": s.wanted, "found": s.found}
                               for s in report.shortfalls]}

    @_undoable()
    @_answer
    def redraw_question(self, exam_path: str, pool_path: str, qid: str) -> dict:
        """Swap one question for another of its concept (and the level its blueprint row asks for); its points stay."""
        exam, module = self._open_exam(exam_path)
        ref = exam.pool_ref(module, pool_path)
        index = next((n for n, q in enumerate(exam.questions) if (q.pool, q.id) == (ref, qid)), None)
        if index is None:
            raise Refusal("question_not_in_exam", f"{qid} is not in the exam", id=qid)
        new = redraw(exam, module, index)
        if new is None:
            raise Refusal("redraw_none", f"the pool has no other question for the place of {qid}", id=qid)
        exam.keep_vignettes_together(module)
        exam.save()
        return {**self._exam_detail(exam), "old": qid, "new": new.id}

    @_undoable()
    @_answer
    def freeze_exam(self, exam_path: str) -> dict:
        """Copy the exam's questions into its folder; it reads them from there and cannot be changed afterwards."""
        exam, module = self._open_exam(exam_path)
        try:
            report = freeze(exam, module)
        except FreezeError as exc:
            raise Refusal(exc.code, str(exc), **exc.params) from None
        return {**self._exam_detail(exam), "copied": report.questions}

    @_undoable()
    @_answer
    def unfreeze_exam(self, exam_path: str) -> dict:
        exam = Exam.open(exam_path)
        unfreeze(exam)
        return self._exam_detail(exam)

    @_answer
    def preview_participants(self, path: str) -> dict:
        """The columns of an examination system's export, the columns Markwise takes for what, and its first rows."""
        try:
            header, rows = participants.read_table(path)
        except participants.ParticipantError as exc:
            raise Refusal(exc.code, str(exc), **exc.params) from None
        except (OSError, ValueError) as exc:
            raise Refusal("participants_unreadable", f"{path} cannot be read: {exc}", path=path) from None
        return {"path": path, "header": header, "rows": rows[:5], "total": len(rows),
                "columns": participants.guess_columns(header)}

    @_undoable()
    @_answer
    def import_participants(self, exam_path: str, path: str, columns: dict) -> dict:
        """Take the participant list from the export; booklet numbers stay with their student numbers."""
        exam = Exam.open(exam_path)
        wanted = {k: str(v) for k, v in (columns or {}).items() if v}
        try:
            report = participants.import_file(exam, path, wanted)
        except participants.ParticipantError as exc:
            raise Refusal(exc.code, str(exc), **exc.params) from None
        return {**self._exam_detail(exam), "imported": {"total": report.total, "added": report.added,
                                                        "kept": report.kept, "removed": report.removed}}

    @_undoable()
    @_answer
    def remove_participants(self, exam_path: str) -> dict:
        exam = Exam.open(exam_path)
        participants.remove(exam)
        return self._exam_detail(exam)

    @_answer
    def print_exam(self, exam_path: str, booklets: int) -> dict:
        """Typeset the booklets, the answer sheet and the answer key into the exam's print folder."""
        exam = Exam.open(exam_path)
        try:
            printed = booklet.print_exam(exam, booklets=booklets)
        except booklet.BookletError as exc:
            raise Refusal(exc.code, str(exc), **exc.params) from None
        return {**self._exam_detail(exam), "folder": str(printed.folder), "pages_per_booklet": printed.pages_per_booklet}

    @_answer
    def exam_items(self, lang: str, refs: list, exam_path: str = "") -> dict:
        """Questions as the booklet shows them, in the exam's language, for the exam page, with the solution: which
        options are correct, the expected answer of a free-text question and the answer per marker, since whoever
        puts an exam together may see them (Nicolas, 2026-12-14). `refs` are [{pool, id}]. A question that cannot be read comes back with `missing`. With the exam's path, a
        frozen exam's questions are read from its own copy."""
        lang = lang if lang in booklet.WORDS else "de"
        exam = Exam.open(exam_path) if exam_path else None
        module = Module.around(exam.root) if exam and exam.frozen else None
        pools: dict[str, Pool] = {}
        items = []
        for ref in refs:
            pool_path, qid = str(ref["pool"]), str(ref["id"])
            try:
                if pool_path not in pools:
                    source = pool_path
                    if module is not None:
                        try:
                            source = exam.pool_root(module, exam.pool_ref(module, pool_path))
                        except KeyError:
                            pass
                    pools[pool_path] = Pool.open(source)
                pool = pools[pool_path]
                item = booklet.item_of(pool, qid, lang)
            except (FileNotFoundError, KeyError, ValueError):
                items.append({"pool": pool_path, "id": qid, "missing": True})
                continue
            items.append({
                "pool": pool_path, "id": qid, "type": item.type, "stem": item.stem, "code": item.code,
                "code_language": item.code_language, "image_columns": item.image_columns, "lines": item.lines,
                "half_points": item.half_points,
                "options": [{"id": o["id"], "text": o["text"], "correct": bool(o["correct"])} for o in item.options],
                "labels": [label["id"] for label in item.labels],
                "answers": {label["id"]: label["answer"] for label in item.labels}, "expected": item.expected,
                "figures": [{"name": path.name, "data": catalog.data_url(path)} for path in item.figures],
                "vignette": {"id": item.vignette.id, "title": item.vignette.title, "text": item.vignette.text,
                             "code": item.vignette.code, "code_language": item.vignette.code_language,
                             "image_columns": item.vignette.image_columns,
                             "figures": [{"name": path.name, "data": catalog.data_url(path)} for path in item.vignette.figures]}
                            if item.vignette else None,
            })
        words = booklet.WORDS[lang]
        return {"items": items, "words": {k: words[k] for k in ("question", "point", "points", "single", "multiple",
                                                                 "labels", "examiners_only", "expected", "vignette_one",
                                                                 "vignette_many")}}

    @_answer
    def open_preview(self, exam_path: str) -> str:
        """Open the preview of the exam in the browser: one sample booklet, typeset afresh on every refresh. Returns
        its address."""
        global _PREVIEW
        import webbrowser

        from .preview import PreviewServer
        exam = Exam.open(exam_path)
        if _PREVIEW is None:
            _PREVIEW = PreviewServer()
        url = _PREVIEW.url_for(str(exam.root))
        webbrowser.open(url)
        return url

    @_answer
    def open_printed(self, exam_path: str, name: str) -> None:
        """Open a PDF of the exam's last print in the program Windows uses for it."""
        files = {f["name"]: f["path"] for f in booklet.printed_files(Exam.open(exam_path))}
        if name not in files:
            raise Refusal("file_missing", f"{name} has not been printed", path=name)
        if sys.platform == "win32":
            os.startfile(files[name])  # noqa: S606 (a file Markwise wrote into the exam's print folder)

    # --- scans and doubtful cases ------------------------------------------------------

    @staticmethod
    def _scans(step, *args, **kwargs) -> dict:
        try:
            return step(*args, **kwargs)
        except scans.ScanError as exc:
            raise Refusal(exc.code, str(exc), **exc.params) from None

    @_answer
    def read_scans(self, exam_path: str, files: list) -> dict:
        """Read scanned PDFs into the exam, one after the other; `scan_progress` says how far it got meanwhile."""
        exam = Exam.open(exam_path)
        result = None
        try:
            for n, file in enumerate(files, 1):
                name = Path(file).name

                def progress(page, total, name=name, n=n):
                    self._scan_progress = {"file": name, "file_number": n, "files": len(files), "page": page,
                                           "pages": total}

                result = self._scans(scans.read_scan, exam, Path(file), progress)
        finally:
            self._scan_progress = None
        return result if result is not None else self._scans(scans.summary, exam)

    @_answer
    def scan_progress(self) -> dict | None:
        return getattr(self, "_scan_progress", None)

    @_answer
    def scan_summary(self, exam_path: str) -> dict:
        """The booklets as read so far, the doubtful cases and the problems."""
        return self._scans(scans.summary, Exam.open(exam_path))

    @_answer
    def forget_scan(self, exam_path: str, file: str) -> dict:
        return self._scans(scans.remove_scan, Exam.open(exam_path), file)

    @_undoable()
    @_answer
    def decide_case(self, exam_path: str, key: str, value=None) -> dict:
        """A person's decision on a doubtful case, noted with the name Markwise uses for changes; None takes it back."""
        from ..question import default_author
        return self._scans(scans.decide, Exam.open(exam_path), key, value, by=default_author())

    @_answer
    def scan_crop(self, exam_path: str, crop: str) -> str:
        """The image crop of a doubtful case as a data URL; only files in the exam's crop folder."""
        import base64
        folder = (scans.folder_of(Exam.open(exam_path)) / scans.CROPS).resolve()
        path = (folder.parent / crop).resolve()
        if path.parent != folder or path.suffix != ".png" or not path.is_file():
            raise Refusal("file_missing", f"{crop} is not an image crop of this exam", path=crop)
        return "data:image/png;base64," + base64.b64encode(path.read_bytes()).decode("ascii")

    @_answer
    def booklet_view(self, exam_path: str, booklet: str) -> dict:
        """A booklet page by page as read, with every box on its page and what counts after the decisions."""
        return self._scans(scans.booklet_view, Exam.open(exam_path), booklet)

    @_answer
    def scan_page(self, exam_path: str, booklet: str, page: int) -> str:
        """The image of a booklet page as read, straightened and upright, as a data URL."""
        import base64
        path = self._scans(scans.page_view, Exam.open(exam_path), booklet, int(page))
        return "data:image/jpeg;base64," + base64.b64encode(path.read_bytes()).decode("ascii")

    @_answer
    def open_scans_folder(self, exam_path: str) -> None:
        folder = scans.folder_of(Exam.open(exam_path))
        if not folder.is_dir():
            raise Refusal("file_missing", "no scan has been read yet", path=folder)
        if sys.platform == "win32":
            os.startfile(folder)  # noqa: S606 (the exam's own scan folder)

    # --- grading -------------------------------------------------------------------------

    @staticmethod
    def _grading(step, *args, **kwargs) -> dict:
        from .. import grading
        try:
            return step(*args, **kwargs)
        except grading.GradingError as exc:
            raise Refusal(exc.code, str(exc), **exc.params) from None

    @_answer
    def grade_exam(self, exam_path: str) -> dict:
        """Points, pass mark, grades and item analysis from the scans read so far."""
        from .. import grading
        return self._grading(grading.grade, Exam.open(exam_path))

    @_undoable()
    @_answer
    def strike_question(self, exam_path: str, number: int, on: bool) -> dict:
        from .. import grading
        from ..question import default_author
        return self._grading(grading.strike, Exam.open(exam_path), int(number), bool(on), by=default_author())

    @_undoable()
    @_answer
    def set_grading_key(self, exam_path: str, key: dict | None) -> dict:
        """The exam's own pass mark and grade steps; None brings back those of the regulations."""
        from .. import grading
        from ..question import default_author
        return self._grading(grading.set_key, Exam.open(exam_path), key, by=default_author())

    @_answer
    def write_results(self, exam_path: str) -> str:
        """The results workbook in the exam folder, opened in Excel."""
        from .. import grading
        path = self._grading(grading.write_results, Exam.open(exam_path))
        if sys.platform == "win32" and self._window is not None:
            os.startfile(path)  # noqa: S606 (a file Markwise just wrote into the exam folder)
        return str(path)

    @_answer
    def copy_chart(self, data_url: str) -> None:
        """A chart of the results as a picture on the clipboard, where the browser engine does not put it there."""
        import base64
        from .clipboard import ClipboardError, copy_png
        head, _, data = data_url.partition(",")
        if head != "data:image/png;base64" or not data:
            raise Refusal("chart_invalid", "a chart comes as a PNG data URL")
        try:
            copy_png(base64.b64decode(data))
        except ClipboardError as exc:
            raise Refusal("chart_clipboard", str(exc)) from None

    @_answer
    def save_chart(self, exam_path: str, name: str, data_url: str) -> str:
        """A chart of the results as a PNG in the exam's folder `Grafiken` (`Charts`), named by its title."""
        import base64
        import re
        exam = Exam.open(exam_path)
        head, _, data = data_url.partition(",")
        if head != "data:image/png;base64" or not data:
            raise Refusal("chart_invalid", "a chart comes as a PNG data URL")
        safe = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", name).strip(" .") or "Chart"
        folder = exam.root / CHART_FOLDERS.get(user_settings.load().language, CHART_FOLDERS["de"])
        folder.mkdir(exist_ok=True)
        path = folder / f"{safe}.png"
        path.write_bytes(base64.b64decode(data))
        return str(path)

    # --- newer releases ------------------------------------------------------------------

    @_answer
    def check_update(self, force: bool = False) -> dict:
        """Whether GitHub has a newer release; asks at most every six hours unless `force`."""
        import time
        from .. import updates
        if force or self._update is None or time.monotonic() - self._update_at > 6 * 3600:
            self._update = updates.check()
            self._update_at = time.monotonic()
        return {**self._update, "program_folder": str(updates.program_folder() or ""),
                "downloads": str(updates.downloads_folder())}

    @_answer
    def download_update(self) -> dict:
        """Save the newest release's ZIP and the steps into the Downloads folder and show them in Explorer;
        `update_progress` says how far it got meanwhile."""
        from .. import updates
        release = (self._update or {}).get("latest")
        if not release or not self._update.get("newer"):
            raise Refusal("update_none", "there is no newer release to download")
        lang = user_settings.load().language
        self._update_progress = {"done": 0, "total": int(release.get("size") or 0)}
        try:
            path = updates.download(release, progress=lambda done, total: self._update_progress.update(
                done=done, total=total), lang=lang)
        except updates.UpdateError as exc:
            raise Refusal(exc.code, str(exc), **exc.params) from None
        finally:
            self._update_progress = None
        if sys.platform == "win32" and self._window is not None:
            import subprocess
            subprocess.Popen(f'explorer /select,"{path}"')  # noqa: S602,S607 (shows the file Markwise just saved)
        return {"zip": str(path), "steps": str(updates.steps_file(release, path, lang))}

    @_answer
    def install_update(self) -> dict:
        """Download the newest release, test it and hand over to it; the window closes a moment later and the new
        version opens. `update_progress` gives the phase meanwhile (download, unpack, check, restart)."""
        from .. import updates
        release = (self._update or {}).get("latest")
        if not release or not self._update.get("newer"):
            raise Refusal("update_none", "there is no newer release to install")
        program = updates.program_folder()
        if program is None:
            raise Refusal("update_repo", "Markwise runs from the repository; update it with git pull")
        self._update_progress = {"phase": "download", "done": 0, "total": int(release.get("size") or 0)}
        try:
            path = updates.fetch(release, progress=lambda done, total: self._update_progress.update(
                done=done, total=total))
            try:
                updates.install(path, program, phase=lambda name: self._update_progress.update(phase=name))
            finally:
                path.unlink(missing_ok=True)
        except updates.UpdateError as exc:
            self._update_progress = None
            raise Refusal(exc.code, str(exc), **exc.params) from None
        self._restarting = True
        if self._window is not None:
            import threading
            threading.Timer(1.0, self._window.destroy).start()  # after this answer has reached the window
        return {"version": release["version"]}

    @_answer
    def update_report(self) -> dict | None:
        """How the last update went, once after it: {from, to, ok, error}."""
        from .. import updates
        return updates.take_report()

    @_answer
    def update_progress(self) -> dict | None:
        return self._update_progress

    @_answer
    def open_release_page(self) -> None:
        """The page of the newest release on GitHub, in the browser."""
        import webbrowser
        from .. import updates
        url = ((self._update or {}).get("latest") or {}).get("url") or updates.RELEASE_PAGES
        if not url.startswith(updates.RELEASE_PAGES):
            raise Refusal("update_link", f"{url} is not a page of Markwise's releases")
        webbrowser.open(url)
