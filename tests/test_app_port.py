"""The window's interface is served on a port of Markwise's own, not on pywebview's shared default."""

from __future__ import annotations

import socket

from markwise import app


def test_markwise_does_not_use_the_port_every_pywebview_app_shares():
    assert app.HTTP_PORT != 42001


def test_a_taken_port_is_skipped_and_the_next_one_used():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as other:
        other.bind(("127.0.0.1", 0))
        other.listen()
        taken = other.getsockname()[1]
        found = app.free_port(taken, tries=3)
    assert found != taken


def test_when_every_port_is_taken_the_system_picks_one():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as other:
        other.bind(("127.0.0.1", 0))
        other.listen()
        taken = other.getsockname()[1]
        assert app.free_port(taken, tries=1) != taken
