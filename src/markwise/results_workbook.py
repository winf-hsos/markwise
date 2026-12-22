"""The results of an exam as an Excel workbook for the examiners: grades, points per question, item analysis and an
overview with the grade distribution.

It is written in the language of the interface, not of the exam: the students read the booklet, the examiners read
this. It holds personal data and is saved in the exam folder only; the item analysis sheet has none.
"""

from __future__ import annotations

import datetime as dt
from pathlib import Path

from openpyxl import Workbook
from openpyxl.chart import BarChart, Reference
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

BLUE = "009EE3"
GREY_TEXT = "6B7280"
BAND = "F3F6F9"
LINE = "D9DEE4"
WARN = "FFF4CC"
FAIL = "FDE2E1"
FAIL_TEXT = "B42318"

FILES = {"de": "Ergebnisse.xlsx", "en": "Results.xlsx"}

WORDS = {
    "de": {
        "grades": "Noten", "points_sheet": "Punkte je Frage", "analysis": "Aufgabenanalyse", "overview": "Überblick",
        "booklet": "Heft", "number": "Matrikelnummer", "name": "Name", "points": "Punkte", "percent": "Anteil",
        "grade": "Note", "passed": "Bestanden", "notes": "Hinweise", "question": "Nr.", "id": "Frage",
        "type": "Art", "rate": "Lösungsquote", "discrimination": "Trennschärfe", "flags": "Auffällig",
        "struck": "Gestrichen", "yes": "ja", "no": "nein", "total": "Summe",
        "participants": "Teilnehmende", "maximum": "Erreichbare Punkte", "mean": "Durchschnitt",
        "mark": "Bestehensgrenze", "by_share": "{n} % der erreichbaren Punkte", "by_mean": "{n} % des Durchschnitts",
        "own_key": "eigener Notenschlüssel", "from_share": "ab % über Grenze", "from_points": "ab Punkten",
        "passed_n": "Bestanden", "failed_n": "Nicht bestanden", "scoring": "Mehrfachwahl",
        "all": "alles oder nichts", "partial": "Teilpunkte", "rules": "Regeln", "struck_q": "Gestrichene Fragen",
        "unread": "Hefte ohne Scan", "status": "Stand", "final": "endgültig", "provisional":
        "VORLÄUFIG: Es ist noch nicht alles eingelesen oder entschieden.", "distribution": "Notenverteilung",
        "count": "Anzahl", "share": "Anteil", "key_figures": "Kennzahlen", "written": "erstellt am",
        "single": "Einfachwahl", "multiple": "Mehrfachwahl", "free_text": "Freitext", "labels": "Beschriftung",
        "marker": "Markierung", "points_unit": "Punkte",
        "protected": "Note ohne Streichung (§ 5 Abs. 3 d AT)", "pages_missing": "Seiten fehlen",
        "cases_open": "Zweifelsfälle offen", "points_above_maximum": "Punkte über dem Maximum gekappt",
        "strike_protected": "Note ohne Streichung (§ 5 Abs. 3 d AT)", "very_hard": "sehr schwer",
        "very_easy": "sehr leicht", "no_discrimination": "trennt nicht", "negative_discrimination": "trennt verkehrt",
        "analysis_note": "Lösungsquote: Anteil der Punkte, den alle zusammen erreicht haben. Trennschärfe: "
                         "Zusammenhang mit dem Rest der Klausur, unter 0,1 auffällig, negativ heißt, schwächere "
                         "lösen sie eher als stärkere.",
    },
    "en": {
        "grades": "Grades", "points_sheet": "Points per question", "analysis": "Item analysis",
        "overview": "Overview", "booklet": "Booklet", "number": "Student number", "name": "Name",
        "points": "Points", "percent": "Share", "grade": "Grade", "passed": "Passed", "notes": "Notes",
        "question": "No.", "id": "Question", "type": "Type", "rate": "Facility", "discrimination": "Discrimination",
        "flags": "Odd", "struck": "Struck", "yes": "yes", "no": "no", "total": "Total",
        "participants": "Participants", "maximum": "Points to reach", "mean": "Mean", "mark": "Pass mark",
        "by_share": "{n} % of the points to reach", "by_mean": "{n} % of the mean",
        "own_key": "own grading key", "from_share": "from % above mark", "from_points": "from points", "passed_n": "Passed",
        "failed_n": "Failed", "scoring": "Multiple choice", "all": "all or nothing", "partial": "partial points",
        "rules": "Rules", "struck_q": "Struck questions", "unread": "Booklets without a scan", "status": "Status",
        "final": "final", "provisional": "PROVISIONAL: not everything has been read or decided yet.",
        "distribution": "Grade distribution", "count": "Count", "share": "Share", "key_figures": "Key figures",
        "written": "written on", "single": "Single choice", "multiple": "Multiple choice",
        "free_text": "Free text", "labels": "Labelling", "marker": "Marker", "points_unit": "points",
        "protected": "grade without the strike (§ 5 (3) d AT)", "pages_missing": "pages missing",
        "cases_open": "doubtful cases open", "points_above_maximum": "points above the maximum capped",
        "strike_protected": "grade without the strike (§ 5 (3) d AT)", "very_hard": "very hard",
        "very_easy": "very easy", "no_discrimination": "does not discriminate",
        "negative_discrimination": "discriminates the wrong way",
        "analysis_note": "Facility: the share of the points reached by everybody together. Discrimination: how the "
                         "question goes with the rest of the exam; below 0.1 is odd, negative means weaker "
                         "students solve it more often than stronger ones.",
    },
}

_thin = Side(style="thin", color=LINE)
_BORDER = Border(bottom=_thin)
_HEAD_FONT = Font(bold=True, color="FFFFFF")
_HEAD_FILL = PatternFill("solid", fgColor=BLUE)


def _fill(color: str) -> PatternFill:
    return PatternFill("solid", fgColor=color)


def _title(ws: Worksheet, title: str, subtitle: str, warning: str = "") -> int:
    """Two lines of title above a table; returns the row the table starts in."""
    ws["A1"] = title
    ws["A1"].font = Font(bold=True, size=14, color=BLUE)
    ws["A2"] = subtitle
    ws["A2"].font = Font(color=GREY_TEXT)
    if warning:
        ws["A3"] = warning
        ws["A3"].font = Font(bold=True, color=FAIL_TEXT)
        return 5
    return 4


def _table(ws: Worksheet, top: int, heads: list[str], rows: list[list], widths: list[float],
           formats: dict[int, str] | None = None, align: dict[int, str] | None = None, *,
           filter_and_freeze: bool = True) -> None:
    """A header in the university blue, banded rows and, for a list, a filter and the header frozen."""
    formats, align = formats or {}, align or {}
    for c, head in enumerate(heads, 1):
        cell = ws.cell(top, c, head or None)  # an empty string would be an empty inline string Excel refuses
        cell.font, cell.fill = _HEAD_FONT, _HEAD_FILL
        h = align.get(c, "left")
        cell.alignment = Alignment(horizontal=h, vertical="center", wrap_text=True, indent=0 if h == "center" else 1)
    ws.row_dimensions[top].height = 30
    for i, values in enumerate(rows, 1):
        for c, value in enumerate(values, 1):
            cell = ws.cell(top + i, c, value)
            cell.border = _BORDER
            if i % 2 == 0:
                cell.fill = _fill(BAND)
            if c in formats:
                cell.number_format = formats[c]
            h = align.get(c, "left")
            cell.alignment = Alignment(horizontal=h, indent=0 if h == "center" else 1)
    for c, width in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(c)].width = width
    last = get_column_letter(len(heads))
    if filter_and_freeze:
        if rows:
            ws.auto_filter.ref = f"A{top}:{last}{top + len(rows)}"
        ws.freeze_panes = ws.cell(top + 1, 1)
    ws.sheet_view.showGridLines = False


def _mark_row(ws: Worksheet, row: int, columns: int, fill: str, color: str | None = None) -> None:
    for c in range(1, columns + 1):
        cell = ws.cell(row, c)
        cell.fill = _fill(fill)
        if color:
            cell.font = Font(color=color, bold=cell.font.bold)


def _student_number(value: str):
    """A number Excel shows as a number, so that it neither warns about text nor drops a leading zero."""
    return int(value) if value.isdigit() and not value.startswith("0") else value


def write(result: dict, exam_title: str, module_name: str, exam_date: str, lang: str, target_dir: Path) -> Path:
    w = WORDS[lang if lang in WORDS else "de"]
    final = result["final"]
    warning = "" if final else w["provisional"]
    today = dt.date.today()
    date = _date(exam_date, lang)
    subtitle = " · ".join(x for x in (module_name, date) if x)
    maximum = result["maximum"]

    book = Workbook()

    # --- grades ---------------------------------------------------------------------------------
    ws = book.active
    ws.title = w["grades"]
    top = _title(ws, exam_title, f"{subtitle} · {w['maximum']}: {_num(maximum, lang)} · "
                                 f"{w['mark']}: {_num(result['pass_mark'], lang)}", warning)
    rows = sorted(result["rows"], key=lambda r: (r["student_number"] == "", r["student_number"], r["booklet"]))
    data = []
    for r in rows:
        notes = "; ".join(w.get(n["code"], n["code"]) for n in r["notes"])
        data.append([r["booklet"], _student_number(r["student_number"]), r["name"], r["points"],
                     r["percent"] / 100, r["grade"], w["yes"] if r["grade"] < 5 else w["no"], notes])
    _table(ws, top, [w["booklet"], w["number"], w["name"], w["points"], w["percent"], w["grade"], w["passed"],
                     w["notes"]], data, [8, 16, 30, 9, 9, 8, 11, 40],
           formats={2: "0", 4: "0.0#", 5: "0.0 %", 6: "0.0"},
           align={1: "center", 2: "left", 4: "right", 5: "right", 6: "center", 7: "center"})
    for i, r in enumerate(rows, 1):
        if r["grade"] >= 5:
            _mark_row(ws, top + i, 8, FAIL, FAIL_TEXT)

    # --- points per question --------------------------------------------------------------------
    numbers = [a["number"] for a in result["analysis"]]
    pts = book.create_sheet(w["points_sheet"])
    top = _title(pts, exam_title, subtitle, warning)
    data = []
    for r in rows:
        scores = r["scores"]
        data.append([r["booklet"], _student_number(r["student_number"]), r["name"],
                     *[scores.get(n, scores.get(str(n))) for n in numbers], r["points"]])
    heads = [w["booklet"], w["number"], w["name"], *[str(n) for n in numbers], w["total"]]
    n_cols = len(heads)
    _table(pts, top, heads, data, [8, 16, 30, *[5.5] * len(numbers), 9],
           formats={c: "General" for c in range(4, n_cols)} | {2: "0", n_cols: "0.0#"},
           align={1: "center", 2: "left", **{c: "center" for c in range(4, n_cols)}, n_cols: "right"})
    pts.freeze_panes = pts.cell(top + 1, 4)
    for c in range(n_cols, n_cols + 1):
        for i in range(len(data) + 1):
            pts.cell(top + i, c).font = Font(bold=True, color="FFFFFF" if i == 0 else "000000")
    struck = set(result["struck"])
    for c, n in enumerate(numbers, 4):
        if n in struck:
            for i in range(1, len(data) + 1):
                pts.cell(top + i, c).font = Font(strike=True, color=GREY_TEXT)

    # --- item analysis --------------------------------------------------------------------------
    items = book.create_sheet(w["analysis"])
    top = _title(items, exam_title, w["analysis_note"])
    items["A2"].alignment = Alignment(wrap_text=True, vertical="top")
    items.merge_cells("A2:H2")
    items.row_dimensions[2].height = 32
    data, kinds = [], []
    for a in result["analysis"]:
        data.append([a["number"], a["id"], w.get(a["type"], a["type"]), a["points"], a["rate"], a["discrimination"],
                     ", ".join(w[f] for f in a["flags"]), w["yes"] if a["struck"] else ""])
        kinds.append(("question", a))
        for label in a.get("labels", []):
            data.append([None, f"{w['marker']} {label['id']})", "", None, label["rate"], None, "", ""])
            kinds.append(("label", a))
    _table(items, top, [w["question"], w["id"], w["type"], w["points"], w["rate"], w["discrimination"], w["flags"],
                        w["struck"]], data, [6, 18, 15, 9, 14, 15, 26, 12],
           formats={4: "0.0#", 5: "0 %", 6: "0.00"},
           align={1: "center", 4: "right", 5: "right", 6: "right", 8: "center"})
    for i, (kind, a) in enumerate(kinds, 1):
        row = top + i
        if kind == "label":
            for c in range(1, 9):
                items.cell(row, c).font = Font(italic=True, color=GREY_TEXT)
            items.cell(row, 2).alignment = Alignment(indent=2)
        elif a["struck"]:
            for c in range(1, 9):
                items.cell(row, c).font = Font(strike=True, color=GREY_TEXT)
        elif "negative_discrimination" in a["flags"]:
            _mark_row(items, row, 8, FAIL, FAIL_TEXT)
        elif a["flags"]:
            _mark_row(items, row, 8, WARN)

    # --- overview -------------------------------------------------------------------------------
    ov = book.create_sheet(w["overview"])
    top = _title(ov, exam_title, f"{subtitle} · {w['written']} {_date(today.isoformat(), lang)}", warning)
    failed = result["participants"] - result["passed"]
    key = result["key"]
    figures = [
        [w["status"], w["final"] if final else w["provisional"].split(":")[0]],
        [w["participants"], result["participants"]],
        [w["passed_n"], result["passed"]],
        [w["failed_n"], failed],
        [w["maximum"], maximum],
        [w["mean"], result["mean"]],
        [w["mark"], result["pass_mark"]],
        [w["by_share"].format(n=_num(key["pass_share"], lang)), result["pass_by_share"]],
        *([] if key["mean_less"] is None else
          [[w["by_mean"].format(n=_num(100 - key["mean_less"], lang)), result["pass_by_mean"]]]),
        [w["scoring"], w[result["scoring"]]],
        [w["struck_q"], ", ".join(str(n) for n in result["struck"]) or "–"],
        [w["rules"], w["own_key"] if key["own"] else "§ 5 Abs. 3 AT" if lang == "de" else "§ 5 (3) AT"],
    ]
    if result.get("unread"):
        figures.insert(2, [w["unread"], result["unread"]])
    _table(ov, top, [w["key_figures"], ""], figures, [32, 18], align={2: "right"}, filter_and_freeze=False)
    for i, (_, value) in enumerate(figures, 1):
        if isinstance(value, float) and not value.is_integer():
            ov.cell(top + i, 2).number_format = "0.0#"
        elif isinstance(value, (int, float)):
            ov.cell(top + i, 2).number_format = "0"
    for i, (label, _) in enumerate(figures, 1):
        if label == w["mark"]:
            for c in (1, 2):
                ov.cell(top + i, c).font = Font(bold=True)

    dist_top = top
    dist_col = 4
    scale = list(result["scale"].items())
    total = result["participants"] or 1
    heads = [w["grade"], w["count"], w["share"], w["from_share"], w["from_points"]]
    mark = result["pass_mark"]
    from_share = {**key["steps"], "4.0": 0}
    for c, head in enumerate(heads, dist_col):
        cell = ov.cell(dist_top, c, head)
        cell.font, cell.fill = _HEAD_FONT, _HEAD_FILL
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    for i, (grade, count) in enumerate(scale, 1):
        values = [grade.replace(".", ",") if lang == "de" else grade, count, count / total,
                  from_share.get(grade), None if grade not in from_share else
                  round(mark + from_share[grade] / 100 * (maximum - mark), 2)]
        for c, value in enumerate(values, dist_col):
            cell = ov.cell(dist_top + i, c, value)
            cell.border = _BORDER
            cell.alignment = Alignment(horizontal="center")
            if i % 2 == 0:
                cell.fill = _fill(BAND)
        ov.cell(dist_top + i, dist_col + 2).number_format = "0 %"
        ov.cell(dist_top + i, dist_col + 4).number_format = "0.0#"
        if grade == "5.0":
            for c in range(dist_col, dist_col + 5):
                ov.cell(dist_top + i, c).fill = _fill(FAIL)
                ov.cell(dist_top + i, c).font = Font(color=FAIL_TEXT)
    for c, width in zip(range(dist_col, dist_col + 5), (9, 9, 9, 13, 11)):
        ov.column_dimensions[get_column_letter(c)].width = width
    ov.column_dimensions["C"].width = 4

    chart = BarChart()
    chart.type = "col"
    chart.title = w["distribution"]
    chart.legend = None
    chart.y_axis.majorGridlines = None
    chart.y_axis.delete = False
    chart.x_axis.delete = False
    chart.add_data(Reference(ov, min_col=dist_col + 1, min_row=dist_top, max_row=dist_top + len(scale)),
                   titles_from_data=True)
    chart.set_categories(Reference(ov, min_col=dist_col, min_row=dist_top + 1, max_row=dist_top + len(scale)))
    chart.series[0].graphicalProperties.solidFill = BLUE
    chart.series[0].graphicalProperties.line.solidFill = BLUE
    chart.gapWidth = 40
    chart.height, chart.width = 7.5, 16
    ov.add_chart(chart, f"{get_column_letter(dist_col + 6)}{dist_top}")
    ov.sheet_view.showGridLines = False

    book.active = 0
    for sheet in book.worksheets:
        sheet.page_setup.orientation = "landscape"
        sheet.page_setup.fitToWidth = 1
        sheet.page_setup.fitToHeight = 0
        sheet.sheet_properties.pageSetUpPr.fitToPage = True

    target = target_dir / FILES[lang if lang in FILES else "de"]
    book.save(target)
    return target


def _num(value: float, lang: str) -> str:
    text = f"{value:g}"
    return text.replace(".", ",") if lang == "de" else text


def _date(iso: str, lang: str) -> str:
    try:
        d = dt.date.fromisoformat(iso)
    except (TypeError, ValueError):
        return iso or ""
    if lang == "de":
        return f"{d.day:02d}.{d.month:02d}.{d.year}"
    return f"{d:%B} {d.day}, {d.year}"
