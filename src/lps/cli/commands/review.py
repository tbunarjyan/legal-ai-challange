"""lps review - feed a lawyer's edited document back into the system."""

from __future__ import annotations

from pathlib import Path

import typer
from rich.table import Table

from lps.feedback import PROMOTION_THRESHOLD, attribute_edits, promote_amendments, record_feedback
from lps.cli.common import build, console

app = typer.Typer(help="Record lawyer edits and promote repeated ones.", no_args_is_help=True)


@app.command("apply")
def apply(
    document_id: str = typer.Argument(..., help="Document id from a generate run."),
    final_file: Path = typer.Argument(..., help="The document as the lawyer filed it."),
    promote: bool = typer.Option(
        False, "--promote", help=f"Promote amendments at support >= {PROMOTION_THRESHOLD} into a new version."
    ),
) -> None:
    _, store, _ = build("fake", False)
    row = store.documents.get(document_id)
    if row is None:
        raise typer.BadParameter(f"No document '{document_id}'.")
    if not final_file.exists():
        raise typer.BadParameter(f"No such file: {final_file}")

    rendered = store.documents.rendered(document_id)
    template = store.templates.get(row["template_id"])
    if rendered is None or template is None:
        raise typer.BadParameter(f"Document '{document_id}' is missing its rendered form or template.")

    final_text = final_file.read_text()
    attributions = attribute_edits(rendered, final_text)
    store.documents.save_final_text(document_id, final_text)

    table = Table("kind", "element", "before", "after")
    for attribution in attributions:
        table.add_row(
            attribution.kind,
            attribution.element_id or "-",
            attribution.before[:60],
            attribution.after[:60],
        )
    console.print(table)

    amendments = record_feedback(store, template, attributions)
    console.print(
        f"{len(attributions)} edit(s) attributed, {len(amendments)} amendment(s) recorded against "
        f"{template.template_id}. Slot edits are intake corrections; generated-span edits become style exemplars."
    )
    for amendment in amendments:
        console.print(f"  {amendment.element_id}: support now {amendment.support}")

    if promote:
        new_version = promote_amendments(store, template)
        if new_version is None:
            console.print(
                f"[yellow]Nothing promoted[/yellow]: no amendment has reached support {PROMOTION_THRESHOLD}."
            )
        else:
            console.print(
                f"[green]{new_version.template_id} created as a draft[/green] from {template.template_id}. "
                "A human must approve it before it is used."
            )


@app.command("amendments")
def amendments(template_id: str = typer.Option(None, "--template", "-t")) -> None:
    _, store, _ = build("fake", False)
    table = Table("amendment", "template", "element", "support", "status", "after")
    for row in store.feedback.list_amendments(template_id):
        table.add_row(
            row["amendment_id"],
            row["template_id"],
            row["element_id"],
            str(row["support"]),
            row["status"],
            row["after"][:60],
        )
    console.print(table)
