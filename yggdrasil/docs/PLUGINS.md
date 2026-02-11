# Yggdrasil Plugin System

## Overview

Yggdrasil exposes a hook-based plugin architecture. Plugins can observe and influence every stage of the evolve pipeline without modifying Yggdrasil's core.

## Plugin Interface

All plugins must subclass `yggdrasil.plugins.YggdrasilPlugin`:

```python
from yggdrasil.plugins import YggdrasilPlugin
from yggdrasil.models import Plan, FileChange, CommandResult, RunStatus

class MyPlugin(YggdrasilPlugin):
    @property
    def name(self) -> str:
        return "my-plugin"

    def on_run_start(self, context: dict) -> None:
        """Called at the beginning of a run."""
        pass

    def on_before_plan(self, context: dict) -> None:
        """Called before the planner produces a plan."""
        pass

    def on_after_plan(self, context: dict, plan: Plan) -> None:
        """Called after the planner produces a plan."""
        pass

    def on_before_apply(self, context: dict, plan: Plan) -> None:
        """Called before applying changes to the workspace."""
        pass

    def on_after_apply(self, context: dict, changes: list[FileChange]) -> None:
        """Called after applying changes."""
        pass

    def on_before_validate(self, context: dict) -> None:
        """Called before running validation commands."""
        pass

    def on_after_validate(self, context: dict, command_results: list[CommandResult]) -> None:
        """Called after validation commands finish."""
        pass

    def on_run_end(self, context: dict, status: RunStatus) -> None:
        """Called at the end of a run."""
        pass
```

All hooks are optional — the base class provides no-op defaults.

## Enabling Plugins

Add the plugin's import path to `yggdrasil.yaml`:

```yaml
plugins:
  - "mypackage.myplugin.MyPlugin"
```

Yggdrasil will import and instantiate each plugin at the start of the run.

## Context Object

Every hook receives a `context` dict with:

| Key          | Type   | Description                         |
| ------------ | ------ | ----------------------------------- |
| `run_id`     | str    | UUID of the current run             |
| `root_path`  | str    | Absolute path to the project root   |
| `objective`  | str    | The objective string                |
| `config`     | object | The effective YggdrasilConfig       |

## Error Handling

If a plugin raises an exception in any hook:

- The exception is caught and logged as a **warning** in the audit
- Execution continues normally
- The run is **not** blocked or failed due to a plugin error

## The `.mimir/` Convention

At the start of every `evolve` run, Yggdrasil creates a `<root>/.mimir/` directory (if it doesn't exist). This directory is reserved for ecosystem metadata:

- Plugins can read/write data here
- Future modules store their outputs here
- It should be added to `.gitignore` if not intended for version control

## Huginn (Module 2) — Future Contract

Huginn will be a plugin that implements `on_run_start` to produce a **ProjectProfile** containing:

- Detected languages
- Detected frameworks
- Recommended build/test commands
- Summarized repository tree

The output will be written to:

```
<root>/.mimir/huginn_profile.json
```

### Expected schema (preview):

```json
{
  "languages": ["python"],
  "frameworks": ["pytest", "setuptools"],
  "recommended_commands": {
    "test": "python -m pytest",
    "lint": "ruff check ."
  },
  "tree_summary": "src/ (3 files), tests/ (2 files), docs/ (1 file)"
}
```

Yggdrasil does **not** implement Huginn. It only:

1. Creates `.mimir/`
2. Provides the plugin hooks
3. Documents the contract

Huginn will be developed as a separate module that registers as a Yggdrasil plugin.
