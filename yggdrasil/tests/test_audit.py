"""Tests for the JSONL audit logger."""

import json

import pytest

from yggdrasil.audit import AuditLogger
from yggdrasil.models import AuditEventType


@pytest.fixture
def audit_path(tmp_path):
    return str(tmp_path / "audit.jsonl")


@pytest.fixture
def logger(audit_path):
    return AuditLogger(audit_path, run_id="test-run-001")


class TestAuditLogger:
    def test_file_created(self, logger, audit_path):
        from pathlib import Path
        assert Path(audit_path).exists()

    def test_log_and_read(self, logger):
        logger.log(AuditEventType.RUN_STARTED, {"root": "/tmp/proj"})
        logger.log(AuditEventType.CONFIG_LOADED, {"safe_mode": True})
        logger.log(AuditEventType.RUN_FINISHED, {"status": "SUCCESS"})

        events = logger.read_events()
        assert len(events) == 3

    def test_event_structure(self, logger):
        logger.log(AuditEventType.RUN_STARTED, {"key": "value"})
        events = logger.read_events()
        ev = events[0]
        assert "timestamp" in ev
        assert ev["run_id"] == "test-run-001"
        assert ev["event_type"] == "RUN_STARTED"
        assert ev["payload"]["key"] == "value"

    def test_event_order(self, logger):
        types = [
            AuditEventType.RUN_STARTED,
            AuditEventType.CONFIG_LOADED,
            AuditEventType.ITERATION_STARTED,
            AuditEventType.PLAN_CREATED,
            AuditEventType.COMMAND_STARTED,
            AuditEventType.COMMAND_FINISHED,
            AuditEventType.ITERATION_RESULT,
            AuditEventType.RUN_FINISHED,
        ]
        for t in types:
            logger.log(t)

        events = logger.read_events()
        assert len(events) == 8
        assert [e["event_type"] for e in events] == [t.value for t in types]

    def test_each_line_is_valid_json(self, logger, audit_path):
        logger.log(AuditEventType.RUN_STARTED, {"x": 1})
        logger.log(AuditEventType.RUN_FINISHED, {"x": 2})

        from pathlib import Path
        lines = Path(audit_path).read_text().strip().splitlines()
        assert len(lines) == 2
        for line in lines:
            parsed = json.loads(line)
            assert isinstance(parsed, dict)
