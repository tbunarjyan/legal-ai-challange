"""lps providers - which model backends are configured, and which could run now."""

from __future__ import annotations

import typer
from rich.table import Table

from lps.cli.common import console
from lps.provider.catalog import survey

STATE_COLOUR = {
    "verified": "green",
    "offline": "green",
    "has key": "cyan",
    "no model list": "yellow",
    "stale model": "yellow",
    "unreachable": "red",
    "no key": "dim",
}


def providers(
    check: bool = typer.Option(
        False, "--check", help="Ask each backend with a key for its model list, and flag stale model IDs."
    ),
) -> None:
    statuses = survey(check=check)

    table = Table("backend", "state", "api key", "models per role", title="Configured backends", title_justify="left")
    for status in statuses:
        backend = status.backend
        colour = STATE_COLOUR.get(status.state, "")
        roles = "\n".join(f"{role}: {model}" for role, model in backend.models.items())
        table.add_row(
            f"[bold]{status.name}[/bold] (active)" if status.active else status.name,
            f"[{colour}]{status.state}[/{colour}]" if colour else status.state,
            backend.api_key_env or "not needed",
            roles,
        )
    console.print(table)

    for status in statuses:
        if status.error:
            console.print(f"[red]{status.name}[/red]: {status.error}")
        elif status.state == "no model list":
            console.print(
                f"[yellow]{status.name}[/yellow]: the key works but the backend did not return a model "
                "list, so the configured IDs are unverified."
            )
        elif status.state == "verified":
            console.print(f"[green]{status.name}[/green]: {len(status.available)} models available to this key.")
        for model in status.unknown_models:
            console.print(
                f"[yellow]{status.name}[/yellow]: '{model}' is not in this key's model list. "
                f"Available: {', '.join(status.available[:12])}"
            )

    if not check:
        console.print("[dim]Run with --check to verify the model IDs against each backend.[/dim]")
