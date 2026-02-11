"""Yggdrasil CLI – powered by Typer."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

import typer
from rich.console import Console
from rich.panel import Panel

from yggdrasil.config import load_config
from yggdrasil.executor import evolve
from yggdrasil.policies import PolicyEngine

app = typer.Typer(
    name="yggdrasil",
    help="Yggdrasil – the backbone engine of the Mímir ecosystem.",
    add_completion=False,
)
console = Console()


# ---------------------------------------------------------------------------
# evolve
# ---------------------------------------------------------------------------

@app.command("evolve")
def evolve_cmd(
    root: str = typer.Option(..., "--root", help="Root path of the target project."),
    objective: str = typer.Option(..., "--objective", help="What Yggdrasil should achieve."),
    validate: list[str] = typer.Option([], "--validate", help="Validation command(s) to run."),
    iterations: int = typer.Option(10, "--iterations", help="Maximum iteration count."),
    config: Optional[str] = typer.Option(None, "--config", help="Path to yggdrasil.yaml."),
    report: Optional[str] = typer.Option(None, "--report", help="Path for the Markdown report."),
    audit: Optional[str] = typer.Option(None, "--audit", help="Path for the JSONL audit log."),
    dry_run: bool = typer.Option(False, "--dry-run", help="Plan only; do not modify files."),
    allow_delete: bool = typer.Option(False, "--allow-delete", help="Allow file deletion."),
    unsafe: bool = typer.Option(False, "--unsafe", help="Disable safe_mode (root confinement stays)."),
    verbose: bool = typer.Option(False, "--verbose", help="Verbose output."),
) -> None:
    """Run the autonomous evolve loop on a project."""
    root_p = Path(root).resolve()

    overrides = {
        "objective": objective,
        "validation_commands": validate,
        "iteration_limit": iterations,
        "dry_run": dry_run,
        "allow_delete": allow_delete,
        "unsafe": unsafe,
        "verbose": verbose,
        "report_path": report or str(root_p / "yggdrasil_report.md"),
        "audit_path": audit or str(root_p / "yggdrasil_audit.jsonl"),
    }

    cfg = load_config(root=str(root_p), config_path=config, cli_overrides=overrides)

    console.print(Panel(f"[bold]Yggdrasil evolve[/bold]\nRoot: {cfg.root_path}\nObjective: {cfg.objective}"))

    run = evolve(cfg)

    if run.status.value == "SUCCESS":
        console.print(f"\n[bold green]SUCCESS[/bold green]: {run.summary}")
    elif run.status.value == "BLOCKED":
        console.print(f"\n[bold yellow]BLOCKED[/bold yellow]: {run.summary}")
    else:
        console.print(f"\n[bold red]FAILED[/bold red]: {run.summary}")

    console.print(f"\nReport: {cfg.report_path}")
    console.print(f"Audit:  {cfg.audit_path}")


# ---------------------------------------------------------------------------
# doctor
# ---------------------------------------------------------------------------

@app.command()
def doctor(
    root: str = typer.Option(..., "--root", help="Root path of the target project."),
    config: Optional[str] = typer.Option(None, "--config", help="Path to yggdrasil.yaml."),
) -> None:
    """Diagnose the target project setup."""
    root_p = Path(root).resolve()
    issues: list[str] = []
    ok: list[str] = []

    # Check root exists & is writable
    if not root_p.exists():
        issues.append(f"Root path does not exist: {root_p}")
    elif not root_p.is_dir():
        issues.append(f"Root path is not a directory: {root_p}")
    else:
        ok.append(f"Root exists and is a directory: {root_p}")
        # Check writable
        try:
            test_file = root_p / ".yggdrasil_doctor_probe"
            test_file.write_text("probe", encoding="utf-8")
            test_file.unlink()
            ok.append("Root is writable.")
        except OSError:
            issues.append("Root is NOT writable.")

    # Load config
    try:
        cfg = load_config(root=str(root_p), config_path=config)
        ok.append("Configuration loaded successfully.")
    except Exception as exc:
        issues.append(f"Failed to load config: {exc}")
        cfg = None

    # Check allowed_commands
    if cfg:
        if not cfg.allowed_commands:
            issues.append("No allowed_commands configured – all commands will be BLOCKED.")
        else:
            ok.append(f"Allowed commands: {cfg.allowed_commands}")

    # Print summary
    console.print(Panel("[bold]Yggdrasil Doctor[/bold]"))
    for item in ok:
        console.print(f"  [green]OK[/green]  {item}")
    for item in issues:
        console.print(f"  [red]ISSUE[/red]  {item}")

    if issues:
        console.print(f"\n[yellow]Found {len(issues)} issue(s).[/yellow]")
        raise typer.Exit(code=1)
    else:
        console.print("\n[green]All checks passed.[/green]")


def main() -> None:
    app()


if __name__ == "__main__":
    main()
