"""lps demo - the whole pipeline end to end, offline, in one command."""

from __future__ import annotations

from pathlib import Path

import typer
from rich.table import Table

from lps.config import DOC_TYPES
from lps.parsing import load_doc_type
from lps.pipeline import generate as run_generate, learn as run_learn
from lps.cli.common import PROVIDER_HELP, announce, build, console, label, load_facts

EXAMPLE_FACTS = {
    "dps": "examples/dps_neumann.yaml",
    "cfd": "examples/cfd_nordwerft.yaml",
}


def demo(
    provider: str | None = typer.Option(None, "--provider", "-p", help=PROVIDER_HELP),
    use_cache: bool = typer.Option(True, "--cache/--no-cache"),
    out_dir: Path = typer.Option(Path("out"), "--out-dir", help="Where the generated documents are written."),
    reset: bool = typer.Option(False, "--reset", help="Delete the database first, for a clean run."),
) -> None:
    config, store, cache = build(provider, use_cache)

    if reset:
        store.close()
        for suffix in ("", "-wal", "-shm"):
            Path(str(config.db_path) + suffix).unlink(missing_ok=True)
        config, store, cache = build(provider, use_cache)
        console.print("[dim]Database reset.[/dim]")

    announce(config)

    summary = Table("document type", "template", "coverage", "intake fields", "blockers", "warnings", "calls")

    for code in DOC_TYPES:
        docs = load_doc_type(config.corpus_dir, code)
        console.print(f"\n[bold]1. Learn[/bold] {label(code)} from {len(docs)} filings")
        learned = run_learn(docs, config=config, store=store, cache=cache)
        template = learned.template
        console.print(
            f"   {template.template_id}: {len(template.sections)} sections, "
            f"{len(template.locked_spans())} locked spans, "
            f"{len(template.generated_spans())} drafted spans, "
            f"coverage {learned.qa.mean_coverage:.0%}, {len(learned.qa.corrections())} QA correction(s)"
        )

        console.print("[bold]2. Approve[/bold] (a human step, automated here for the demo)")
        store.templates.activate(template.template_id, "demo")
        template = store.templates.get(template.template_id)

        facts_path = config.root / EXAMPLE_FACTS[code]
        facts = load_facts(facts_path)
        console.print(f"[bold]3. Generate[/bold] from {facts_path.name}")
        generated = run_generate(template, facts, config=config, store=store, cache=cache)

        out_dir.mkdir(parents=True, exist_ok=True)
        target = out_dir / f"{code}_generated.md"
        target.write_text(generated.rendered.text)

        console.print(
            f"   {generated.document_id}: {len(generated.drafts)} span(s) drafted, "
            f"{len(generated.validation.blockers())} blocker(s), "
            f"{len(generated.validation.warnings())} warning(s) -> {target}"
        )
        for reason in generated.escalation_reasons:
            console.print(f"   [yellow]escalated[/yellow] {reason}")

        summary.add_row(
            label(code),
            template.template_id,
            f"{learned.qa.mean_coverage:.0%}",
            str(len(template.required_variables())),
            str(len(generated.validation.blockers())),
            str(len(generated.validation.warnings())),
            str(learned.calls_used + generated.calls_used),
        )

    console.print()
    console.print(summary)
    console.print(
        "\nNext: [bold]lps template show dps-v1 --variables[/bold], [bold]lps run list[/bold], "
        "or [bold]make start[/bold] for the app"
    )
