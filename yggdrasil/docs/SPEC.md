# Yggdrasil — Module 1 Specification

## Vision

Yggdrasil is the "brainstem" of the Mímir ecosystem: a local motor that executes an autonomous cycle within a target repository:

**Plan → Apply changes → Run validations → Evaluate → Iterate**

…until validations pass, or the system blocks/fails due to limits or policies.

## Scope

- This is Module 1 only. It does **not** implement Huginn (Module 2) or any future modules.
- Offline by default — no network access.
- Operates exclusively within a designated root directory.
- Executes only whitelisted commands.
- Produces detailed JSONL audit logs and a Markdown report for every run.
- Provides a plugin/hook architecture so that Huginn can plug in later.

## Architecture

```
┌─────────────────────────────────────────────────┐
│                     CLI (Typer)                  │
│              evolve  |  doctor                   │
├─────────────────────────────────────────────────┤
│                   Executor                       │
│  (orchestrates the plan→apply→validate loop)     │
├──────┬──────┬──────┬──────┬──────┬──────────────┤
│Planner│Work- │Runner│Eval- │Audit │   Plugin     │
│       │space │      │uator │Logger│   Manager    │
├──────┴──────┴──────┴──────┴──────┴──────────────┤
│                  Policy Engine                   │
│   PathPolicy | CommandPolicy | SizePolicy        │
│   DeletePolicy | SafeModePolicy                  │
├─────────────────────────────────────────────────┤
│               Config (YAML + CLI)                │
├─────────────────────────────────────────────────┤
│             Pydantic Models (contracts)           │
└─────────────────────────────────────────────────┘
```

## Data Models

All models use Pydantic v2.

### Run
- `run_id` (UUID)
- `started_at` / `ended_at` (ISO 8601)
- `root_path`, `objective`, `constraints`, `validation_commands`
- `iteration_limit`, `status` (SUCCESS | FAILED | BLOCKED), `summary`
- `iterations` (list of Iteration)

### Iteration
- `iteration_index`, `plan`, `changes`, `commands_executed`
- `result` (PASS | FAIL | BLOCKED)
- `failure_analysis`, `next_action_reason`

### Plan / PlanStep
- Steps with `type` (CREATE_FILE, MODIFY_FILE, APPEND_TEXT, REPLACE_TEXT, ADD_TEST, UPDATE_DEPENDENCY)
- `target`, `description`, `payload`

### FileChange
- `path`, `action` (CREATE | MODIFY | DELETE)
- `before_hash`, `after_hash`, `diff_unified`

### CommandResult
- `command`, `exit_code`, `stdout`, `stderr`, `duration_ms`

## Configuration

Read from `yggdrasil.yaml` or `.yggdrasil.yaml` in the project root, merged with CLI flags (CLI wins).

Key fields: `allowed_commands`, `blocked_paths`, `max_file_size_kb`, `max_diff_chars`, `iteration_limit`, `command_timeout_sec`, `allow_delete`, `safe_mode`, `plugins`.

## Pipeline

0. Load effective config (defaults + YAML + CLI)
1. Validate sandbox (root exists, is a directory, no traversal)
2. Initialize audit (RUN_STARTED, CONFIG_LOADED)
3. Ensure `<root>/.mimir/` directory
4. Pre-snapshot of workspace
5. Iteration loop:
   - a) PLAN (planner produces Plan)
   - b) APPLY (workspace writes files or simulates in dry-run)
   - c) VALIDATE (runner executes whitelisted commands)
   - d) EVALUATE (check exit codes; generate failure analysis)
   - e) If PASS → SUCCESS; if FAIL → next iteration; if BLOCKED → stop
6. Generate Markdown report (always)
7. Finalize audit (RUN_FINISHED)

## Planner Strategies

**Strategy A — Patch-by-Instruction** (no prior failure):
Parses the objective for keywords (create file, add function, etc.) and produces corresponding steps.

**Strategy B — Fix-by-Log** (prior failure):
Analyses failure output for common patterns (ImportError, SyntaxError, AssertionError) and produces targeted fix steps.

## Security Policies

1. **PathPolicy** — Blocks access outside root and to blocked paths
2. **CommandPolicy** — Blocks commands not in the whitelist (prefix match)
3. **SizePolicy** — Blocks files larger than limit; truncates oversized diffs
4. **DeletePolicy** — Blocks deletion unless explicitly enabled
5. **SafeModePolicy** — Blocks binary files and build artifact writes in safe mode

## Audit Events

JSONL format, one event per line:
`RUN_STARTED`, `CONFIG_LOADED`, `ITERATION_STARTED`, `PLAN_CREATED`, `FILE_CHANGED`, `COMMAND_STARTED`, `COMMAND_FINISHED`, `ITERATION_RESULT`, `RUN_FINISHED`

Each line: `{timestamp, run_id, event_type, payload}`.

## Report

Markdown file with sections: Objective, Config, Result, Iterations (plan, changes, commands, failures), Diffs, Next Steps.

## Design Decisions

1. **Heuristic planner, not AI-driven**: The MVP planner uses regex and pattern matching, not an LLM. This keeps the module offline, deterministic, and testable. Huginn (Module 2) will add smarter profiling.
2. **Prefix-based command matching**: `allowed_commands: ["pytest"]` permits `pytest -q`, `pytest tests/`, etc. This is simple and practical.
3. **UTF-8 binary detection**: Files that fail `content.decode("utf-8")` are considered binary. Simple but sufficient for the MVP.
4. **Plugin failures are warnings**: A failing plugin does not crash the run; it logs a warning and continues.
5. **`.mimir/` convention**: Created at run start for future module data. Huginn will write `huginn_profile.json` there.
