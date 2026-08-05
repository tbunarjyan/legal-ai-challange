"""Shared plumbing for the commands: config, store, fact files, printing."""

from __future__ import annotations

from pathlib import Path

import typer
import yaml
from rich.console import Console
from rich.table import Table

from lps.config import DOC_TYPE_LABELS, DOC_TYPES, OFFLINE_PROVIDER, PROVIDERS, Config, load_config
from lps.pipeline import default_cache
from lps.provider import Cache
from lps.schemas import CaseFacts, Template, ValidationReport
from lps.storage import NullCache, Store

console = Console()

PROVIDER_HELP = (
    f"Model backend: {', '.join(PROVIDERS)}. "
    "Defaults to provider.active in config.yaml, which resolves 'auto' to the first backend with a key set."
)


def build(provider: str | None, use_cache: bool) -> tuple[Config, Store, Cache]:
    config = load_config(provider=provider)
    store = Store(config.db_path)
    cache = default_cache(config) if use_cache else NullCache()
    return config, store, cache


def announce(config: Config) -> None:
    """Say which backend is about to be used, before anything is spent on it."""
    models = ", ".join(sorted(set(config.backend.models.values())))
    if config.provider == OFFLINE_PROVIDER:
        console.print(f"[dim]Backend: {config.provider} (offline, deterministic, free)[/dim]")
    else:
        console.print(f"[yellow]Backend: {config.provider}[/yellow] [dim]({models}) - live calls, billed[/dim]")


def resolve_doc_types(doc_type: str) -> list[str]:
    if doc_type == "all":
        return list(DOC_TYPES)
    if doc_type not in DOC_TYPES:
        raise typer.BadParameter(f"Unknown document type '{doc_type}'. Choose from: {', '.join(DOC_TYPES)}, all.")
    return [doc_type]


def label(doc_type: str) -> str:
    return DOC_TYPE_LABELS.get(doc_type, doc_type)


def load_facts(path: Path) -> CaseFacts:
    """Read a case facts file. YAML, with `doc_type`, `values` and `narrative`."""
    if not path.exists():
        raise typer.BadParameter(f"No such facts file: {path}")
    payload = yaml.safe_load(path.read_text()) or {}
    if "doc_type" not in payload:
        raise typer.BadParameter(f"{path} has no 'doc_type' key.")
    return CaseFacts(
        doc_type=str(payload["doc_type"]),
        values={key: str(value) for key, value in (payload.get("values") or {}).items()},
        narrative={key: str(value) for key, value in (payload.get("narrative") or {}).items()},
        include_optional=[str(item) for item in (payload.get("include_optional") or [])],
    )


def require_template(store: Store, doc_type: str, template_id: str | None) -> Template:
    """The named template, else the newest active one, else the newest draft."""
    if template_id:
        template = store.templates.get(template_id)
        if template is None:
            raise typer.BadParameter(f"No template '{template_id}' in {store.db_path}.")
        return template

    template = store.templates.latest(doc_type, status="active") or store.templates.latest(doc_type)
    if template is None:
        raise typer.BadParameter(f"No template for '{doc_type}' yet. Run: lps learn {doc_type}")
    if template.status != "active":
        console.print(
            f"[yellow]Using draft template {template.template_id}: no approved version exists yet.[/yellow]"
        )
    return template


def print_validation(validation: ValidationReport) -> None:
    table = Table("check", "result", "detail", title="Deterministic checks", title_justify="left")
    for result in validation.results:
        mark = "[green]pass[/green]" if result.passed else (
            "[red]BLOCKER[/red]" if result.severity == "blocker" else "[yellow]warning[/yellow]"
        )
        table.add_row(result.check, mark, result.message)
    console.print(table)


def print_stages(rows) -> None:
    table = Table("#", "stage", "status", "detail", title="Stage timeline", title_justify="left")
    for row in rows:
        colour = {"done": "green", "degraded": "yellow", "failed": "red", "skipped": "dim"}.get(row["status"], "")
        status = f"[{colour}]{row['status']}[/{colour}]" if colour else row["status"]
        table.add_row(str(row["position"]), row["stage"], status, row["detail"])
    console.print(table)
