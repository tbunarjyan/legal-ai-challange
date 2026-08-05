"""lps generate - draft a new document from a template and a case facts file."""

from __future__ import annotations

from pathlib import Path

import typer
from rich.table import Table

from lps.pipeline import GenerateResult, generate as run_generate
from lps.cli.common import (
    PROVIDER_HELP,
    announce,
    build,
    console,
    load_facts,
    print_stages,
    print_validation,
    require_template,
)


def generate(
    facts_file: Path = typer.Argument(..., help="YAML case facts, e.g. examples/dps_reinstatement.yaml"),
    template_id: str = typer.Option(None, "--template", "-t", help="Template id. Defaults to the newest active one."),
    out: Path = typer.Option(None, "--out", "-o", help="Write the document here as well as printing a summary."),
    provider: str | None = typer.Option(None, "--provider", "-p", help=PROVIDER_HELP),
    use_cache: bool = typer.Option(True, "--cache/--no-cache", help="Read and write the model-call cache."),
    include: list[str] = typer.Option(
        [], "--include", help="Element id of an optional clause to switch on. Repeatable."
    ),
    show: bool = typer.Option(False, "--show", help="Print the generated document."),
    stages: bool = typer.Option(False, "--stages", help="Print the stage timeline."),
) -> None:
    config, store, cache = build(provider, use_cache)
    announce(config)
    facts = load_facts(facts_file)
    facts.include_optional = sorted(set(facts.include_optional) | set(include))
    template = require_template(store, facts.doc_type, template_id)

    console.print(
        f"\n[bold]{template.template_id}[/bold]: drafting {len(template.generated_spans())} span(s) "
        f"from {len(facts.values)} intake value(s)"
    )
    result = run_generate(template, facts, config=config, store=store, cache=cache)
    _report(result)
    print_validation(result.validation)

    if stages:
        print_stages(store.runs.stages(result.run_id))

    if out:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(result.rendered.text)
        console.print(f"Written to [bold]{out}[/bold]")

    if show:
        console.print(result.rendered.text)

    raise typer.Exit(code=1 if result.validation.blockers() else 0)


def _report(result: GenerateResult) -> None:
    table = Table("measure", "value", show_header=False)
    table.add_row("document", result.document_id)
    table.add_row("run", result.run_id)
    table.add_row("spans drafted", str(len(result.drafts)))
    table.add_row("spans redrafted", ", ".join(result.redrafted) or "none")
    table.add_row("computed values", ", ".join(f"{k}={v}" for k, v in result.rendered.computed.items()) or "none")
    table.add_row("critic findings", str(len(result.critique.findings)))
    table.add_row("incomplete sections", ", ".join(result.rendered.degraded) or "none")
    table.add_row("model calls", str(result.calls_used))
    console.print(table)

    if result.escalation_reasons:
        console.print("[yellow]Escalated to the lawyer:[/yellow]")
        for reason in result.escalation_reasons:
            console.print(f"  - {reason}")
    else:
        console.print("[green]No blockers.[/green] Still awaiting the mandatory lawyer review.")
