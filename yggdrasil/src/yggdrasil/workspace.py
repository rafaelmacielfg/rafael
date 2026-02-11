"""Workspace: safe filesystem operations confined to the project root."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Optional

from yggdrasil.config import YggdrasilConfig
from yggdrasil.diff import content_hash, unified_diff
from yggdrasil.models import FileAction, FileChange
from yggdrasil.policies import PolicyEngine, PolicyViolation


class WorkspaceError(Exception):
    """Raised when a workspace operation is blocked by policy."""

    def __init__(self, violation: PolicyViolation) -> None:
        self.violation = violation
        super().__init__(violation.message)


class Workspace:
    """Encapsulates all reads/writes to the project filesystem."""

    def __init__(self, config: YggdrasilConfig) -> None:
        self.config = config
        self.root = Path(config.root_path).resolve()
        self.policy = PolicyEngine(config)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _resolve(self, rel_path: str) -> Path:
        """Resolve *rel_path* relative to root and validate."""
        target = (self.root / rel_path).resolve()
        # Ensure it's under root
        try:
            target.relative_to(self.root)
        except ValueError:
            raise WorkspaceError(
                PolicyViolation(
                    rule="PathPolicy",
                    message=f"Path traversal: '{rel_path}' resolves outside root.",
                )
            )
        return target

    def _check_policies_for_read(self, rel_path: str) -> Optional[PolicyViolation]:
        return self.policy.validate_path(rel_path)

    def _check_policies_for_write(
        self, rel_path: str, content: bytes
    ) -> Optional[PolicyViolation]:
        v = self.policy.validate_path(rel_path)
        if v:
            return v
        v = self.policy.validate_file_size(len(content))
        if v:
            return v
        v = self.policy.validate_binary(content)
        if v:
            return v
        return None

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def read_text(self, rel_path: str) -> Optional[str]:
        """Read file text, or return None if not found or blocked."""
        v = self._check_policies_for_read(rel_path)
        if v:
            return None
        target = self._resolve(rel_path)
        if not target.is_file():
            return None
        try:
            return target.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            return None

    def write_text(self, rel_path: str, content: str) -> FileChange:
        """Write *content* to *rel_path* (create or modify). Returns FileChange."""
        encoded = content.encode("utf-8")
        v = self._check_policies_for_write(rel_path, encoded)
        if v:
            raise WorkspaceError(v)

        target = self._resolve(rel_path)
        before_text = None
        before_h = None
        action = FileAction.CREATE

        if target.is_file():
            action = FileAction.MODIFY
            try:
                before_text = target.read_text(encoding="utf-8")
                before_h = content_hash(before_text)
            except (UnicodeDecodeError, OSError):
                before_text = ""
                before_h = None

        # Ensure parent dirs exist
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")

        after_h = content_hash(content)
        diff = unified_diff(
            before_text or "",
            content,
            rel_path,
            max_chars=self.config.max_diff_chars,
        )

        return FileChange(
            path=rel_path,
            action=action,
            before_hash=before_h,
            after_hash=after_h,
            diff_unified=diff,
        )

    def delete_file(self, rel_path: str) -> FileChange:
        """Delete a file. Raises WorkspaceError if policy blocks."""
        v = self.policy.validate_delete()
        if v:
            raise WorkspaceError(v)
        v = self.policy.validate_path(rel_path)
        if v:
            raise WorkspaceError(v)

        target = self._resolve(rel_path)
        before_text = ""
        before_h = None
        if target.is_file():
            try:
                before_text = target.read_text(encoding="utf-8")
                before_h = content_hash(before_text)
            except (UnicodeDecodeError, OSError):
                pass
            target.unlink()

        diff = unified_diff(before_text, "", rel_path, max_chars=self.config.max_diff_chars)
        return FileChange(
            path=rel_path,
            action=FileAction.DELETE,
            before_hash=before_h,
            after_hash=None,
            diff_unified=diff,
        )

    def simulate_write(self, rel_path: str, content: str) -> FileChange:
        """Like write_text but does NOT touch disk (for dry-run)."""
        encoded = content.encode("utf-8")
        v = self._check_policies_for_write(rel_path, encoded)
        if v:
            raise WorkspaceError(v)

        target = self._resolve(rel_path)
        before_text = None
        before_h = None
        action = FileAction.CREATE

        if target.is_file():
            action = FileAction.MODIFY
            try:
                before_text = target.read_text(encoding="utf-8")
                before_h = content_hash(before_text)
            except (UnicodeDecodeError, OSError):
                before_text = ""

        after_h = content_hash(content)
        diff = unified_diff(
            before_text or "",
            content,
            rel_path,
            max_chars=self.config.max_diff_chars,
        )

        return FileChange(
            path=rel_path,
            action=action,
            before_hash=before_h,
            after_hash=after_h,
            diff_unified=diff,
        )

    def snapshot(self) -> dict[str, str]:
        """Return {relative_path: sha256} for all eligible files in root."""
        result: dict[str, str] = {}
        for dirpath, dirnames, filenames in os.walk(self.root):
            # Prune blocked directories
            rel_dir = str(Path(dirpath).relative_to(self.root))
            pruned: list[str] = []
            for d in dirnames:
                rel_subdir = str(Path(rel_dir) / d) if rel_dir != "." else d
                v = self.policy.validate_path(rel_subdir)
                if v:
                    pruned.append(d)
            for d in pruned:
                dirnames.remove(d)

            for fname in filenames:
                fpath = Path(dirpath) / fname
                rel = str(fpath.relative_to(self.root))
                v = self.policy.validate_path(rel)
                if v:
                    continue
                try:
                    size = fpath.stat().st_size
                except OSError:
                    continue
                sv = self.policy.validate_file_size(size)
                if sv:
                    continue
                try:
                    text = fpath.read_text(encoding="utf-8")
                    result[rel] = content_hash(text)
                except (UnicodeDecodeError, OSError):
                    continue
        return result
