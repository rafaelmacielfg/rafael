"""Heuristic planner for Yggdrasil MVP.

Two strategies:
  A) Patch-by-Instruction – when there is no prior failure
  B) Fix-by-Log          – when the previous iteration failed
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Optional

from yggdrasil.config import YggdrasilConfig
from yggdrasil.models import Plan, PlanStep, PlanStepType


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _parse_file_line_from_traceback(text: str) -> Optional[tuple[str, int]]:
    """Extract (file, line_number) from a Python traceback snippet."""
    # Pattern 1: File "some/path.py", line 42
    matches = re.findall(r'File "(.+?)", line (\d+)', text)
    if matches:
        path, line = matches[-1]
        return path, int(line)
    # Pattern 2: pytest short format – tests/test_core.py:8: AssertionError
    matches = re.findall(r'(\S+\.py):(\d+):\s*\w+Error', text)
    if matches:
        path, line = matches[-1]
        return path, int(line)
    # Pattern 3: FAILED tests/test_core.py::test_name
    matches = re.findall(r'FAILED\s+(\S+\.py)::', text)
    if matches:
        return matches[-1], 0
    return None


def _parse_assertion_expected(text: str) -> Optional[tuple[str, str]]:
    """Try to extract expected vs actual from assert output.

    Handles patterns like:
        assert add(1, 1) == 2
        AssertionError: assert 1 == 2
        E       assert 1 == 2
    """
    # Pattern: assert <actual> == <expected>
    m = re.search(r"assert\s+(\S+)\s*==\s*(\S+)", text)
    if m:
        return m.group(1), m.group(2)
    return None


def _read_file_safe(root: str, rel_path: str) -> Optional[str]:
    """Read a file, returning None on any error."""
    try:
        p = Path(root) / rel_path
        return p.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None


# ---------------------------------------------------------------------------
# Strategy A: Patch-by-Instruction
# ---------------------------------------------------------------------------

def _plan_from_objective(objective: str, root: str) -> Plan:
    """Generate a plan from the objective text (no prior failure)."""
    obj_lower = objective.lower()
    steps: list[PlanStep] = []

    # Detect "create file" instructions
    create_match = re.search(r"cri(?:ar|e)\s+(?:o\s+)?arquivo\s+(\S+)", obj_lower)
    if not create_match:
        create_match = re.search(r"create\s+(?:a\s+)?file\s+(\S+)", obj_lower)
    if create_match:
        target = create_match.group(1).strip("\"'")
        steps.append(PlanStep(
            type=PlanStepType.CREATE_FILE,
            target=target,
            description=f"Create file '{target}' as requested.",
            payload={"content": f"# Created by Yggdrasil\n# Objective: {objective}\n"},
        ))

    # Detect "add function" instructions
    func_match = re.search(r"(?:adicionar|add)\s+(?:a\s+)?fun[cç][aã]o\s+(\w+)", obj_lower)
    if not func_match:
        func_match = re.search(r"(?:add|create)\s+(?:a\s+)?function\s+(\w+)", obj_lower)
    if func_match:
        func_name = func_match.group(1)
        steps.append(PlanStep(
            type=PlanStepType.MODIFY_FILE,
            target="(detect from context)",
            description=f"Add function '{func_name}'.",
            payload={"function_name": func_name},
        ))

    # If nothing detected, add a no-op/placeholder step
    if not steps:
        steps.append(PlanStep(
            type=PlanStepType.MODIFY_FILE,
            target="(auto-detect)",
            description="Objective is broad; will attempt minimal changes based on validation output.",
            payload={},
        ))

    return Plan(steps=steps)


# ---------------------------------------------------------------------------
# Strategy B: Fix-by-Log
# ---------------------------------------------------------------------------

def _plan_from_failure(
    failure_analysis: str,
    next_action_reason: str | None,
    root: str,
    objective: str,
) -> Plan:
    """Generate a fix plan from previous failure analysis."""
    steps: list[PlanStep] = []
    analysis_lower = failure_analysis.lower()

    # --- ImportError / ModuleNotFoundError ---
    import_match = re.search(
        r"(?:import|module)(?:error|notfounderror)[:\s]+.*?['\"](\S+?)['\"]",
        failure_analysis,
        re.IGNORECASE,
    )
    if not import_match:
        import_match = re.search(
            r"No module named ['\"](\S+?)['\"]",
            failure_analysis,
            re.IGNORECASE,
        )
    if import_match:
        module_name = import_match.group(1)
        steps.append(PlanStep(
            type=PlanStepType.CREATE_FILE,
            target=module_name.replace(".", "/") + ".py",
            description=f"Create missing module '{module_name}'.",
            payload={"content": f'"""Auto-created module {module_name}."""\n'},
        ))

    # --- SyntaxError ---
    if "syntaxerror" in analysis_lower:
        loc = _parse_file_line_from_traceback(failure_analysis)
        if loc:
            fpath, line_no = loc
            steps.append(PlanStep(
                type=PlanStepType.MODIFY_FILE,
                target=fpath,
                description=f"Fix syntax error near line {line_no}.",
                payload={"line": line_no},
            ))

    # --- AssertionError / test failing ---
    if "assert" in analysis_lower:
        loc = _parse_file_line_from_traceback(failure_analysis)
        pair = _parse_assertion_expected(failure_analysis)

        # Try to find the test file name from various sources
        test_file = None
        source_file = None

        if loc:
            test_file = loc[0]

        # Also try to extract test file from FAILED line or other patterns
        if not test_file:
            m = re.search(r"FAILED\s+(\S+test_\w+\.py)", failure_analysis)
            if m:
                test_file = m.group(1)
        if not test_file:
            m = re.search(r"(test_\w+\.py)", failure_analysis)
            if m:
                test_file = m.group(1)

        # Convention: tests/test_X.py tests .../X.py
        if test_file:
            m = re.search(r"test_(\w+)\.py", test_file)
            if m:
                base = m.group(1)
                # Search for a matching non-test file in root
                for p in Path(root).rglob(f"*{base}.py"):
                    rel = str(p.relative_to(root))
                    if "test" not in rel:
                        source_file = rel
                        break

        if source_file and pair:
            actual_val, expected_val = pair
            steps.append(PlanStep(
                type=PlanStepType.REPLACE_TEXT,
                target=source_file,
                description=(
                    f"Fix return value: change {actual_val} to {expected_val} "
                    f"in '{source_file}' to satisfy test assertion."
                ),
                payload={
                    "old_value": actual_val,
                    "new_value": expected_val,
                    "source_file": source_file,
                },
            ))
        elif source_file:
            steps.append(PlanStep(
                type=PlanStepType.MODIFY_FILE,
                target=source_file,
                description=f"Adjust implementation in '{source_file}' to pass test.",
                payload={},
            ))

    # Fallback: generic fix step
    if not steps:
        loc = _parse_file_line_from_traceback(failure_analysis)
        target = loc[0] if loc else "(auto-detect)"
        steps.append(PlanStep(
            type=PlanStepType.MODIFY_FILE,
            target=target,
            description=next_action_reason or "Apply minimal fix based on error output.",
            payload={"failure_analysis": failure_analysis[:2000]},
        ))

    return Plan(steps=steps)


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------

def create_plan(
    config: YggdrasilConfig,
    failure_analysis: str | None = None,
    next_action_reason: str | None = None,
) -> Plan:
    """Create a Plan for the current iteration.

    If *failure_analysis* is provided, uses Strategy B (Fix-by-Log).
    Otherwise, uses Strategy A (Patch-by-Instruction).
    """
    root = config.root_path
    if failure_analysis:
        return _plan_from_failure(failure_analysis, next_action_reason, root, config.objective)
    return _plan_from_objective(config.objective, root)
