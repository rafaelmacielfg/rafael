"""Unified diff generation and content hashing."""

from __future__ import annotations

import difflib
import hashlib


def content_hash(text: str) -> str:
    """Return the SHA-256 hex digest of *text*."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def unified_diff(
    old_text: str,
    new_text: str,
    path: str = "",
    max_chars: int = 20_000,
) -> str:
    """Return a unified diff string, truncated to *max_chars*."""
    old_lines = old_text.splitlines(keepends=True)
    new_lines = new_text.splitlines(keepends=True)
    diff_lines = difflib.unified_diff(
        old_lines,
        new_lines,
        fromfile=f"a/{path}",
        tofile=f"b/{path}",
    )
    result = "".join(diff_lines)
    if len(result) > max_chars:
        result = result[:max_chars] + "\n... [truncated]\n"
    return result
