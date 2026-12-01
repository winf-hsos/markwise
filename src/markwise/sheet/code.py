"""The page code: a row of black and white cells in the footer of every scanned page.

A page needs to say three things to the reader: which exam it belongs to, which booklet and which page of it. The
reader knows the exact place of every cell from the corner marks, as it knows the place of every tick box, so a
row of cells is enough, and it can be much smaller than a QR code while its cells stay larger than a QR code's
modules. That is what frees the top of the page for content.

The row holds, from left to right::

    1 1 0 | exam check (16) | booklet (12) | page (7) | CRC-16 (16) | 0 1

The guards at both ends are not symmetric, so a page that lies upside down does not read as a valid code, and
the reader learns the orientation from the code itself. The exam check is a hash of the exam code: the reader
resolves it against the exams it expects (see :func:`decode`). The version of a booklet is not in the code, as
the print records it for every booklet.

Pages printed before December 2026 carry a QR code instead (see :mod:`markwise.sheet.qr`).
"""

from __future__ import annotations

import hashlib

FORMAT = "MW3"
START = (1, 1, 0)
END = (0, 1)
EXAM_BITS = 16
BOOKLET_BITS = 12
PAGE_BITS = 7
CRC_BITS = 16
DATA_BITS = EXAM_BITS + BOOKLET_BITS + PAGE_BITS
CELLS = len(START) + DATA_BITS + CRC_BITS + len(END)
# Where a cell is always black or always white: the reader calibrates its threshold on these.
ONES = [i for i, b in enumerate(START) if b] + [CELLS - len(END) + i for i, b in enumerate(END) if b]
ZEROS = [i for i, b in enumerate(START) if not b] + [CELLS - len(END) + i for i, b in enumerate(END) if not b]


def exam_check(exam: str) -> int:
    """16 bits that stand for the exam code."""
    return int.from_bytes(hashlib.sha1(exam.encode("utf-8")).digest()[:2], "big")


def _bits(value: int, count: int) -> list[int]:
    return [(value >> (count - 1 - i)) & 1 for i in range(count)]


def _number(bits: list[int]) -> int:
    value = 0
    for b in bits:
        value = (value << 1) | b
    return value


def _crc16(bits: list[int]) -> int:
    """CRC-16/CCITT (polynomial 0x1021, start 0xFFFF), bit by bit."""
    crc = 0xFFFF
    for b in bits:
        top = (crc >> 15) & 1
        crc = (crc << 1) & 0xFFFF
        if top ^ b:
            crc ^= 0x1021
    return crc


def encode(exam: str, page: int, booklet: int | str) -> list[int]:
    """The cells of the code for one page of one booklet, 1 for black."""
    booklet = int(booklet)
    if not 0 <= booklet < 2 ** BOOKLET_BITS:
        raise ValueError(f"booklet number out of range: {booklet}")
    if not 0 <= page < 2 ** PAGE_BITS:
        raise ValueError(f"page out of range: {page}")
    data = _bits(exam_check(exam), EXAM_BITS) + _bits(booklet, BOOKLET_BITS) + _bits(page, PAGE_BITS)
    return list(START) + data + _bits(_crc16(data), CRC_BITS) + list(END)


def decode(cells: list[int], exams=()) -> dict[str, str] | None:
    """The page the cells name, or None if they are no valid code.

    ``exams`` are the exam codes the page may belong to; the one whose check matches becomes ``exam``. A page of
    another exam keeps the check as ``#`` and four hex digits."""
    if len(cells) != CELLS or tuple(cells[: len(START)]) != START or tuple(cells[-len(END):]) != END:
        return None
    body = list(cells[len(START): -len(END)])
    data, crc = body[:DATA_BITS], body[DATA_BITS:]
    if _crc16(data) != _number(crc):
        return None
    check = _number(data[:EXAM_BITS])
    booklet = _number(data[EXAM_BITS: EXAM_BITS + BOOKLET_BITS])
    page = _number(data[EXAM_BITS + BOOKLET_BITS:])
    exam = next((e for e in exams if exam_check(e) == check), f"#{check:04x}")
    return {"format": FORMAT, "exam": exam, "page": str(page), "bk": f"{booklet:03d}"}


def describe(data: dict[str, str]) -> str:
    """A readable form of a decoded code, for logs and the control image."""
    return f"{data['format']} {data['exam']} {data['page']} {data['bk']}"


def svg(cells: list[int], cell_mm: float, height_mm: float) -> str:
    """The code as SVG in tenths of a millimetre; runs of black cells are one rectangle, without seams."""
    w, h = round(cell_mm * 10), round(height_mm * 10)
    rects, i = [], 0
    while i < len(cells):
        if cells[i]:
            j = i
            while j < len(cells) and cells[j]:
                j += 1
            rects.append(f'<rect x="{i * w}" y="0" width="{(j - i) * w}" height="{h}"/>')
            i = j
        else:
            i += 1
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {len(cells) * w} {h}" shape-rendering="crispEdges">'
            f'<g fill="#000">{"".join(rects)}</g></svg>')
