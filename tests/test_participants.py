"""Participant lists from an examination system's export, with invented people only."""

from __future__ import annotations

import openpyxl
import pytest

from markwise import participants
from markwise.exam import Exam
from markwise.module import Module
from markwise.participants import ParticipantError


@pytest.fixture
def exam(tmp_path):
    module = Module.create(tmp_path / "module", "Invented Module", "IM")
    return Exam.create(module, "Klausur", "2027-01-21", "de", author="")


def write_csv(path, text):
    path.write_text(text, encoding="cp1252")  # as older exports come
    return path


def test_booklet_numbers_stay_with_their_student_numbers(exam, tmp_path):
    first = write_csv(tmp_path / "a.csv", "Matr.-Nr.;Nachname;Vorname\n2002;Özdemir;Ada\n2001;Becker;Ben\n")
    report = participants.import_file(exam, first)
    assert (report.total, report.added) == (2, 2)
    assert [(p.booklet, p.student_number, p.name) for p in participants.load(exam)] == [
        (1, "2001", "Ben Becker"), (2, "2002", "Ada Özdemir")]
    # Becker withdraws, two register late
    second = write_csv(tmp_path / "b.csv", "Matr.-Nr.;Nachname;Vorname\n2002;Özdemir;Ada\n2004;Zorn;Zoe\n2003;Abel;Al\n")
    report = participants.import_file(exam, second)
    assert (report.total, report.added, report.kept, report.removed) == (3, 2, 1, 1)
    assert [(p.booklet, p.student_number) for p in participants.load(exam)] == [(2, "2002"), (3, "2003"), (4, "2004")]
    text = participants.file_of(exam).read_text(encoding="utf-8-sig")
    assert text.splitlines()[0] == "Heft;Matrikelnummer;Nachname;Vorname" and "002;2002;Özdemir;Ada" in text


def test_an_excel_export_with_the_name_in_one_column(exam, tmp_path):
    book = openpyxl.Workbook()
    sheet = book.active
    sheet.append(["Name", "Student ID", "Course"])
    sheet.append(["Muster, Max", 1234567, "AAI"])
    sheet.append(["Kim Lee", 7654321, "AAI"])
    sheet.append([None, None, None])
    book.save(tmp_path / "export.xlsx")
    header, rows = participants.read_table(tmp_path / "export.xlsx")
    columns = participants.guess_columns(header)
    assert columns == {"student_number": "Student ID", "last_name": "Name"}
    participants.import_file(exam, tmp_path / "export.xlsx", columns)
    assert [(p.student_number, p.last_name, p.first_name) for p in participants.load(exam)] == [
        ("7654321", "Kim Lee", ""), ("1234567", "Muster", "Max")]


def test_an_hisinone_export_with_a_title_line_above_the_headings(exam, tmp_path):
    # the shape of the exam registrations HISinOne exports: tab-separated, quoted, Windows encoding, the exam in the
    # first line, empty columns for grades and absence that the rows leave out
    text = ('"12X3456-1-SV"\t"Erfundenes Modul"\t"Prüfungsleistung"\t""\t""\r\n'
            '"Prüfungsnummer"\t"Matrikelnummer"\t"Vorname"\t"Mittelname"\t"Name"\t"Noten"\t"Abwesend (x)"\r\n'
            '""\t"1000002"\t"Jörg"\t""\t"Übel"\r\n'
            '""\t"1000001"\t"Ana"\t"Lu"\t"Abel-Berg"\r\n')
    path = tmp_path / "12X3456-1-SV-Prüfungsleistung.txt"
    path.write_bytes(text.encode("cp1252"))
    header, rows = participants.read_table(path)
    assert header[:3] == ["Prüfungsnummer", "Matrikelnummer", "Vorname"] and len(rows) == 2
    assert participants.guess_columns(header) == {"student_number": "Matrikelnummer", "last_name": "Name",
                                                  "first_name": "Vorname"}
    participants.import_file(exam, path)
    assert [(p.booklet, p.student_number, p.last_name, p.first_name) for p in participants.load(exam)] == [
        (1, "1000001", "Abel-Berg", "Ana Lu"), (2, "1000002", "Übel", "Jörg")]


def test_an_export_without_student_numbers_or_with_one_twice_is_refused(exam, tmp_path):
    with pytest.raises(ParticipantError) as refused:
        participants.import_file(exam, write_csv(tmp_path / "c.csv", "Name;Vorname\nA;B\n"))
    assert refused.value.code == "participants_no_number"
    with pytest.raises(ParticipantError) as refused:
        participants.import_file(exam, write_csv(tmp_path / "d.csv", "Matrikelnummer;Name\n1;A\n1;B\n"))
    assert refused.value.code == "participants_duplicate"
    assert participants.load(exam) == []
