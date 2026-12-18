"""The skill for agents names every command of the command line, so that it cannot fall behind."""

from __future__ import annotations

import argparse
from pathlib import Path

from markwise.cli import build_parser

SKILL = Path(__file__).resolve().parents[1] / "skills" / "markwise" / "SKILL.md"


def _commands() -> list[str]:
    out = []
    for action in build_parser()._actions:
        if isinstance(action, argparse._SubParsersAction):
            for name, parser in action.choices.items():
                subs = [a for a in parser._actions if isinstance(a, argparse._SubParsersAction)]
                out += [f"markwise {name} {sub}" for sub in subs[0].choices] if subs else [f"markwise {name}"]
    return out


def test_the_skill_names_every_command():
    text = SKILL.read_text(encoding="utf-8")
    missing = [c for c in _commands() if f"`{c} " not in text and f"`{c}`" not in text]
    assert not missing, f"add to {SKILL.name}: {missing}"


def test_the_skill_has_a_name_and_a_description():
    head = SKILL.read_text(encoding="utf-8").split("---")[1]
    assert "name: markwise" in head and "description:" in head
