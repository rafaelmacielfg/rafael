# Yggdrasil

**Module 1 of the Mímir ecosystem.**

Yggdrasil is a local autonomous engine that operates within a target repository. It executes a cycle of: **plan → apply changes → run validations → evaluate → iterate** — until tests pass, a limit is reached, or a policy blocks execution.

## Installation

```bash
cd yggdrasil
pip install -e ".[dev]"
```

## Quick Start

### 1. Doctor — check your project setup

```bash
yggdrasil doctor --root /path/to/your/project
```

This verifies that:

- The root directory exists, is a directory, and is writable
- Configuration loads successfully
- Allowed commands are configured (empty whitelist blocks everything)

### 2. Evolve — run the autonomous loop

```bash
yggdrasil evolve \
  --root /path/to/your/project \
  --objective "Fix the failing test" \
  --validate "python -m pytest -q" \
  --iterations 5
```

Options:

| Flag              | Default                           | Description                                      |
| ----------------- | --------------------------------- | ------------------------------------------------ |
| `--root`          | (required)                        | Root path of the target project                  |
| `--objective`     | (required)                        | What Yggdrasil should achieve                    |
| `--validate`      | (required, repeatable)            | Validation command(s) to run each iteration       |
| `--iterations`    | 10                                | Maximum iteration count                          |
| `--config`        | auto-detect in root               | Path to `yggdrasil.yaml`                         |
| `--report`        | `<root>/yggdrasil_report.md`      | Path for the Markdown report                     |
| `--audit`         | `<root>/yggdrasil_audit.jsonl`    | Path for the JSONL audit log                     |
| `--dry-run`       | false                             | Plan only; don't modify files                    |
| `--allow-delete`  | false                             | Allow file deletion                              |
| `--unsafe`        | false                             | Disable safe_mode (root confinement stays)       |
| `--verbose`       | false                             | Verbose output                                   |

### Example with the bundled fixture

```bash
# Copy the fixture to a temp dir (so originals aren't changed)
cp -r tests/fixtures/py_miniproject /tmp/miniproj

yggdrasil evolve \
  --root /tmp/miniproj \
  --objective "Fix the failing test so that pytest passes." \
  --validate "python -m pytest -q" \
  --iterations 5
```

## Configuration (`yggdrasil.yaml`)

Place a `yggdrasil.yaml` (or `.yggdrasil.yaml`) in the project root:

```yaml
allowed_commands:
  - "python -m pytest"
  - "pytest"

blocked_paths:
  - ".git/"
  - "node_modules/"
  - "dist/"
  - "build/"
  - ".venv/"
  - "__pycache__/"

max_file_size_kb: 512
max_diff_chars: 20000
iteration_limit: 10
command_timeout_sec: 600
allow_delete: false
safe_mode: true
plugins: []
```

CLI flags override YAML values.

## Security

- **Command whitelist**: Only commands matching `allowed_commands` (prefix match) are executed. An empty whitelist blocks everything.
- **Path confinement**: All file operations are confined to the root directory. Path traversal (`../`) is blocked.
- **Blocked paths**: Directories like `.git/`, `node_modules/`, etc. are off-limits by default.
- **Safe mode** (default: on): Blocks writes to binary files and build artifact directories.
- **Delete protection**: File deletion is blocked unless `allow_delete` is explicitly enabled.
- **Size limits**: Files exceeding `max_file_size_kb` and diffs exceeding `max_diff_chars` are blocked/truncated.

## Output Files

- **Report** (`yggdrasil_report.md`): Markdown summary of the run — objective, config, iterations, diffs, and next steps.
- **Audit log** (`yggdrasil_audit.jsonl`): Append-only JSONL file with timestamped events for every action taken.

## Plugins

Yggdrasil supports a plugin architecture for future extension (see [docs/PLUGINS.md](docs/PLUGINS.md)).

Plugins are loaded from `plugins` in `yggdrasil.yaml` and receive hooks at each pipeline stage. Module 2 (Huginn) will use this interface.

## Running Tests

```bash
cd yggdrasil
pip install -e ".[dev]"
pytest
```

## Project Structure

```
yggdrasil/
├── src/yggdrasil/
│   ├── __init__.py
│   ├── cli.py          # Typer CLI (evolve, doctor)
│   ├── config.py       # YAML config loader
│   ├── policies.py     # Security policy engine
│   ├── planner.py      # Heuristic plan generator
│   ├── executor.py     # Main evolve loop orchestrator
│   ├── workspace.py    # Safe filesystem operations
│   ├── diff.py         # Unified diff + hashing
│   ├── runner.py       # Subprocess runner with timeout
│   ├── evaluator.py    # Pass/fail evaluation
│   ├── audit.py        # JSONL audit logger
│   ├── plugins.py      # Plugin interface & manager
│   ├── models.py       # Pydantic data models
│   └── report.py       # Markdown report generator
├── tests/
│   ├── test_paths.py
│   ├── test_policy.py
│   ├── test_runner.py
│   ├── test_audit.py
│   ├── test_end_to_end_miniproject.py
│   └── fixtures/py_miniproject/
├── docs/
│   ├── SPEC.md
│   └── PLUGINS.md
├── pyproject.toml
├── LICENSE
└── README.md
```

## Limitations (MVP)

- No network access by default
- Planner is heuristic and limited (no AI/LLM)
- Focus is on a reliable loop + policies + logging + plugin hooks
- This is Module 1 only; Huginn (Module 2) will add project profiling
