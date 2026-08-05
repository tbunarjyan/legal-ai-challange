"""The lps command line.

One command per pipeline stage, plus the inspection commands that make a run
auditable after the fact.
"""

from __future__ import annotations

import logging

import typer

from lps.cli.commands import runs, review, templates
from lps.cli.commands.calibrate import calibrate
from lps.cli.commands.demo import demo
from lps.cli.commands.evaluate import evaluate
from lps.cli.commands.generate import generate
from lps.cli.commands.ingest import ingest
from lps.cli.commands.learn import learn
from lps.cli.commands.providers import providers
from lps.observability import setup_logging

app = typer.Typer(
    help="Legal document pattern learning system: learn templates from filings, draft new ones.",
    no_args_is_help=True,
    add_completion=False,
)


@app.callback()
def main(
    verbose: bool = typer.Option(
        False, "--verbose", "-v", help="Narrate every stage and model call as it happens."
    ),
) -> None:
    # The commands report themselves in their own voice, so the log stays quiet
    # unless asked for - but a warning or a failed stage is always worth seeing.
    setup_logging(logging.INFO if verbose else logging.WARNING)

app.command("ingest", help="Transcribe PDFs into markdown with a vision model.")(ingest)
app.command("learn", help="Induce a template from past filings of one type.")(learn)
app.command("generate", help="Draft a new document from a template and a case facts file.")(generate)
app.command("demo", help="Learn, approve and generate both document types in one run.")(demo)
app.command("eval", help="Score the templates on held-out filings and attack the checks.")(evaluate)
app.command("calibrate", help="Sweep the variant-merging threshold and show what each value costs.")(calibrate)
app.command("providers", help="Show the configured model backends and whether they can run.")(providers)
app.add_typer(templates.app, name="template")
app.add_typer(runs.app, name="run")
app.add_typer(review.app, name="review")
