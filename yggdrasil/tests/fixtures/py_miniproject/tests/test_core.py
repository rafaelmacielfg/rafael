"""Tests for py_miniproject.core."""

from py_miniproject.core import add


def test_add_basic():
    """add(1, 1) must return 2."""
    assert add(1, 1) == 2
