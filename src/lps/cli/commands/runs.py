"""lps run - the stage timeline and model-call trace of a run."""

from __future__ import annotations

import typer
from rich.table import Table

from lps.cli.common import build, console, print_stages

app = typer.Typer(help="Inspect pipeline runs.", no_args_is_help=True)


@app.command("list")
def list_runs(limit: int = typer.Option(20, "--limit", "-n")) -> None:
    _, store, _ = build("fake", False)
    table = Table("run", "kind", "type", "status", "calls", "summary")
    for row in store.runs.list(limit):
        status = row["status"]
        colour = {"succeeded": "green", "needs_review": "yellow", "failed": "red"}.get(status, "")
        table.add_row(
            row["run_id"],
            row["kind"],
            row["doc_type"],
            f"[{colour}]{status}[/{colour}]" if colour else status,
            str(row["calls_used"]),
            row["summary"],
        )
    console.print(table)


@app.command("show")
def show(run_id: str = typer.Argument(..., help="Run id, e.g. learn-dps-1a2b3c4d.")) -> None:
    _, store, _ = build("fake", False)
    run = store.runs.get(run_id)
    if run is None:
        raise typer.BadParameter(f"No run '{run_id}'.")

    console.print(
        f"[bold]{run_id}[/bold] {run['kind']} on {run['doc_type']}: {run['status']}, "
        f"{run['calls_used']} model call(s)\n{run['summary']}"
    )
    print_stages(store.runs.stages(run_id))

    calls = Table("role", "model", "prompt", "cache", "attempts", "ms", "ok", "error")
    for row in store.runs.calls(run_id):
        calls.add_row(
            row["role"],
            row["model"],
            row["prompt_version"],
            "hit" if row["cache_hit"] else "miss",
            str(row["attempts"]),
            str(row["latency_ms"]),
            "[green]yes[/green]" if row["ok"] else "[red]no[/red]",
            (row["error"] or "")[:60],
        )
    console.print(calls)
