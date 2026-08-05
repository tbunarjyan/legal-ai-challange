"""lps ingest - PDFs to the markdown the rest of the system learns from."""

from __future__ import annotations

from pathlib import Path

import typer
from rich.table import Table

from lps.cli.common import PROVIDER_HELP, announce, build, console
from lps.ingestion import UnreadablePDF, ingest_pdf
from lps.provider import Budget, build_provider
from lps.settings import setting


def ingest(
    paths: list[Path] = typer.Argument(..., help="PDF files, or directories of them."),
    out_dir: Path = typer.Option(
        Path("out/ingested"), "--out-dir", help="Where the transcribed markdown is written."
    ),
    provider: str | None = typer.Option(None, "--provider", "-p", help=PROVIDER_HELP),
    dpi: int | None = typer.Option(
        None, "--dpi",
        help="Render resolution. Defaults to ingestion.dpi in config.yaml, which sits just "
             "above the point where OpenAI stops looking at extra pixels.",
    ),
    use_cache: bool = typer.Option(True, "--cache/--no-cache"),
    show: bool = typer.Option(False, "--show", help="Print the markdown as well as writing it."),
) -> None:
    config, store, cache = build(provider, use_cache)
    announce(config)

    files = _collect(paths)
    if not files:
        raise typer.BadParameter("No PDFs found in the given paths.")

    pages_total = sum(_page_count(path) for path in files)
    plan = (
        f"one {config.model_for('transcriber')} call per page at {dpi or int(setting('ingestion.dpi'))} dpi"
        if build_provider(config).sees_images()
        else f"[yellow]{config.provider} has no vision, so pages come from the text layer[/yellow]"
    )
    console.print(f"[bold]{len(files)} document(s), {pages_total} page(s)[/bold]: {plan}")

    out_dir.mkdir(parents=True, exist_ok=True)
    summary = Table("document", "pages", "read by", "characters", "unreadable", "output")
    budget = Budget(limit=pages_total * 2)

    for path in files:
        try:
            result = ingest_pdf(
                path, build_provider(config), config=config,
                dpi=dpi, budget=budget, cache=cache,
                recorder=store.runs, run_id=f"ingest-{path.stem[:24]}",
            )
        except UnreadablePDF as error:
            console.print(f"[red]skipped[/red] {path.name}: {error}")
            continue

        target = out_dir / f"{path.stem}.md"
        target.write_text(result.markdown)

        by_vision = sum(1 for page in result.pages if page.source == "vision")
        summary.add_row(
            path.name[:38],
            str(len(result.pages)),
            f"{by_vision}/{len(result.pages)} vision" if by_vision else "[yellow]text layer[/yellow]",
            str(len(result.markdown)),
            str(result.unreadable_regions) if result.unreadable_regions else "-",
            str(target),
        )
        for warning in result.warnings:
            console.print(f"   [yellow]{path.name}[/yellow] {warning}")
        if show:
            console.print(f"\n[dim]--- {target} ---[/dim]\n{result.markdown}")

    console.print()
    console.print(summary)
    console.print(f"[dim]{budget.used} model call(s) spent.[/dim]")
    console.print(
        "\nReview the markdown, then learn from it: "
        "[bold]lps learn dps --corpus-dir " + str(out_dir) + "[/bold]"
    )


def _collect(paths: list[Path]) -> list[Path]:
    found: list[Path] = []
    for path in paths:
        if path.is_dir():
            found.extend(sorted(path.glob("*.pdf")))
        elif path.suffix.lower() == ".pdf":
            found.append(path)
    return found


def _page_count(path: Path) -> int:
    """Page count for the cost line printed before anything is spent."""
    try:
        from lps.ingestion.render import open_pdf

        document = open_pdf(path)
        try:
            return document.page_count
        finally:
            document.close()
    except UnreadablePDF:
        return 0
