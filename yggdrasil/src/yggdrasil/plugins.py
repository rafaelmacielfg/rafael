"""Plugin system for Yggdrasil.

Provides hooks that Module 2 (Huginn) and other future modules can
implement to extend Yggdrasil's behaviour.
"""

from __future__ import annotations

import importlib
import logging
from abc import ABC, abstractmethod
from typing import Any

from yggdrasil.models import CommandResult, FileChange, Plan, RunStatus

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Plugin interface (abstract)
# ---------------------------------------------------------------------------

class YggdrasilPlugin(ABC):
    """Base class that plugins should subclass."""

    @property
    @abstractmethod
    def name(self) -> str:
        """Human-readable plugin name."""
        ...

    # Hooks – all are optional; default implementations are no-ops.

    def on_run_start(self, context: dict[str, Any]) -> None:  # noqa: B027
        """Called at the beginning of a run."""

    def on_before_plan(self, context: dict[str, Any]) -> None:  # noqa: B027
        """Called before the planner produces a plan."""

    def on_after_plan(self, context: dict[str, Any], plan: Plan) -> None:  # noqa: B027
        """Called after the planner produces a plan."""

    def on_before_apply(self, context: dict[str, Any], plan: Plan) -> None:  # noqa: B027
        """Called before applying changes to the workspace."""

    def on_after_apply(self, context: dict[str, Any], changes: list[FileChange]) -> None:  # noqa: B027
        """Called after applying changes."""

    def on_before_validate(self, context: dict[str, Any]) -> None:  # noqa: B027
        """Called before running validation commands."""

    def on_after_validate(self, context: dict[str, Any], command_results: list[CommandResult]) -> None:  # noqa: B027
        """Called after validation commands finish."""

    def on_run_end(self, context: dict[str, Any], status: RunStatus) -> None:  # noqa: B027
        """Called at the end of a run."""


# ---------------------------------------------------------------------------
# Plugin manager
# ---------------------------------------------------------------------------

class PluginManager:
    """Load and dispatch hooks to registered plugins."""

    def __init__(self) -> None:
        self.plugins: list[YggdrasilPlugin] = []

    def load(self, import_paths: list[str]) -> None:
        """Import plugins by dotted path.

        Each path should resolve to a class that subclasses YggdrasilPlugin.
        Example: ``mypackage.myplugin.MyPlugin``
        """
        for path in import_paths:
            try:
                module_path, class_name = path.rsplit(".", 1)
                module = importlib.import_module(module_path)
                cls = getattr(module, class_name)
                instance = cls()
                if not isinstance(instance, YggdrasilPlugin):
                    logger.warning(
                        "Plugin %s does not subclass YggdrasilPlugin – skipping.",
                        path,
                    )
                    continue
                self.plugins.append(instance)
                logger.info("Loaded plugin: %s (%s)", instance.name, path)
            except Exception:
                logger.warning("Failed to load plugin '%s'.", path, exc_info=True)

    # Dispatch helpers -------------------------------------------------------

    def _dispatch(self, hook_name: str, *args: Any, **kwargs: Any) -> None:
        for plugin in self.plugins:
            try:
                getattr(plugin, hook_name)(*args, **kwargs)
            except Exception:
                logger.warning(
                    "Plugin %s raised in hook %s – continuing.",
                    plugin.name,
                    hook_name,
                    exc_info=True,
                )

    def on_run_start(self, context: dict[str, Any]) -> None:
        self._dispatch("on_run_start", context)

    def on_before_plan(self, context: dict[str, Any]) -> None:
        self._dispatch("on_before_plan", context)

    def on_after_plan(self, context: dict[str, Any], plan: Plan) -> None:
        self._dispatch("on_after_plan", context, plan)

    def on_before_apply(self, context: dict[str, Any], plan: Plan) -> None:
        self._dispatch("on_before_apply", context, plan)

    def on_after_apply(self, context: dict[str, Any], changes: list[FileChange]) -> None:
        self._dispatch("on_after_apply", context, changes)

    def on_before_validate(self, context: dict[str, Any]) -> None:
        self._dispatch("on_before_validate", context)

    def on_after_validate(self, context: dict[str, Any], command_results: list[CommandResult]) -> None:
        self._dispatch("on_after_validate", context, command_results)

    def on_run_end(self, context: dict[str, Any], status: RunStatus) -> None:
        self._dispatch("on_run_end", context, status)
