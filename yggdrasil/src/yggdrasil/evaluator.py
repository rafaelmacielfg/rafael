"""Evaluator: decides if an iteration passed, failed, or is blocked, and
produces failure analysis / next-action reasoning.
"""

from __future__ import annotations

import re

from yggdrasil.models import CommandResult, IterationResult


def _extract_failure_snippet(stderr: str, stdout: str, max_lines: int = 30) -> str:
    """Pull the most relevant failure lines from command output."""
    combined = stderr.strip() or stdout.strip()
    if not combined:
        return "(no output)"
    lines = combined.splitlines()
    # Try to find lines with common error patterns
    error_lines: list[str] = []
    patterns = [
        re.compile(r"(Error|Exception|FAILED|FAIL|error\[)", re.IGNORECASE),
        re.compile(r"(assert|AssertionError|ImportError|ModuleNotFoundError|SyntaxError)", re.IGNORECASE),
        re.compile(r"(File \".+\", line \d+)"),
    ]
    for line in lines:
        for pat in patterns:
            if pat.search(line):
                error_lines.append(line)
                break

    if error_lines:
        return "\n".join(error_lines[:max_lines])
    # Fallback: last N lines
    return "\n".join(lines[-max_lines:])


def _generate_next_action(failure_snippet: str) -> str:
    """Suggest a course of action based on common patterns."""
    lower = failure_snippet.lower()
    if "importerror" in lower or "modulenotfounderror" in lower:
        return "Fix missing import or create the missing module."
    if "syntaxerror" in lower:
        return "Fix the syntax error at the indicated file and line."
    if "assertionerror" in lower or "assert" in lower:
        return "Adjust the implementation to satisfy the failing assertion."
    if "nameerror" in lower:
        return "Define the missing name or fix the typo."
    if "filenotfounderror" in lower:
        return "Create the missing file or fix the path."
    if "typeerror" in lower:
        return "Fix the type mismatch in the indicated call."
    return "Analyse the error output and apply a minimal fix."


def evaluate(
    command_results: list[CommandResult],
) -> tuple[IterationResult, str | None, str | None]:
    """Evaluate an iteration's command results.

    Returns (result, failure_analysis, next_action_reason).
    """
    if not command_results:
        return IterationResult.FAIL, "No commands were executed.", "Ensure validation commands are configured."

    all_pass = all(cr.exit_code == 0 for cr in command_results)
    if all_pass:
        return IterationResult.PASS, None, None

    # Collect failure info
    snippets: list[str] = []
    for cr in command_results:
        if cr.exit_code != 0:
            snippet = _extract_failure_snippet(cr.stderr, cr.stdout)
            snippets.append(f"[{cr.command}] exit={cr.exit_code}\n{snippet}")

    failure_analysis = "\n---\n".join(snippets)
    next_action = _generate_next_action(failure_analysis)
    return IterationResult.FAIL, failure_analysis, next_action
