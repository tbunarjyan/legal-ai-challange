"""lps eval - leave-one-out reconstruction and the seeded corruption suite."""

from __future__ import annotations

import json
from pathlib import Path

import typer
from rich.table import Table

from lps.evaluation import DocTypeReport, EvalReport, evaluate_doc_type
from lps.cli.common import PROVIDER_HELP, announce, build, console, label, load_facts, resolve_doc_types

# The example case files double as the corruption suite's clean input.
EXAMPLE_FACTS = {
    "dps": "examples/dps_neumann.yaml",
    "cfd": "examples/cfd_nordwerft.yaml",
}


def evaluate(
    doc_type: str = typer.Argument("all", help="dps, cfd or all."),
    provider: str | None = typer.Option(None, "--provider", "-p", help=PROVIDER_HELP),
    use_cache: bool = typer.Option(True, "--cache/--no-cache", help="Read and write the model-call cache."),
    out: Path = typer.Option(Path("eval/results"), "--out", help="Where the JSON report is written."),
    details: bool = typer.Option(False, "--details", help="Print the per-document rows."),
) -> None:
    config, store, cache = build(provider, use_cache)
    announce(config)
    store.close()  # evaluation learns into a throwaway database of its own

    report = EvalReport()
    for code in resolve_doc_types(doc_type):
        facts_path = config.root / EXAMPLE_FACTS[code]
        facts = load_facts(facts_path) if facts_path.exists() else None
        console.print(f"\n[bold]{label(code)}[/bold]: leave-one-out + corruption suite")
        result = evaluate_doc_type(code, facts, config=config, cache=cache)
        report.reports.append(result)
        _print(result, details)

    out.mkdir(parents=True, exist_ok=True)
    target = out / "eval.json"
    target.write_text(json.dumps(report.as_dict(), indent=2) + "\n")
    console.print(f"\nFull report written to [bold]{target}[/bold]")

    missed = [item for result in report.reports for item in result.missed]
    raise typer.Exit(code=1 if missed else 0)


def _print(result: DocTypeReport, details: bool) -> None:
    summary = Table("measure", "value", show_header=False)
    summary.add_row("template", result.template_id)
    summary.add_row("in-sample coverage", f"{result.in_sample_coverage:.0%}")
    summary.add_row("held-out line recall", f"{result.mean('line_recall'):.0%}")
    summary.add_row("held-out slot recall", f"{result.mean('slot_recall'):.0%}")
    summary.add_row("intake sufficiency", f"{result.mean('intake_sufficiency'):.0%}")
    summary.add_row("value type conformance", f"{result.mean('type_conformance'):.0%}")
    summary.add_row("citation recall", f"{result.mean('citation_recall'):.0%}")
    summary.add_row("corruptions detected", f"{result.detection_rate:.0%} of {len(result.corruptions)}")
    console.print(summary)

    for note in result.skipped:
        console.print(f"[yellow]skipped[/yellow] {note}")

    for note in result.notes:
        console.print(f"[cyan]note[/cyan] {note}")

    if result.missed:
        console.print("[red]Undetected corruptions:[/red]")
        for item in result.missed:
            console.print(f"  {item.name}: expected {item.expected_check}, got {item.message}")

    if not details:
        return

    holdouts = Table("held out", "line recall", "slot recall", "intake", "types", "citations", "unfilled")
    for row in result.holdouts:
        holdouts.add_row(
            row.doc_id,
            f"{row.line_recall:.0%}",
            f"{row.slot_recall:.0%}",
            f"{row.intake_sufficiency:.0%}",
            f"{row.type_conformance:.0%}",
            f"{row.citation_recall:.0%}",
            ", ".join(row.unfilled) or "-",
        )
    console.print(holdouts)

    corruptions = Table("corruption", "expected check", "caught", "detail")
    for item in result.corruptions:
        corruptions.add_row(
            item.name,
            item.expected_check,
            "[green]yes[/green]" if item.detected else "[red]NO[/red]",
            item.message[:70],
        )
    console.print(corruptions)
