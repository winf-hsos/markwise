"""QR payload of an answer sheet page and its SVG rendering.

The payload is a format tag and four fields separated by spaces, for example ``MW2 20270617-P 0 12 001`` (exam,
variant, page, booklet). Digits, capitals, space and hyphen are all in the QR alphanumeric set, which packs such a
payload into version 2 (25 x 25 modules), so the printed code can be small and its modules still large enough for a
copier scan.

Pages printed before December 2026 carry the longer ``MW1;exam=TEST;var=0;page=1;bk=001``; it is still read.
"""

from __future__ import annotations

import io

import segno

FORMAT_TAG = "MW2"
FIELDS = ("exam", "var", "page", "bk")


def encode_payload(exam: str, variant: int, page: int, booklet: str) -> str:
    """Build the QR text for one page of an answer booklet."""
    for name, value in (("exam", exam), ("booklet", booklet)):
        if not str(value) or any(c.isspace() for c in str(value)):
            raise ValueError(f"{name} must be a single word: {value!r}")
    return f"{FORMAT_TAG} {exam} {variant} {page} {booklet}"


def parse_payload(text: str) -> dict[str, str] | None:
    """Parse a QR text into a dict; returns ``None`` if it is not a Markwise code."""
    text = text.strip()
    parts = text.split()
    if len(parts) == len(FIELDS) + 1 and parts[0] == FORMAT_TAG:
        return {"format": FORMAT_TAG, **dict(zip(FIELDS, parts[1:]))}
    parts = text.split(";")
    if parts[0] != "MW1":
        return None
    data: dict[str, str] = {"format": "MW1"}
    for part in parts[1:]:
        key, sep, value = part.partition("=")
        if not sep:
            return None
        data[key] = value
    return data


def qr_svg(text: str) -> str:
    """Render the QR code as SVG without quiet zone (the sheet keeps it blank)."""
    code = segno.make_qr(text, error="m")
    buffer = io.BytesIO()
    code.save(buffer, kind="svg", border=0, xmldecl=False, svgns=True, nl=False, dark="#000")
    return buffer.getvalue().decode("utf-8")
