"""Executor: orchestrates the evolve pipeline loop.

Pipeline:
  0. Load effective config
  1. Validate & prepare sandbox
  2. Initialise audit
  3. Ensure .mimir/ directory
  4. Pre-snapshot
  5. Iteration loop (plan -> apply -> validate -> evaluate)
  6. Generate report
  7. Finalise audit
"""

from __future__ import annotations

import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from yggdrasil.audit import AuditLogger
from yggdrasil.config import YggdrasilConfig
from yggdrasil.evaluator import evaluate
from yggdrasil.models import (
    AuditEventType,
    FileChange,
    Iteration,
    IterationResult,
    Plan,
    PlanStep,
    PlanStepType,
    Run,
    RunStatus,
)
from yggdrasil.planner import create_plan
from yggdrasil.plugins import PluginManager
from yggdrasil.report import generate_report
from yggdrasil.runner import CommandBlocked, Runner
from yggdrasil.workspace import Workspace, WorkspaceError


def _apply_step(
    step: PlanStep,
    workspace: Workspace,
    dry_run: bool,
    failure_analysis: str | None = None,
) -> Optional[FileChange]:
    """Apply a single PlanStep and return the resulting FileChange (or None)."""

    if step.type == PlanStepType.CREATE_FILE:
        content = step.payload.get("content", f"# {step.description}\n")
        if dry_run:
            return workspace.simulate_write(step.target, content)
        return workspace.write_text(step.target, content)

    if step.type == PlanStepType.REPLACE_TEXT:
        source_file = step.payload.get("source_file", step.target)
        old_val = step.payload.get("old_value")
        new_val = step.payload.get("new_value")
        if not old_val or not new_val:
            return None

        text = workspace.read_text(source_file)
        if text is None:
            return None

        # Try to do smart replacement: find `return <old_val>` as a
        # statement (line start) and replace with `return <new_val>`.
        # Use MULTILINE so ^ matches line starts.
        new_text = text
        # Pattern: line that is only whitespace + return + value
        stmt_pattern = rf"(^\s+return\s+){re.escape(old_val)}(\b)"
        if re.search(stmt_pattern, text, re.MULTILINE):
            new_text = re.sub(stmt_pattern, rf"\g<1>{new_val}\g<2>", text, count=1, flags=re.MULTILINE)
        elif old_val in text:
            new_text = text.replace(old_val, new_val, 1)

        if new_text == text:
            return None

        if dry_run:
            return workspace.simulate_write(source_file, new_text)
        return workspace.write_text(source_file, new_text)

    if step.type in (PlanStepType.MODIFY_FILE, PlanStepType.APPEND_TEXT):
        target = step.target
        if target in ("(auto-detect)", "(detect from context)"):
            return None

        text = workspace.read_text(target)
        if text is None:
            # File doesn't exist yet
            content = step.payload.get("content", f"# {step.description}\n")
            if dry_run:
                return workspace.simulate_write(target, content)
            return workspace.write_text(target, content)

        content = step.payload.get("content")
        if content:
            if step.type == PlanStepType.APPEND_TEXT:
                new_text = text + "\n" + content
            else:
                new_text = content
            if dry_run:
                return workspace.simulate_write(target, new_text)
            return workspace.write_text(target, new_text)

        return None

    if step.type == PlanStepType.ADD_TEST:
        content = step.payload.get("content", f"# Test: {step.description}\n")
        if dry_run:
            return workspace.simulate_write(step.target, content)
        return workspace.write_text(step.target, content)

    return None


def evolve(config: YggdrasilConfig) -> Run:
    """Execute the full evolve pipeline. Returns the completed Run."""

    # --- 0. Prepare Run object ---
    run = Run(
        root_path=config.root_path,
        objective=config.objective,
        validation_commands=list(config.validation_commands),
        iteration_limit=config.iteration_limit,
    )
    audit = AuditLogger(config.audit_path, run.run_id)
    plugin_mgr = PluginManager()
    plugin_mgr.load(config.plugins)
    workspace = Workspace(config)
    runner = Runner(config)

    context = {
        "run_id": run.run_id,
        "root_path": config.root_path,
        "objective": config.objective,
        "config": config,
    }

    # --- 1. Validate sandbox ---
    root_p = Path(config.root_path).resolve()
    if not root_p.is_dir():
        run.status = RunStatus.BLOCKED
        run.summary = f"Root path '{config.root_path}' is not a directory."
        run.ended_at = datetime.now(timezone.utc).isoformat()
        audit.log(AuditEventType.RUN_STARTED, {"root_path": config.root_path})
        audit.log(AuditEventType.RUN_FINISHED, {"status": run.status.value, "summary": run.summary})
        generate_report(run, config)
        return run

    # --- 2. Audit: RUN_STARTED, CONFIG_LOADED ---
    audit.log(AuditEventType.RUN_STARTED, {
        "root_path": config.root_path,
        "objective": config.objective,
    })
    audit.log(AuditEventType.CONFIG_LOADED, {
        "allowed_commands": config.allowed_commands,
        "blocked_paths": config.blocked_paths,
        "iteration_limit": config.iteration_limit,
        "dry_run": config.dry_run,
        "safe_mode": config.safe_mode,
    })

    # --- Plugin: on_run_start ---
    plugin_mgr.on_run_start(context)

    # --- 3. Ensure .mimir/ directory ---
    mimir_dir = root_p / ".mimir"
    mimir_dir.mkdir(exist_ok=True)

    # --- 4. Pre-snapshot ---
    _snapshot_before = workspace.snapshot()

    # --- 5. Iteration loop ---
    failure_analysis: str | None = None
    next_action_reason: str | None = None

    for idx in range(1, config.iteration_limit + 1):
        iteration = Iteration(iteration_index=idx)
        audit.log(AuditEventType.ITERATION_STARTED, {"iteration_index": idx})

        # -- 5a. PLAN --
        plugin_mgr.on_before_plan(context)
        plan: Plan = create_plan(config, failure_analysis, next_action_reason)
        iteration.plan = plan
        audit.log(AuditEventType.PLAN_CREATED, {
            "iteration_index": idx,
            "steps": [s.model_dump() for s in plan.steps],
        })
        plugin_mgr.on_after_plan(context, plan)

        # -- 5b. APPLY --
        plugin_mgr.on_before_apply(context, plan)
        changes: list[FileChange] = []
        blocked = False
        for step in plan.steps:
            try:
                fc = _apply_step(step, workspace, config.dry_run, failure_analysis)
                if fc:
                    changes.append(fc)
                    audit.log(AuditEventType.FILE_CHANGED, {
                        "path": fc.path,
                        "action": fc.action.value,
                    })
            except WorkspaceError as exc:
                audit.log(AuditEventType.ITERATION_RESULT, {
                    "iteration_index": idx,
                    "result": "BLOCKED",
                    "reason": str(exc),
                })
                iteration.result = IterationResult.BLOCKED
                iteration.failure_analysis = str(exc)
                run.iterations.append(iteration)
                run.status = RunStatus.BLOCKED
                run.summary = f"Blocked by policy: {exc}"
                blocked = True
                break
        iteration.changes = changes
        plugin_mgr.on_after_apply(context, changes)

        if blocked:
            break

        # -- 5c. VALIDATE --
        if config.dry_run:
            # In dry-run, skip actual command execution
            iteration.result = IterationResult.PASS
            audit.log(AuditEventType.ITERATION_RESULT, {
                "iteration_index": idx,
                "result": "PASS",
                "note": "dry-run: commands not executed",
            })
            run.iterations.append(iteration)
            run.status = RunStatus.SUCCESS
            run.summary = "Dry-run completed successfully."
            break

        plugin_mgr.on_before_validate(context)
        cmd_results = []
        cmd_blocked = False
        for cmd in config.validation_commands:
            audit.log(AuditEventType.COMMAND_STARTED, {"command": cmd})
            try:
                cr = runner.run(cmd)
                cmd_results.append(cr)
                audit.log(AuditEventType.COMMAND_FINISHED, {
                    "command": cmd,
                    "exit_code": cr.exit_code,
                    "duration_ms": cr.duration_ms,
                })
            except CommandBlocked as exc:
                audit.log(AuditEventType.COMMAND_FINISHED, {
                    "command": cmd,
                    "blocked": True,
                    "reason": str(exc),
                })
                iteration.result = IterationResult.BLOCKED
                iteration.failure_analysis = str(exc)
                run.iterations.append(iteration)
                run.status = RunStatus.BLOCKED
                run.summary = f"Command blocked by policy: {exc}"
                cmd_blocked = True
                break
        iteration.commands_executed = cmd_results
        plugin_mgr.on_after_validate(context, cmd_results)

        if cmd_blocked:
            break

        # -- 5d. EVALUATE --
        result, fa, nar = evaluate(cmd_results)
        iteration.result = result
        iteration.failure_analysis = fa
        iteration.next_action_reason = nar
        run.iterations.append(iteration)

        audit.log(AuditEventType.ITERATION_RESULT, {
            "iteration_index": idx,
            "result": result.value,
            "failure_analysis": fa,
            "next_action_reason": nar,
        })

        if result == IterationResult.PASS:
            run.status = RunStatus.SUCCESS
            run.summary = f"All validations passed after {idx} iteration(s)."
            break

        # Prepare for next iteration
        failure_analysis = fa
        next_action_reason = nar

    else:
        # Exhausted iterations
        run.status = RunStatus.FAILED
        run.summary = f"Failed after {config.iteration_limit} iterations."

    # --- 6. Report ---
    run.ended_at = datetime.now(timezone.utc).isoformat()
    generate_report(run, config)

    # --- 7. Finalise audit ---
    audit.log(AuditEventType.RUN_FINISHED, {
        "status": run.status.value,
        "summary": run.summary,
    })

    plugin_mgr.on_run_end(context, run.status)
    return run
