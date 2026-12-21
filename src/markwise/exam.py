"""An exam: exam.toml in its own folder below the module, with the questions chosen by hand, in their order, and
their points, and optionally divided into sections ("Teil A", "Teil B" …). A section starts before a question and
runs until the next section; the questions are numbered straight through.

While an exam is being put together it refers to its questions in the module's pools. A blueprint says how many
questions of which concept (and level) it should have, and Markwise can draw them (see `draw`). Freezing the exam
(see `freeze`) copies its questions into the exam folder so that it stays complete whatever happens to the pools;
from then on it reads them from there and cannot be changed any more.
"""

from __future__ import annotations

import datetime
import math
import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

import tomli_w

from .checks import ERROR, NOTE, WARNING, Finding, check_question
from .module import EXAM_FILE, Module
from .pool import Pool
from .question import default_author

ANSWER_MODES = ("sheet", "inline")  # a separate answer sheet, or the boxes right below each question
SHUFFLE_MODES = ("none", "groups", "individual", "options")  # see `shuffle`
# How a multiple-choice question with several correct options scores (see `grading`): all or nothing, or partly
SCORING_MODES = ("all", "partial")
LANGUAGES = ("de", "en")
UNSAFE = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def suggest_points(seconds: int | None, labels: int = 0) -> float:
    """One point per minute of answering time, rounded to half points, at least one; a labelling question gets one
    point per marker."""
    if labels:
        return float(labels)
    if not seconds:
        return 1.0
    return max(1.0, round(seconds / 60 * 2) / 2)


def semester_of(date: datetime.date) -> str:
    """The semester an exam date falls in: April to September is the summer semester, October to March the winter."""
    if 4 <= date.month <= 9:
        return f"{date.year} - SS"
    start = date.year if date.month >= 10 else date.year - 1
    return f"{start}-{str(start + 1)[2:]} - WS"


def folder_title(title: str) -> str:
    """A title as part of a folder name: without characters Windows does not allow."""
    return re.sub(r"\s+", " ", UNSAFE.sub("", title)).strip(" .") or "Klausur"


@dataclass
class ExamQuestion:
    pool: str  # the pool as the module refers to it
    id: str
    points: float


@dataclass
class ExamSection:
    id: str  # stable while the exam is put together, for the interface
    title: str
    note: str = ""  # a few words for the students below the title
    before: int = 0  # the section starts before this question (0-based); len(questions) for one at the end
    # the concepts the section draws from, none, one or several: (pool as the module refers to it, concept)
    concepts: list[tuple[str, str]] = field(default_factory=list)


def _section_concepts(raw: dict) -> list[tuple[str, str]]:
    """The concepts of a section in exam.toml: a list `concepts` of pool and concept, or, as before there could be
    several and still for a single one, `pool` and `concept`."""
    if isinstance(raw.get("concepts"), list):
        return [(str(c.get("pool", "")), str(c["concept"])) for c in raw["concepts"] if isinstance(c, dict) and c.get("concept")]
    return [(str(raw.get("pool", "")), str(raw["concept"]))] if raw.get("concept") else []


def _section_concepts_toml(section: ExamSection) -> dict:
    """A single concept is written as before, so that older versions of Markwise still read it."""
    if len(section.concepts) == 1:
        return {"pool": section.concepts[0][0], "concept": section.concepts[0][1]}
    if section.concepts:
        return {"concepts": [{"pool": pool, "concept": concept} for pool, concept in section.concepts]}
    return {}


@dataclass
class ExamVignette:
    """A vignette in the exam: its questions follow it as one block. It starts before a question like a section;
    `after` says how many sections starting at the same place come before it, so that an empty vignette at the end of
    one section does not slip into the next."""
    pool: str  # the pool as the module refers to it
    id: str
    before: int = 0
    after: int = 0

    @property
    def key(self) -> str:
        return f"{self.pool}|{self.id}"


@dataclass
class BlueprintRow:
    """So many questions of a concept, optionally of one level, optionally with fixed points each."""
    pool: str  # the pool as the module refers to it
    concept: str
    count: int
    level: str = ""  # "" for any level
    points: float = 0  # 0: points from each question's time

    def to_toml(self) -> dict:
        return {k: v for k, v in (("pool", self.pool), ("concept", self.concept), ("level", self.level),
                                  ("count", self.count), ("points", self.points)) if v not in ("", 0)}


@dataclass
class Frozen:
    """When and by whom an exam was frozen, and where its copies of the pools lie inside the exam folder."""
    at: str
    by: str
    folder: str
    pools: dict[str, str]  # pool as the module refers to it -> folder below `folder`


class ExamFrozen(Exception):
    """A frozen exam cannot be changed."""


@dataclass
class Exam:
    root: Path
    title: str
    date: str
    semester: str
    language: str = "de"
    answers: str = "sheet"
    examiners: list[str] = field(default_factory=list)
    questions: list[ExamQuestion] = field(default_factory=list)
    sections: list[ExamSection] = field(default_factory=list)
    vignettes: list[ExamVignette] = field(default_factory=list)
    created_by: str = ""
    created_at: str = ""
    duration: int = 0  # minutes; 0 when not set
    blueprint: list[BlueprintRow] = field(default_factory=list)
    shuffle: str = "none"
    seed: int = 0  # fixes the shuffled orders, so that printing again gives the same booklets
    spares: int = 0  # anonymous booklets printed in addition to the personalised ones
    anonymous: bool = False  # booklets without names even with a participant list; names come by the student number
    booklet_files: bool = False  # each booklet also as a PDF of its own, so that a printer staples each job by itself
    scoring: str = "all"  # fixed beforehand with the points, as § 5 (3) c AT asks for the weights
    hide_letters: bool = False  # the letters a, b, c … beside the options left out, where nothing needs them
    hide_parts: bool = False  # the cover without the list of the exam's parts and their points
    frozen: Frozen | None = None

    @property
    def file(self) -> Path:
        return self.root / EXAM_FILE

    @property
    def letters(self) -> bool:
        """Whether the booklet prints the letters a, b, c … beside the options. A shuffled exam needs them, because
        the answer key names the options of each booklet by them, and so does an answer sheet, whose boxes stand in
        a row under the letters; otherwise they can be left out."""
        return not self.hide_letters or self.shuffle != "none" or self.answers == "sheet"

    @classmethod
    def open(cls, path: Path | str) -> "Exam":
        path = Path(path)
        root = path.parent if path.name == EXAM_FILE else path
        with open(root / EXAM_FILE, "rb") as f:
            raw = tomllib.load(f)
        return cls(
            root=root,
            title=str(raw.get("title", root.name)),
            date=str(raw.get("date", "")),
            semester=str(raw.get("semester", "")),
            language=str(raw.get("language", "de")),
            answers=str(raw.get("answers", "sheet")),
            examiners=[str(e) for e in raw.get("examiners", [])],
            questions=[ExamQuestion(str(q["pool"]), str(q["id"]), float(q.get("points", 1)))
                       for q in raw.get("questions", [])],
            sections=[ExamSection(str(s.get("id") or f"s{i + 1}"), str(s.get("title", "")), str(s.get("note", "")),
                                  int(s.get("before", 0)), _section_concepts(s))
                      for i, s in enumerate(raw.get("sections", []))],
            vignettes=[ExamVignette(str(v["pool"]), str(v["id"]), int(v.get("before", 0)), int(v.get("after", 0)))
                       for v in raw.get("vignettes", []) if v.get("pool") and v.get("id")],
            created_by=str(raw.get("created_by", "")),
            created_at=str(raw.get("created_at", "")),
            duration=int(raw.get("duration", 0)),
            blueprint=[BlueprintRow(str(b["pool"]), str(b["concept"]), int(b.get("count", 0)), str(b.get("level", "")),
                                    float(b.get("points", 0))) for b in raw.get("blueprint", [])],
            shuffle=str(raw.get("shuffle")) if raw.get("shuffle") in SHUFFLE_MODES else "none",
            seed=int(raw.get("seed", 0)),
            spares=int(raw.get("spares", 0)),
            anonymous=bool(raw.get("anonymous", False)),
            booklet_files=bool(raw.get("booklet_files", False)),
            scoring=str(raw.get("scoring")) if raw.get("scoring") in SCORING_MODES else "all",
            hide_letters=bool(raw.get("hide_letters", False)),
            hide_parts=bool(raw.get("hide_parts", False)),
            frozen=_frozen(raw.get("frozen")),
        )

    @classmethod
    def create(cls, module: Module, title: str, date: str, language: str = "de", answers: str = "sheet",
               semester: str = "", author: str | None = None) -> "Exam":
        title = title.strip()
        if not title:
            raise ValueError("an exam needs a title")
        day = datetime.date.fromisoformat(date)
        if language not in LANGUAGES:
            raise ValueError(f"unknown language {language}")
        if answers not in ANSWER_MODES:
            raise ValueError(f"unknown answer mode {answers}")
        semester = semester.strip() or semester_of(day)
        root = module.new_exam_folder(semester, day.isoformat(), folder_title(title))
        if (root / EXAM_FILE).exists():
            raise FileExistsError(f"{root} already holds an exam")
        root.mkdir(parents=True, exist_ok=True)
        exam = cls(root, title, day.isoformat(), semester, language, answers,
                   created_by=default_author() if author is None else author, created_at=datetime.date.today().isoformat())
        exam.save()
        return exam

    def rename(self, module: Module, title: str, date: str) -> None:
        """Give the exam a new title or date; its folder follows, into another semester if the date says so.
        Printed booklets and everything else in the folder move with it."""
        self.ensure_open()
        title = title.strip()
        if not title:
            raise ValueError("an exam needs a title")
        day = datetime.date.fromisoformat(date)
        semester = semester_of(day)
        target = module.new_exam_folder(semester, day.isoformat(), folder_title(title))
        same = target.exists() and target.samefile(self.root)  # also a change of case only, on Windows
        if target.exists() and not same:
            raise FileExistsError(f"{target} exists already")
        if target != self.root:
            target.parent.mkdir(parents=True, exist_ok=True)
            self.root.rename(target)
            self.root = target
        self.title, self.date, self.semester = title, day.isoformat(), semester
        self.save()

    def save(self) -> None:
        data = {
            "title": self.title,
            "date": self.date,
            "semester": self.semester,
            "language": self.language,
            "answers": self.answers,
            "examiners": self.examiners,
            "created_by": self.created_by,
            "created_at": self.created_at,
            "duration": self.duration,
            "shuffle": "" if self.shuffle == "none" else self.shuffle,
            "seed": self.seed,
            "spares": self.spares,
            "anonymous": self.anonymous,
            "booklet_files": self.booklet_files,
            "scoring": "" if self.scoring == "all" else self.scoring,
            "hide_letters": self.hide_letters,
            "hide_parts": self.hide_parts,
            "blueprint": [row.to_toml() for row in self.blueprint],
            "questions": [{"pool": q.pool, "id": q.id, "points": q.points} for q in self.questions],
            "sections": [{**{k: v for k, v in (("id", s.id), ("title", s.title), ("note", s.note), ("before", s.before))
                             if v != ""}, **_section_concepts_toml(s)} for s in self.sections],
            "vignettes": [{k: v for k, v in (("pool", g.pool), ("id", g.id), ("before", g.before), ("after", g.after))
                           if v != 0 or k == "before"} for g in self.vignettes],
        }
        if self.frozen:
            data["frozen"] = {"at": self.frozen.at, "by": self.frozen.by, "folder": self.frozen.folder,
                              "pools": self.frozen.pools}
        self.file.write_text(tomli_w.dumps({k: v for k, v in data.items() if v not in ("", None, [], 0)
                                            or k == "questions"}), encoding="utf-8")

    # --- frozen or open ----------------------------------------------------------------------

    def ensure_open(self) -> None:
        if self.frozen:
            raise ExamFrozen(f"{self.title} is frozen")

    def pool_root(self, module: Module, ref: str) -> Path:
        """Where the exam reads a pool: the module's pool while the exam is open, its own copy once it is frozen."""
        if self.frozen and ref in self.frozen.pools:
            return self.root / self.frozen.folder / self.frozen.pools[ref]
        return module.pool_root(ref)

    def open_pool(self, module: Module, ref: str) -> Pool:
        return Pool.open(self.pool_root(module, ref))

    # --- sections ------------------------------------------------------------------------

    def flat(self) -> list[ExamQuestion | ExamSection | ExamVignette]:
        """Questions, sections and vignettes in one list, each section and vignette right before its first question."""
        n = len(self.questions)
        sections: dict[int, list[ExamSection]] = {}
        for section in sorted(self.sections, key=lambda s: s.before):  # stable: the same place keeps the order
            sections.setdefault(min(section.before, n), []).append(section)
        vignettes: dict[int, list[ExamVignette]] = {}
        for vignette in sorted(self.vignettes, key=lambda v: (v.before, v.after)):
            vignettes.setdefault(min(vignette.before, n), []).append(vignette)
        out: list[ExamQuestion | ExamSection | ExamVignette] = []
        for i in range(n + 1):
            here = sections.get(i, [])
            for k in range(len(here) + 1):
                out.extend(v for v in vignettes.get(i, []) if min(v.after, len(here)) == k)
                if k < len(here):
                    out.append(here[k])
            if i < n:
                out.append(self.questions[i])
        return out

    def set_flat(self, items: list[ExamQuestion | ExamSection | ExamVignette]) -> None:
        """Take questions, sections and vignettes from one list, as `flat` gives it."""
        self.ensure_open()
        self.questions, self.sections, self.vignettes = [], [], []
        sections_here = 0  # sections since the last question
        for item in items:
            if isinstance(item, ExamSection):
                item.before = len(self.questions)
                self.sections.append(item)
                sections_here += 1
            elif isinstance(item, ExamVignette):
                item.before, item.after = len(self.questions), sections_here
                self.vignettes.append(item)
            else:
                self.questions.append(item)
                sections_here = 0

    def vignettes_of(self, module: Module) -> list[str | None]:
        """For each question in its place: the vignette it refers to, as pool|vignette, or None."""
        pools: dict[str, Pool | None] = {}
        out: list[str | None] = []
        for entry in self.questions:
            if entry.pool not in pools:
                root = self.pool_root(module, entry.pool)
                pools[entry.pool] = Pool.open(root) if (root / "pool.toml").exists() else None
            try:
                vid = str(pools[entry.pool].find(entry.id).get("vignette") or "") if pools[entry.pool] else ""
            except KeyError:
                vid = ""
            out.append(f"{entry.pool}|{vid}" if vid else None)
        return out

    def keep_vignettes_together(self, module: Module) -> None:
        """The questions of a vignette follow it as one block, in the order they had. A vignette whose questions are
        in the exam without it comes in before the first of them; one named twice stays once. A vignette may stand
        without questions while the exam is put together."""
        self.set_flat(self.flat_together(module))

    def flat_together(self, module: Module) -> list[ExamQuestion | ExamSection | ExamVignette]:
        """`flat`, with the vignettes where `keep_vignettes_together` puts them; for exams saved before vignettes
        were elements of their own, and for frozen ones, which cannot change."""
        keys = dict(zip([id(q) for q in self.questions], self.vignettes_of(module)))
        items = self.flat()
        members: dict[str, list[ExamQuestion]] = {}
        for item in items:
            if isinstance(item, ExamQuestion) and keys.get(id(item)):
                members.setdefault(keys[id(item)], []).append(item)
        named = {item.key for item in items if isinstance(item, ExamVignette)}
        placed: set[str] = set()
        out: list[ExamQuestion | ExamSection | ExamVignette] = []
        for item in items:
            if isinstance(item, ExamVignette):
                if item.key not in placed:
                    placed.add(item.key)
                    out.append(item)
                    out.extend(members.get(item.key, []))
            elif isinstance(item, ExamQuestion) and keys.get(id(item)):
                key = keys[id(item)]
                if key in placed or key in named:
                    continue  # it stands behind its vignette
                pool, vid = key.split("|", 1)
                placed.add(key)
                out.append(ExamVignette(pool, vid))
                out.extend(members[key])
            else:
                out.append(item)
        return out

    def place_in_vignette(self, module: Module, pool_ref: str, qid: str, vignette: str) -> None:
        """Put a question at the end of the block of `vignette` (which it refers to now), or, with "", right behind
        the block it left."""
        items = self.flat_together(module)
        index = next(i for i, x in enumerate(items) if isinstance(x, ExamQuestion) and (x.pool, x.id) == (pool_ref, qid))
        question = items.pop(index)
        if vignette:
            key = f"{pool_ref}|{vignette}"
            start = next((i for i, x in enumerate(items) if isinstance(x, ExamVignette) and x.key == key), None)
            if start is None:
                items.insert(index, ExamVignette(pool_ref, vignette))
                start = index
            keys = dict(zip([id(q) for q in self.questions], self.vignettes_of(module)))
            end = start + 1
            while end < len(items) and isinstance(items[end], ExamQuestion) and keys.get(id(items[end])) == key:
                end += 1
            items.insert(end, question)
        else:
            block = index - 1
            while block >= 0 and not isinstance(items[block], (ExamVignette, ExamSection)):
                block -= 1
            end = index
            if block >= 0 and isinstance(items[block], ExamVignette):
                keys = dict(zip([id(q) for q in self.questions], self.vignettes_of(module)))
                while end < len(items) and isinstance(items[end], ExamQuestion) and keys.get(id(items[end])) == items[block].key:
                    end += 1
            items.insert(end, question)
        self.set_flat(items)
        self.keep_vignettes_together(module)

    def new_section_id(self) -> str:
        taken = {s.id for s in self.sections}
        return next(f"s{n}" for n in range(1, len(taken) + 2) if f"s{n}" not in taken)

    def section_of(self, index: int) -> ExamSection | None:
        """The section a question (by its place) belongs to, if any."""
        found = None
        for section in sorted(self.sections, key=lambda s: s.before):
            if section.before <= index:
                found = section
        return found

    # --- the questions ---------------------------------------------------------------------

    def pool_ref(self, module: Module, pool_path: Path | str) -> str:
        """How the module refers to a pool given by its folder."""
        target = Path(pool_path).resolve()
        for ref in module.pools:
            if module.pool_root(ref) == target:
                return ref
        raise KeyError(f"{pool_path} is not a pool of this module")

    def add(self, module: Module, pool_path: Path | str, qid: str, points: float | None = None) -> ExamQuestion:
        self.ensure_open()
        ref = self.pool_ref(module, pool_path)
        if any(q.pool == ref and q.id == qid for q in self.questions):
            raise ValueError(f"{qid} is in the exam already")
        question = Pool.open(module.pool_root(ref)).find(qid)
        entry = ExamQuestion(ref, qid, float(points) if points is not None else suggest_points(question.get("time_seconds"), len(question.labels)))
        self.questions.append(entry)
        if question.get("vignette"):
            self.keep_vignettes_together(module)
        return entry

    def total_points(self) -> float:
        return sum(q.points for q in self.questions)

    def section_points(self, section: ExamSection) -> float:
        return sum(q.points for i, q in enumerate(self.questions) if self.section_of(i) is section)

    # --- checking ------------------------------------------------------------------------

    def check(self, module: Module) -> list[Finding]:
        """What keeps the exam from being printed (errors) or deserves a look (warnings)."""
        out: list[Finding] = []

        def add(severity, qid, code, message, **params):
            out.append(Finding(severity, qid, message, None, code, {k: str(v) for k, v in params.items()}))

        if not self.questions:
            add(NOTE, None, "exam_empty", "the exam has no questions yet")
        if len(self.examiners) < 2:
            add(NOTE, None, "exam_examiners", "fewer than two examiners are entered", count=len(self.examiners))
        if self.language == "en" and not module.name_en:
            add(WARNING, None, "exam_module_name_en", f"the module has no English name; the cover shows "
                f"{module.name}", name=module.name)
        pools: dict[str, Pool | None] = {}
        parents: dict[str, list[str]] = {}
        seen = set()
        seconds = 0
        kinds: list[tuple[str, str, str]] = []  # (pool, concept, level) of each question, for the blueprint
        blocks: list[str | None] = []  # the vignette of each question in its place, as pool|vignette
        for index, entry in enumerate(self.questions):
            if entry.pool not in pools:
                root = self.pool_root(module, entry.pool)
                pools[entry.pool] = Pool.open(root) if (root / "pool.toml").exists() else None
            pool = pools[entry.pool]
            key = (entry.pool, entry.id)
            if key in seen:
                add(ERROR, entry.id, "exam_duplicate", f"{entry.id} is in the exam twice", id=entry.id)
            seen.add(key)
            if pool is None:
                add(ERROR, entry.id, "exam_pool_missing", f"the pool of {entry.id} is not found", id=entry.id)
                continue
            try:
                question = pool.find(entry.id)
            except KeyError:
                add(ERROR, entry.id, "exam_question_missing", f"{entry.id} is not in its pool any more", id=entry.id)
                continue
            if question.status == "retired":
                add(ERROR, entry.id, "exam_retired", f"{entry.id} is retired", id=entry.id)
            elif not question.usable:
                add(ERROR, entry.id, "exam_not_released", f"{entry.id} is not released", id=entry.id)
            if not question.exam:
                add(WARNING, entry.id, "exam_not_for_exams", f"{entry.id} is not meant for exams", id=entry.id)
            if any(f.severity == ERROR for f in check_question(question, pool)):
                add(ERROR, entry.id, "exam_question_errors", f"{entry.id} has errors", id=entry.id)
            elif question.type in ("single", "multiple") and len(question.options) < pool.settings.min_options:
                # Allowed in a quiz, never in an exam (§ 5 (3) a AT).
                add(ERROR, entry.id, "exam_few_options", f"{entry.id} has {len(question.options)} options, an exam "
                    f"needs {pool.settings.min_options}", id=entry.id, count=len(question.options),
                    min=pool.settings.min_options)
            stem = question.get("stem")
            if not (isinstance(stem, dict) and str(stem.get(self.language) or "").strip()):
                add(ERROR, entry.id, "exam_language", f"{entry.id} has no text in {self.language}", id=entry.id, lang=self.language)
            if not entry.points > 0 or math.isnan(entry.points):
                add(ERROR, entry.id, "exam_points", f"{entry.id} needs more than 0 points", id=entry.id)
            elif question.type == "labels" and question.labels:
                # each marker counts the same; a share that is not a whole or half point makes odd totals
                each = entry.points / len(question.labels)
                if abs(each * 2 - round(each * 2)) > 1e-9:
                    add(WARNING, entry.id, "exam_label_points", f"{entry.id}: {entry.points:g} points over "
                        f"{len(question.labels)} markers give {each:.2f} each", id=entry.id, points=f"{entry.points:g}",
                        count=len(question.labels), each=f"{each:.2f}".rstrip("0").rstrip("."))
            section = self.section_of(index)
            if section and section.concepts and (entry.pool, question.concept) not in section.concepts:
                add(WARNING, entry.id, "exam_section_concept", f"{entry.id} is not about any concept of {section.title}",
                    id=entry.id, title=section.title)
            family = question.variant_of or question.id
            parents.setdefault(f"{entry.pool}|{family}", []).append(entry.id)
            seconds += int(question.get("time_seconds") or 0)
            vid = str(question.get("vignette") or "")
            key = f"{entry.pool}|{vid}" if vid else None
            if key and key not in blocks:  # a vignette stands once, before the first of its questions
                if pool.has_vignette(vid):
                    vignette = pool.find_vignette(vid)
                    if not vignette.text(self.language).strip():
                        add(ERROR, entry.id, "exam_vignette_language", f"the vignette of {entry.id} has no text in "
                            f"{self.language}", id=entry.id, vignette=vid, lang=self.language)
            elif key and blocks[-1] != key:
                add(WARNING, entry.id, "exam_vignette_split", f"{entry.id} stands apart from the other questions of "
                    f"its vignette", id=entry.id, vignette=vid)
            blocks.append(key)
            kinds.append((entry.pool, question.concept, question.level))
        for vignette in self.vignettes:
            if vignette.pool not in pools:
                root = self.pool_root(module, vignette.pool)
                pools[vignette.pool] = Pool.open(root) if (root / "pool.toml").exists() else None
            if pools[vignette.pool] is None or not pools[vignette.pool].has_vignette(vignette.id):
                add(ERROR, None, "exam_vignette_missing", f"the vignette {vignette.id} is not in its pool", vignette=vignette.id)
            elif vignette.key not in blocks:
                add(WARNING, None, "exam_vignette_empty", f"no question of the exam refers to the vignette {vignette.id}; "
                    "it is not printed", vignette=vignette.id)
        if self.duration and seconds > self.duration * 60:
            add(WARNING, None, "exam_too_long", f"the questions take {math.ceil(seconds / 60)} minutes, the exam lasts "
                f"{self.duration}", minutes=math.ceil(seconds / 60), duration=self.duration)
        fitting = [0] * len(self.blueprint)  # each question counts for the first row it fits
        for kind in kinds:
            for i, row in enumerate(self.blueprint):
                if kind[:2] == (row.pool, row.concept) and (not row.level or kind[2] == row.level):
                    fitting[i] += 1
                    break
        for row, has in zip(self.blueprint, fitting):
            if has != row.count:
                add(WARNING, None, "exam_blueprint", f"blueprint for {row.concept}: {row.count} asked for, "
                    f"{has} in the exam", concept=row.concept, level=row.level, wanted=row.count, has=has)
        for section in self.sections:
            if not section.title.strip():
                add(WARNING, None, "exam_section_title", "a section has no title", section=section.id)
            if not any(self.section_of(i) is section for i in range(len(self.questions))):
                add(WARNING, None, "exam_section_empty", f"section {section.title} has no questions",
                    section=section.id, title=section.title)
        for ids in parents.values():
            if len(ids) > 1:
                add(WARNING, ids[0], "exam_same_family", f"{', '.join(ids)} are variants of the same question",
                    ids=", ".join(ids))
        return out


def _frozen(raw) -> Frozen | None:
    if not isinstance(raw, dict):
        return None
    return Frozen(str(raw.get("at", "")), str(raw.get("by", "")), str(raw.get("folder", "")),
                  {str(k): str(v) for k, v in (raw.get("pools") or {}).items()})


def exams_of(module: Module) -> list[Exam]:
    return [Exam.open(path) for path in module.exams()]
