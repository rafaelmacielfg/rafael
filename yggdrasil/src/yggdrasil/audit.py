"""JSONL audit logger for Yggdrasil."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from yggdrasil.models import AuditEvent, AuditEventType


class AuditLogger:
    """Append-only JSONL audit logger."""

    def __init__(self, path: str, run_id: str) -> None:
        self.path = Path(path)
        self.run_id = run_id
        # Ensure parent directory exists
        self.path.parent.mkdir(parents=True, exist_ok=True)
        # Truncate/create the file
        self.path.write_text("", encoding="utf-8")

    def log(self, event_type: AuditEventType, payload: dict[str, Any] | None = None) -> None:
        """Append one audit event to the JSONL file."""
        event = AuditEvent(
            run_id=self.run_id,
            event_type=event_type,
            payload=payload or {},
        )
        line = event.model_dump_json() + "\n"
        with open(self.path, "a", encoding="utf-8") as fh:
            fh.write(line)

    def read_events(self) -> list[dict[str, Any]]:
        """Read back all events (useful for testing)."""
        events: list[dict[str, Any]] = []
        with open(self.path, "r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if line:
                    events.append(json.loads(line))
        return events
