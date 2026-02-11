"""Markdown report generator for Yggdrasil runs."""

from __future__ import annotations

from pathlib import Path

from yggdrasil.config import YggdrasilConfig
from yggdrasil.models import Run


def generate_report(run: Run, config: YggdrasilConfig) -> str:
    """Generate a Markdown report and write it to config.report_path.

    Returns the report text.
    """
    lines: list[str] = []

    lines.append("# Yggdrasil Report")
    lines.append("")

    # Objective
    lines.append("## Objective")
    lines.append("")
    lines.append(run.objective or "(none)")
    lines.append("")

    # Effective config summary
    lines.append("## Effective Configuration")
    lines.append("")
    lines.append(f"- **Root**: `{config.root_path}`")
    lines.append(f"- **Iteration limit**: {config.iteration_limit}")
    lines.append(f"- **Dry-run**: {config.dry_run}")
    lines.append(f"- **Safe mode**: {config.safe_mode}")
    lines.append(f"- **Allow delete**: {config.allow_delete}")
    lines.append(f"- **Allowed commands**: {config.allowed_commands}")
    lines.append(f"- **Blocked paths**: {config.blocked_paths}")
    lines.append("")

    # Final result
    lines.append("## Result")
    lines.append("")
    lines.append(f"**Status**: {run.status.value}")
    lines.append("")
    lines.append(f"**Summary**: {run.summary}")
    lines.append("")

    # Iterations
    lines.append("## Iterations")
    lines.append("")

    if not run.iterations:
        lines.append("_No iterations executed._")
        lines.append("")
    else:
        for it in run.iterations:
            lines.append(f"### Iteration {it.iteration_index}")
            lines.append("")

            # Plan
            lines.append("**Plan:**")
            lines.append("")
            for step in it.plan.steps:
                lines.append(f"- `{step.type.value}` {step.target}: {step.description}")
            lines.append("")

            # Changes
            lines.append("**Changes:**")
            lines.append("")
            if it.changes:
                for ch in it.changes:
                    lines.append(f"- `{ch.action.value}` `{ch.path}`")
            else:
                lines.append("- (none)")
            lines.append("")

            # Commands
            lines.append("**Commands:**")
            lines.append("")
            if it.commands_executed:
                for cr in it.commands_executed:
                    status = "PASS" if cr.exit_code == 0 else f"FAIL (exit {cr.exit_code})"
                    lines.append(f"- `{cr.command}` → {status} ({cr.duration_ms}ms)")
            else:
                lines.append("- (none executed)")
            lines.append("")

            # Failure analysis
            if it.failure_analysis:
                lines.append("**Failure analysis:**")
                lines.append("")
                lines.append("```")
                lines.append(it.failure_analysis[:3000])
                lines.append("```")
                lines.append("")

            if it.next_action_reason:
                lines.append(f"**Next action**: {it.next_action_reason}")
                lines.append("")

    # Diffs
    lines.append("## Diffs")
    lines.append("")
    has_diffs = False
    for it in run.iterations:
        for ch in it.changes:
            if ch.diff_unified:
                has_diffs = True
                lines.append(f"### `{ch.path}` ({ch.action.value})")
                lines.append("")
                lines.append("```diff")
                # Truncate very long diffs in the report
                diff_text = ch.diff_unified
                if len(diff_text) > 5000:
                    diff_text = diff_text[:5000] + "\n... [truncated in report]"
                lines.append(diff_text)
                lines.append("```")
                lines.append("")
    if not has_diffs:
        lines.append("_No diffs generated._")
        lines.append("")

    # Next steps
    lines.append("## Next Steps")
    lines.append("")
    if run.status.value == "SUCCESS":
        lines.append("- All validations passed. Review changes and commit if satisfied.")
    elif run.status.value == "BLOCKED":
        lines.append("- Run was blocked by a policy violation. Review the audit log for details.")
        lines.append("- Adjust `yggdrasil.yaml` or CLI flags and retry.")
    else:
        lines.append("- Run did not converge within the iteration limit.")
        lines.append("- Review failure analyses above and consider manual intervention.")
        lines.append("- Increase `--iterations` or adjust the objective for a simpler scope.")
    lines.append("")

    report_text = "\n".join(lines)

    # Write to disk
    report_path = Path(config.report_path)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(report_text, encoding="utf-8")

    return report_text
