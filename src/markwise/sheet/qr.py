"""The QR code of pages printed before December 2026.

Such pages carry a 22 mm QR code top right with the text ``MW1;exam=TEST;var=0;page=1;bk=001``. Pages printed
since then carry the page code in the footer instead (see :mod:`markwise.sheet.code`); the reader falls back to the
QR code when it finds no page code, so that older prints can still be read.
"""

from __future__ import annotations

FORMAT_TAG = "MW1"


def parse_payload(text: str) -> dict[str, str] | None:
    """Parse a QR text into a dict; returns ``None`` if it is not a Markwise code."""
    parts = text.strip().split(";")
    if parts[0] != FORMAT_TAG:
        return None
    data: dict[str, str] = {"format": FORMAT_TAG}
    for part in parts[1:]:
        key, sep, value = part.partition("=")
        if not sep:
            return None
        data[key] = value
    return data
