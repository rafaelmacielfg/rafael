"""Command runner with timeout, stdout/stderr capture, and whitelist enforcement."""

from __future__ import annotations

import subprocess
import time
from typing import Optional

from yggdrasil.config import YggdrasilConfig
from yggdrasil.models import CommandResult
from yggdrasil.policies import PolicyEngine, PolicyViolation

MAX_OUTPUT_CHARS = 20_000


def _truncate(text: str, limit: int = MAX_OUTPUT_CHARS) -> str:
    if len(text) <= limit:
        return text
    return text[:limit] + "\n... [truncated]"


class CommandBlocked(Exception):
    """Raised when a command is not allowed by policy."""

    def __init__(self, violation: PolicyViolation) -> None:
        self.violation = violation
        super().__init__(violation.message)


class Runner:
    """Execute shell commands inside the project root with safety checks."""

    def __init__(self, config: YggdrasilConfig) -> None:
        self.config = config
        self.policy = PolicyEngine(config)

    def run(self, command: str) -> CommandResult:
        """Run *command* inside root_path.

        Raises CommandBlocked if the command is not whitelisted.
        """
        v = self.policy.validate_command(command)
        if v:
            raise CommandBlocked(v)

        start = time.monotonic()
        try:
            proc = subprocess.run(
                command,
                shell=True,
                cwd=self.config.root_path,
                capture_output=True,
                timeout=self.config.command_timeout_sec,
            )
            elapsed_ms = int((time.monotonic() - start) * 1000)
            return CommandResult(
                command=command,
                exit_code=proc.returncode,
                stdout=_truncate(proc.stdout.decode("utf-8", errors="replace")),
                stderr=_truncate(proc.stderr.decode("utf-8", errors="replace")),
                duration_ms=elapsed_ms,
            )
        except subprocess.TimeoutExpired:
            elapsed_ms = int((time.monotonic() - start) * 1000)
            return CommandResult(
                command=command,
                exit_code=-1,
                stdout="",
                stderr=f"Command timed out after {self.config.command_timeout_sec}s",
                duration_ms=elapsed_ms,
            )
