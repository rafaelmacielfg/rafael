"""End-to-end test using the py_miniproject fixture.

The fixture has a deliberately broken function (returns 1 instead of 2).
Yggdrasil should detect the assertion mismatch and fix it.
"""

import json
import os
import shutil
from pathlib import Path

import pytest

from yggdrasil.config import load_config
from yggdrasil.executor import evolve


FIXTURE_DIR = Path(__file__).parent / "fixtures" / "py_miniproject"


def _copy_fixture(tmp_path: Path) -> Path:
    """Copy the fixture into a temp directory so we don't mutate the original."""
    dest = tmp_path / "py_miniproject"
    shutil.copytree(FIXTURE_DIR, dest)
    return dest


class TestEndToEndEvolve:
    """Full evolve loop on the py_miniproject fixture."""

    def test_evolve_fixes_failing_test(self, tmp_path):
        project = _copy_fixture(tmp_path)

        cfg = load_config(
            root=str(project),
            cli_overrides={
                "objective": "Fix the failing test so that pytest passes.",
                "validation_commands": ["python -m pytest -q"],
                "iteration_limit": 5,
                "report_path": str(project / "yggdrasil_report.md"),
                "audit_path": str(project / "yggdrasil_audit.jsonl"),
            },
        )

        run = evolve(cfg)

        # The planner should have fixed the return value
        assert run.status.value == "SUCCESS", (
            f"Expected SUCCESS but got {run.status.value}: {run.summary}"
        )

        # Verify the report was generated
        report_path = project / "yggdrasil_report.md"
        assert report_path.exists()
        report_text = report_path.read_text()
        assert "SUCCESS" in report_text

        # Verify audit log was generated with expected events
        audit_path = project / "yggdrasil_audit.jsonl"
        assert audit_path.exists()
        events = []
        for line in audit_path.read_text().strip().splitlines():
            events.append(json.loads(line))

        event_types = [e["event_type"] for e in events]
        assert "RUN_STARTED" in event_types
        assert "CONFIG_LOADED" in event_types
        assert "ITERATION_STARTED" in event_types
        assert "RUN_FINISHED" in event_types

        # Verify .mimir/ directory was created
        assert (project / ".mimir").is_dir()

    def test_evolve_dry_run_no_file_changes(self, tmp_path):
        project = _copy_fixture(tmp_path)

        # Read the core.py content before
        core_before = (project / "py_miniproject" / "core.py").read_text()

        cfg = load_config(
            root=str(project),
            cli_overrides={
                "objective": "Fix the failing test so that pytest passes.",
                "validation_commands": ["python -m pytest -q"],
                "iteration_limit": 3,
                "dry_run": True,
                "report_path": str(project / "yggdrasil_report.md"),
                "audit_path": str(project / "yggdrasil_audit.jsonl"),
            },
        )

        run = evolve(cfg)

        # Dry-run should not have modified the source file
        core_after = (project / "py_miniproject" / "core.py").read_text()
        assert core_before == core_after, "dry-run must not modify files"

        # Report and audit should still be generated
        assert (project / "yggdrasil_report.md").exists()
        assert (project / "yggdrasil_audit.jsonl").exists()

    def test_evolve_blocked_command(self, tmp_path):
        project = _copy_fixture(tmp_path)

        cfg = load_config(
            root=str(project),
            cli_overrides={
                "objective": "Run something not allowed.",
                "validation_commands": ["rm -rf /"],
                "iteration_limit": 2,
                "report_path": str(project / "yggdrasil_report.md"),
                "audit_path": str(project / "yggdrasil_audit.jsonl"),
            },
        )

        run = evolve(cfg)

        assert run.status.value == "BLOCKED"
        assert (project / "yggdrasil_report.md").exists()
