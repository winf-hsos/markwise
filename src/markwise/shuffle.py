"""Shuffling: which order of questions and options each booklet gets.

An exam chooses one of four modes:

- ``none``: every booklet shows the exam as it was put together (variant 0).
- ``groups``: four groups A to D, booklet 1 is A, booklet 2 B and so on; neighbours get different groups.
- ``individual``: every booklet has an order of its own, of the questions and of their options.
- ``options``: the questions keep their order, the options are shuffled per booklet.

Questions are shuffled within their section only, so that the parts of an exam stay as they are. A question that
sets ``keep_order: true`` keeps the order of its options (for example when the last one is "none of these").
The orders follow from the exam's seed, which freezing fixes, so printing again gives the same booklets. The QR
code of every page names the variant, and `layout.json` says for each variant which question and option is where.
"""

from __future__ import annotations

import random
from dataclasses import dataclass

GROUPS = "ABCD"
LETTERS = "abcdefghij"


@dataclass
class Variant:
    number: int  # 0: the order the exam was put together in
    order: list[int]  # for each place in the booklet: the index of the question in the exam
    options: list[list[str]]  # for each place: the option identifiers in the order the booklet shows them

    def letters(self, place: int) -> dict[str, str]:
        """Letter shown in the booklet -> the option's identifier, for the question at a place."""
        return {LETTERS[k]: oid for k, oid in enumerate(self.options[place])}


def variant_of_booklet(mode: str, booklet: int) -> int:
    if mode == "groups":
        return (booklet - 1) % len(GROUPS) + 1
    if mode in ("individual", "options"):
        return booklet
    return 0


def label(mode: str, variant: int) -> str:
    """How the booklet names its variant: the group letter, or nothing."""
    return GROUPS[variant - 1] if mode == "groups" and 1 <= variant <= len(GROUPS) else ""


def blocks(count: int, section_of) -> list[list[int]]:
    """The places of the questions, cut where a new section starts."""
    out: list[list[int]] = []
    current = object()
    for index in range(count):
        section = section_of(index)
        if not out or section is not current:
            out.append([])
            current = section
        out[-1].append(index)
    return out


def make_variant(mode: str, seed: int, number: int, option_ids: list[list[str]], keep_order: list[bool],
                 section_of) -> Variant:
    """The order of variant `number`; `option_ids` and `keep_order` per question in the exam's order."""
    count = len(option_ids)
    if number == 0 or mode == "none":
        return Variant(0, list(range(count)), [list(ids) for ids in option_ids])
    rng = random.Random(f"{seed}:{number}")
    order: list[int] = []
    for block in blocks(count, section_of):
        block = list(block)
        if mode != "options":
            rng.shuffle(block)
        order.extend(block)
    options = []
    for index in order:
        ids = list(option_ids[index])
        if not keep_order[index]:
            rng.shuffle(ids)
        options.append(ids)
    return Variant(number, order, options)
