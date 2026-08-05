"""lps calibrate - sweep the variant threshold and print what each value costs.

The command measures; it does not write anything back. It prints the table, names the
value its rule prefers, and leaves editing `induction.variant_similarity` to a human
who has looked at the rows. See lps.evaluation.calibration for why the rule is what
it is, and docs/evaluation.md for the sweep this repository was configured from.
"""

from __future__ import annotations

import json
from pathlib import Path

import typer
from rich.table import Table

from lps.cli.commands.evaluate import EXAMPLE_FACTS
from lps.cli.common import PROVIDER_HELP, announce, build, console, load_facts, resolve_doc_types
from lps.evaluation import DEFAULT_STEPS, Sweep, sweep
from lps.induction import VARIANT_SIMILARITY
from lps.schemas import CaseFacts


def calibrate(
    doc_type: str = typer.Argument("all", help="dps, cfd or all."),
    provider: str | None = typer.Option(None, "--provider", "-p", help=PROVIDER_HELP),
    use_cache: bool = typer.Option(True, "--cache/--no-cache", help="Read and write the model-call cache."),
    steps: str = typer.Option(
        "",
        "--steps",
        help="Comma-separated thresholds to try. Defaults to the standard sweep. Cosine never exceeds 1, so a step above it is the merge-nothing baseline.",
    ),
    out: Path = typer.Option(Path("eval/results"), "--out", help="Where the JSON sweep is written."),
) -> None:
    config, store, cache = build(provider, use_cache)
    announce(config)
    store.close()  # each step learns into a throwaway database of its own

    doc_types = resolve_doc_types(doc_type)
    facts: dict[str, CaseFacts] = {}
    for code in doc_types:
        path = config.root / EXAMPLE_FACTS[code]
        if path.exists():
            facts[code] = load_facts(path)
        else:
            console.print(f"[yellow]No example facts for {code}: writing goes unmeasured.[/yellow]")

    values = _steps(steps)
    console.print(
        f"Sweeping {len(values)} thresholds over {len(doc_types)} document type(s):"
        " leave-one-out and one generated case each."
    )
    result = sweep(doc_types, config=config, facts=facts, cache=cache, steps=values)

    _print(result)
    out.mkdir(parents=True, exist_ok=True)
    target = out / "calibration.json"
    target.write_text(json.dumps(result.as_dict(), indent=2) + "\n")
    console.print(f"\nFull sweep written to [bold]{target}[/bold]")


def _steps(raw: str) -> tuple[float, ...]:
    # The standard sweep is a coarse grid, so on its own it can miss the value
    # actually in force and leave the table unable to speak to it.
    if not raw.strip():
        return tuple(sorted(set(DEFAULT_STEPS) | {VARIANT_SIMILARITY}))
    try:
        values = tuple(sorted({float(part) for part in raw.split(",") if part.strip()}))
    except ValueError as error:
        raise typer.BadParameter(f"--steps wants numbers separated by commas: {error}") from error
    if not values:
        raise typer.BadParameter("--steps was empty.")
    return values


def _print(result: Sweep) -> None:
    """One row per threshold per document type, so the columns can be read down."""
    best = result.best()
    table = Table(
        "at",
        "type",
        "lines",
        "slots",
        "elems",
        "merged",
        "req",
        "invar",
        "clash",
        "fails",
        title="Variant threshold sweep",
        title_justify="left",
    )
    for threshold in result.thresholds():
        points = result.at(threshold)
        for position, point in enumerate(points):
            mark = f"{threshold:g}" if not position else ""
            if not position and threshold == best:
                mark = f"[bold green]{mark}[/bold green]"
            table.add_row(
                mark,
                point.doc_type,
                f"{point.line_recall:.0%}",
                f"{point.slot_recall:.0%}",
                str(point.elements),
                str(point.variants),
                str(point.required),
                str(point.invariants),
                _count(len(point.collisions)),
                _count(len(point.defects)),
                end_section=position == len(points) - 1,
            )
    console.print(table)
    console.print(
        "[dim]lines/slots: held-out recall. elems: slot lines in the template."
        " merged: alternate phrasings folded in. req: elements written unasked."
        " invar: invariants the template still claims. clash: held-out lines that hit"
        " a merged element another line already hit. fails: checks the generated"
        " example case did not pass.[/dim]"
    )

    if best is None:
        console.print("[yellow]Nothing was measured.[/yellow]")
        return

    console.print(
        "\nFewest fails, then fewest clashes, then best line recall, then least merging:"
        f" [bold]{best:g}[/bold]"
    )
    if not result.safe_at(best):
        console.print(
            f"[yellow]It is the least bad, not clean: {result.defects_at(best)} fail(s) and"
            f" {result.collisions_at(best)} clash(es) remain. Read the rows before trusting it.[/yellow]"
        )
    if best != VARIANT_SIMILARITY:
        console.print(
            f"[yellow]config.yaml has induction.variant_similarity = {VARIANT_SIMILARITY:g}.[/yellow]"
            " Change it by hand if these rows justify it."
        )


def _count(total: int) -> str:
    return "[green]0[/green]" if not total else f"[red]{total}[/red]"
