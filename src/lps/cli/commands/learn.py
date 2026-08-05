"""lps learn - induce a template from the sample documents of a type."""

from __future__ import annotations

from pathlib import Path

import typer
from rich.table import Table

from lps.parsing import load_doc_type, load_flat
from lps.pipeline import LearnResult, learn as run_learn
from lps.cli.common import PROVIDER_HELP, announce, build, console, label, print_stages, resolve_doc_types


def learn(
    doc_type: str = typer.Argument("all", help="dps, cfd or all."),
    provider: str | None = typer.Option(None, "--provider", "-p", help=PROVIDER_HELP),
    corpus_dir: Path | None = typer.Option(
        None, "--corpus-dir",
        help="A flat directory of markdown filings, all of the given type - what `lps ingest` "
             "writes. Defaults to the sample corpus in config.yaml.",
    ),
    use_cache: bool = typer.Option(True, "--cache/--no-cache", help="Read and write the model-call cache."),
    approve: bool = typer.Option(False, "--approve", help="Mark the learned template active. Normally a human does this."),
    approved_by: str = typer.Option("cli", "--by", help="Who approved it, recorded on the template."),
    stages: bool = typer.Option(False, "--stages", help="Print the stage timeline."),
) -> None:
    config, store, cache = build(provider, use_cache)
    announce(config)

    if corpus_dir and doc_type == "all":
        raise typer.BadParameter("--corpus-dir needs one document type, not 'all': its files carry no type.")

    for code in resolve_doc_types(doc_type):
        docs = load_flat(corpus_dir, code) if corpus_dir else load_doc_type(config.corpus_dir, code)
        console.print(f"\n[bold]{label(code)}[/bold]: learning from {len(docs)} document(s)")
        result = run_learn(docs, config=config, store=store, cache=cache)
        _report(result)

        if approve:
            store.templates.activate(result.template.template_id, approved_by)
            console.print(f"[green]{result.template.template_id} marked active[/green] (approved by {approved_by})")

        if stages:
            print_stages(store.runs.stages(result.run_id))


def _report(result: LearnResult) -> None:
    template = result.template
    slots = sum(1 for _, block in template.blocks() if block.kind == "slot_line")
    fixed = sum(1 for _, block in template.blocks() if block.kind == "fixed")

    table = Table("measure", "value", show_header=False)
    table.add_row("template", template.template_id)
    table.add_row("learned from", ", ".join(template.learned_from))
    table.add_row("sections", str(len(template.sections)))
    table.add_row("fixed spans", f"{fixed} ({len(template.locked_spans())} locked)")
    table.add_row("slot lines", str(slots))
    table.add_row("generated spans", str(len(template.generated_spans())))
    table.add_row("intake variables", str(len(template.required_variables())))
    table.add_row("computed variables", ", ".join(template.computed_variables()) or "none")
    table.add_row("invariants", ", ".join(invariant.id for invariant in template.invariants))
    table.add_row("mean source coverage", f"{result.qa.mean_coverage:.0%}")
    table.add_row("QA corrections", str(len(result.qa.corrections())))
    table.add_row("QA warnings", str(len(result.qa.warnings())))
    table.add_row("model calls", str(result.calls_used))
    if result.dropped_docs:
        table.add_row("dropped documents", ", ".join(result.dropped_docs))
    console.print(table)

    for issue in result.qa.corrections() + result.qa.warnings():
        colour = "yellow" if issue.level == "warning" else "cyan"
        console.print(f"  [{colour}]{issue.level}[/{colour}] {issue.element_id}: {issue.message}")
