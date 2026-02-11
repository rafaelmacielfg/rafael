"""Configuration loader for Yggdrasil.

Reads yggdrasil.yaml / .yggdrasil.yaml from the project root and merges
with CLI overrides.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

import yaml


# ---------------------------------------------------------------------------
# Default values
# ---------------------------------------------------------------------------

DEFAULT_BLOCKED_PATHS: list[str] = [
    ".git/",
    "node_modules/",
    "dist/",
    "build/",
    ".venv/",
    "__pycache__/",
]

DEFAULT_MAX_FILE_SIZE_KB = 512
DEFAULT_MAX_DIFF_CHARS = 20_000
DEFAULT_ITERATION_LIMIT = 10
DEFAULT_COMMAND_TIMEOUT_SEC = 600


# ---------------------------------------------------------------------------
# Configuration dataclass
# ---------------------------------------------------------------------------

@dataclass
class YggdrasilConfig:
    allowed_commands: list[str] = field(default_factory=list)
    blocked_paths: list[str] = field(default_factory=lambda: list(DEFAULT_BLOCKED_PATHS))
    max_file_size_kb: int = DEFAULT_MAX_FILE_SIZE_KB
    max_diff_chars: int = DEFAULT_MAX_DIFF_CHARS
    iteration_limit: int = DEFAULT_ITERATION_LIMIT
    command_timeout_sec: int = DEFAULT_COMMAND_TIMEOUT_SEC
    allow_delete: bool = False
    safe_mode: bool = True
    plugins: list[str] = field(default_factory=list)

    # Runtime-only (not persisted in YAML)
    root_path: str = ""
    objective: str = ""
    validation_commands: list[str] = field(default_factory=list)
    report_path: str = ""
    audit_path: str = ""
    dry_run: bool = False
    verbose: bool = False


# ---------------------------------------------------------------------------
# Loader
# ---------------------------------------------------------------------------

def _find_config_file(root: Path) -> Optional[Path]:
    """Return the first config file found in *root*."""
    for name in ("yggdrasil.yaml", ".yggdrasil.yaml"):
        p = root / name
        if p.is_file():
            return p
    return None


def _apply_yaml(cfg: YggdrasilConfig, data: dict[str, Any]) -> None:
    """Overlay *data* from YAML onto *cfg*."""
    simple_keys = [
        "max_file_size_kb",
        "max_diff_chars",
        "iteration_limit",
        "command_timeout_sec",
        "allow_delete",
        "safe_mode",
    ]
    for key in simple_keys:
        if key in data:
            setattr(cfg, key, data[key])

    if "allowed_commands" in data and isinstance(data["allowed_commands"], list):
        cfg.allowed_commands = data["allowed_commands"]
    if "blocked_paths" in data and isinstance(data["blocked_paths"], list):
        cfg.blocked_paths = data["blocked_paths"]
    if "plugins" in data and isinstance(data["plugins"], list):
        cfg.plugins = data["plugins"]


def load_config(
    root: str,
    config_path: Optional[str] = None,
    cli_overrides: Optional[dict[str, Any]] = None,
) -> YggdrasilConfig:
    """Build the effective configuration.

    Priority: CLI flags > YAML file > defaults.
    """
    cfg = YggdrasilConfig()
    root_p = Path(root).resolve()

    # Load from YAML ---------------------------------------------------------
    yaml_path = Path(config_path) if config_path else _find_config_file(root_p)
    if yaml_path and yaml_path.is_file():
        with open(yaml_path, "r", encoding="utf-8") as fh:
            raw = yaml.safe_load(fh) or {}
        if isinstance(raw, dict):
            _apply_yaml(cfg, raw)

    # Apply CLI overrides ----------------------------------------------------
    overrides = cli_overrides or {}
    if "iteration_limit" in overrides and overrides["iteration_limit"] is not None:
        cfg.iteration_limit = overrides["iteration_limit"]
    if overrides.get("allow_delete"):
        cfg.allow_delete = True
    if overrides.get("unsafe"):
        cfg.safe_mode = False
    if overrides.get("verbose"):
        cfg.verbose = True
    if overrides.get("dry_run"):
        cfg.dry_run = True

    # Runtime fields ----------------------------------------------------------
    cfg.root_path = str(root_p)
    cfg.objective = overrides.get("objective", "")
    cfg.validation_commands = overrides.get("validation_commands", [])
    cfg.report_path = overrides.get("report_path", str(root_p / "yggdrasil_report.md"))
    cfg.audit_path = overrides.get("audit_path", str(root_p / "yggdrasil_audit.jsonl"))

    return cfg
