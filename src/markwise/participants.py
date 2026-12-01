"""The participants of an exam: imported from the export of the examination system, kept in the exam folder.

The export is a CSV, tab-separated text or Excel file with one row per participant. Lines above the column headings,
such as the exam number and title HISinOne writes first, are skipped. Which column holds the student number and which
the name differs between systems, so the import takes a mapping (student_number, and either name or last_name and
first_name); `guess_columns` proposes one from the column headings, and the app remembers the one last used.

Every participant gets a booklet number. Numbers stay with their student number when the list is imported again
(late registrations get the next free numbers, withdrawn participants drop out), so that booklets already printed
stay valid. The list lies in the exam folder as `Teilnehmende.csv` (or `Participants.csv` for an exam in English),
readable in Excel; it never goes anywhere else.
"""

from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass
from pathlib import Path

from .exam import Exam

FILES = {"de": "Teilnehmende.csv", "en": "Participants.csv"}
HEADINGS = {"de": ("Heft", "Matrikelnummer", "Nachname", "Vorname"),
            "en": ("Booklet", "Student number", "Last name", "First name")}
FIELDS = ("student_number", "name", "last_name", "first_name")
HEADER_SEARCH = 10  # how many lines at the top may come before the column headings
MIDDLE_NAMES = ("mittelname", "middlename", "zweitname")

# Column headings as examination systems and learning platforms write them, lower case, without punctuation.
GUESSES = {
    "student_number": ("matrikelnummer", "matrikelnr", "matrnr", "matrikel", "studentnumber", "studentid",
                       "registrationnumber", "matriculationnumber", "mtknr"),
    "last_name": ("nachname", "name", "lastname", "surname", "familyname"),
    "first_name": ("vorname", "firstname", "givenname", "forename"),
}


class ParticipantError(Exception):
    def __init__(self, code: str, message: str, **params):
        super().__init__(message)
        self.code = code
        self.params = {k: str(v) for k, v in params.items()}


@dataclass
class Participant:
    booklet: int
    student_number: str
    last_name: str
    first_name: str = ""

    @property
    def name(self) -> str:
        return f"{self.first_name} {self.last_name}".strip()


@dataclass
class ImportReport:
    total: int
    added: int
    kept: int
    removed: int


def _key(heading: str) -> str:
    return re.sub(r"[^a-z]", "", heading.lower().replace("ä", "ae").replace("ö", "oe").replace("ü", "ue"))


# --- reading an export ---------------------------------------------------------------------------


def read_table(path: Path | str) -> tuple[list[str], list[list[str]]]:
    """Column headings and rows of a CSV, text or Excel file; empty rows are left out.

    The headings are the first line among the top ones in which a student number column is recognised, or else the
    first line, so that a title above the table does not count as headings.
    """
    path = Path(path)
    if path.suffix.lower() in (".xlsx", ".xlsm"):
        import openpyxl
        book = openpyxl.load_workbook(path, read_only=True, data_only=True)
        try:
            rows = [["" if v is None else _cell(v) for v in row] for row in book.worksheets[0].iter_rows(values_only=True)]
        finally:
            book.close()
    else:
        raw = path.read_bytes()
        for encoding in ("utf-8-sig", "cp1252"):
            try:
                text = raw.decode(encoding)
                break
            except UnicodeDecodeError:
                continue
        try:
            dialect = csv.Sniffer().sniff(text[:4096], delimiters=";,\t")
        except csv.Error:
            dialect = csv.excel
            dialect.delimiter = ";"
        rows = [[cell.strip() for cell in row] for row in csv.reader(io.StringIO(text), dialect)]
    rows = [row for row in rows if any(cell.strip() for cell in row)]
    if not rows:
        raise ParticipantError("participants_empty", f"{path.name} has no rows")
    start = next((i for i, row in enumerate(rows[:HEADER_SEARCH]) if "student_number" in guess_columns(row)), 0)
    header, body = rows[start], rows[start + 1:]
    width = len(header)
    return [h.strip() for h in header], [(row + [""] * width)[:width] for row in body]


def _cell(value) -> str:
    if isinstance(value, float) and value.is_integer():
        return str(int(value))  # a student number Excel holds as a number
    return str(value).strip()


def guess_columns(header: list[str]) -> dict[str, str]:
    """A mapping field -> column heading from the headings alone."""
    keys = {_key(h): h.strip() for h in header}
    out: dict[str, str] = {}
    for fieldname, guesses in GUESSES.items():
        for guess in guesses:
            if guess in keys and keys[guess] not in out.values():
                out[fieldname] = keys[guess]
                break
    return out


def rows_to_people(header: list[str], rows: list[list[str]], columns: dict[str, str]) -> list[tuple[str, str, str]]:
    """(student number, last name, first name) per row, with the mapping `columns`."""
    def index(fieldname: str) -> int | None:
        heading = columns.get(fieldname)
        if not heading:
            return None
        if heading not in header:
            raise ParticipantError("participants_column", f"no column {heading}", column=heading)
        return header.index(heading)

    number = index("student_number")
    if number is None:
        raise ParticipantError("participants_no_number", "which column holds the student number?")
    last, first, whole = index("last_name"), index("first_name"), index("name")
    middle = next((i for i, h in enumerate(header) if _key(h) in MIDDLE_NAMES), None)
    if last is None and whole is None:
        raise ParticipantError("participants_no_name", "which column holds the name?")
    people, seen = [], set()
    for row in rows:
        student = row[number].strip()
        if not student:
            continue
        if student in seen:
            raise ParticipantError("participants_duplicate", f"student number {student} appears twice", number=student)
        seen.add(student)
        if last is not None and first is not None:
            given = " ".join(part for part in (row[first].strip(), row[middle].strip() if middle is not None else "") if part)
            people.append((student, row[last].strip(), given))
        else:
            name = row[last if last is not None else whole].strip()
            if "," in name:  # "Last, First"
                last_name, _, first_name = name.partition(",")
                people.append((student, last_name.strip(), first_name.strip()))
            else:
                people.append((student, name, ""))
    if not people:
        raise ParticipantError("participants_empty", "no participant with a student number")
    return people


# --- the list in the exam folder -------------------------------------------------------------------


def file_of(exam: Exam) -> Path:
    return exam.root / FILES.get(exam.language, FILES["de"])


def load(exam: Exam) -> list[Participant]:
    path = next((exam.root / name for name in FILES.values() if (exam.root / name).exists()), None)
    if path is None:
        return []
    with open(path, encoding="utf-8-sig", newline="") as f:
        rows = list(csv.reader(f, delimiter=";"))
    out = []
    for row in rows[1:]:
        if len(row) >= 3 and row[0].strip().isdigit():
            out.append(Participant(int(row[0]), row[1].strip(), row[2].strip(), row[3].strip() if len(row) > 3 else ""))
    return sorted(out, key=lambda p: p.booklet)


def save(exam: Exam, people: list[Participant]) -> Path:
    path = file_of(exam)
    for name in FILES.values():  # an exam whose language changed keeps one list
        if exam.root / name != path:
            (exam.root / name).unlink(missing_ok=True)
    buffer = io.StringIO()
    writer = csv.writer(buffer, delimiter=";", lineterminator="\r\n")
    writer.writerow(HEADINGS.get(exam.language, HEADINGS["de"]))
    for p in sorted(people, key=lambda p: p.booklet):
        writer.writerow([f"{p.booklet:03d}", p.student_number, p.last_name, p.first_name])
    path.write_text(buffer.getvalue(), encoding="utf-8-sig")
    return path


def import_people(exam: Exam, people: list[tuple[str, str, str]]) -> ImportReport:
    """Take a new list: known student numbers keep their booklets, new ones get the next numbers, in the order of
    their names; who is not on the new list drops out."""
    before = {p.student_number: p for p in load(exam)}
    numbers = {student for student, _, _ in people}
    kept = [Participant(before[s].booklet, s, last, first) for s, last, first in people if s in before]
    new = sorted(((s, last, first) for s, last, first in people if s not in before),
                 key=lambda p: (p[1].casefold(), p[2].casefold(), p[0]))
    next_number = max([p.booklet for p in before.values()], default=0) + 1
    added = []
    for s, last, first in new:
        added.append(Participant(next_number, s, last, first))
        next_number += 1
    save(exam, kept + added)
    return ImportReport(len(kept) + len(added), len(added), len(kept), len([s for s in before if s not in numbers]))


def import_file(exam: Exam, path: Path | str, columns: dict[str, str] | None = None) -> ImportReport:
    header, rows = read_table(path)
    return import_people(exam, rows_to_people(header, rows, columns or guess_columns(header)))


def remove(exam: Exam) -> None:
    for name in FILES.values():
        (exam.root / name).unlink(missing_ok=True)
