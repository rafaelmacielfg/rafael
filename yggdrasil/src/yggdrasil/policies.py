"""Security policies for Yggdrasil.

PolicyEngine aggregates all checks and returns a verdict for every operation.
"""

from __future__ import annotations

import fnmatch
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Optional

from yggdrasil.config import YggdrasilConfig


# ---------------------------------------------------------------------------
# Violation descriptor
# ---------------------------------------------------------------------------

@dataclass
class PolicyViolation:
    rule: str
    message: str


# ---------------------------------------------------------------------------
# Individual policies
# ---------------------------------------------------------------------------

def check_path(path: str, config: YggdrasilConfig) -> Optional[PolicyViolation]:
    """Ensure *path* (relative to root) stays inside root and is not blocked."""
    root = Path(config.root_path).resolve()

    # Resolve the target to an absolute path
    target = (root / path).resolve()

    # Path traversal check
    try:
        target.relative_to(root)
    except ValueError:
        return PolicyViolation(
            rule="PathPolicy",
            message=f"Path traversal detected: '{path}' resolves outside root.",
        )

    # Blocked paths check
    rel = str(PurePosixPath(target.relative_to(root)))
    for pattern in config.blocked_paths:
        # Match the relative path or any of its parent segments
        if fnmatch.fnmatch(rel, pattern.rstrip("/") + "*"):
            return PolicyViolation(
                rule="PathPolicy",
                message=f"Path '{path}' matches blocked pattern '{pattern}'.",
            )
        if fnmatch.fnmatch(rel + "/", pattern):
            return PolicyViolation(
                rule="PathPolicy",
                message=f"Path '{path}' matches blocked pattern '{pattern}'.",
            )
        # Check if any path component matches (e.g. ".git/" blocks ".git/config")
        parts = PurePosixPath(rel).parts
        for i in range(len(parts)):
            segment = "/".join(parts[: i + 1]) + "/"
            if fnmatch.fnmatch(segment, pattern):
                return PolicyViolation(
                    rule="PathPolicy",
                    message=f"Path '{path}' is inside blocked area '{pattern}'.",
                )
    return None


def check_command(command: str, config: YggdrasilConfig) -> Optional[PolicyViolation]:
    """Ensure *command* is covered by the whitelist (prefix match)."""
    cmd_stripped = command.strip()
    for allowed in config.allowed_commands:
        allowed_stripped = allowed.strip()
        if cmd_stripped == allowed_stripped or cmd_stripped.startswith(allowed_stripped + " "):
            return None  # allowed
        # Also check if the command starts with the allowed prefix
        if cmd_stripped.startswith(allowed_stripped):
            # Only allow if the next char is a space or end-of-string
            rest = cmd_stripped[len(allowed_stripped):]
            if rest == "" or rest[0] == " ":
                return None
    return PolicyViolation(
        rule="CommandPolicy",
        message=f"Command '{command}' is not in allowed_commands whitelist.",
    )


def check_delete(config: YggdrasilConfig) -> Optional[PolicyViolation]:
    """Block delete operations when allow_delete is False."""
    if not config.allow_delete:
        return PolicyViolation(
            rule="DeletePolicy",
            message="File deletion is not allowed (allow_delete=false).",
        )
    return None


def check_file_size(size_bytes: int, config: YggdrasilConfig) -> Optional[PolicyViolation]:
    """Block files larger than *max_file_size_kb*."""
    limit = config.max_file_size_kb * 1024
    if size_bytes > limit:
        return PolicyViolation(
            rule="SizePolicy",
            message=f"File size {size_bytes} bytes exceeds limit {limit} bytes.",
        )
    return None


def check_binary(content: bytes) -> Optional[PolicyViolation]:
    """Detect binary content (simple UTF-8 decode attempt)."""
    try:
        content.decode("utf-8")
    except (UnicodeDecodeError, ValueError):
        return PolicyViolation(
            rule="SafeModePolicy",
            message="Binary file detected (cannot decode as UTF-8).",
        )
    return None


def check_diff_size(diff_chars: int, config: YggdrasilConfig) -> Optional[PolicyViolation]:
    """Warn (or block) if diff exceeds max_diff_chars.

    In this implementation we truncate rather than block, so this is
    informational.  The caller decides whether to block.
    """
    if diff_chars > config.max_diff_chars:
        return PolicyViolation(
            rule="SizePolicy",
            message=f"Diff size {diff_chars} chars exceeds limit {config.max_diff_chars}.",
        )
    return None


# ---------------------------------------------------------------------------
# Aggregate engine
# ---------------------------------------------------------------------------

class PolicyEngine:
    """Stateless aggregator that checks policies on demand."""

    def __init__(self, config: YggdrasilConfig) -> None:
        self.config = config

    def validate_path(self, path: str) -> Optional[PolicyViolation]:
        return check_path(path, self.config)

    def validate_command(self, command: str) -> Optional[PolicyViolation]:
        return check_command(command, self.config)

    def validate_delete(self) -> Optional[PolicyViolation]:
        return check_delete(self.config)

    def validate_file_size(self, size_bytes: int) -> Optional[PolicyViolation]:
        return check_file_size(size_bytes, self.config)

    def validate_binary(self, content: bytes) -> Optional[PolicyViolation]:
        if self.config.safe_mode:
            return check_binary(content)
        return None

    def validate_diff_size(self, diff_chars: int) -> Optional[PolicyViolation]:
        return check_diff_size(diff_chars, self.config)
