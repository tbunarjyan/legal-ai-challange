"""lps template - inspect and approve what was learned."""

from __future__ import annotations

import typer
from rich.table import Table

from lps.schemas import FixedSpan, GeneratedSpan, SlotLine
from lps.cli.common import build, console

app = typer.Typer(help="Inspect and approve learned templates.", no_args_is_help=True)


@app.command("list")
def list_templates() -> None:
    _, store, _ = build("fake", False)
    table = Table("template", "type", "version", "status", "created")
    for row in store.templates.list():
        status = row["status"]
        table.add_row(
            row["template_id"],
            row["doc_type"],
            str(row["version"]),
            f"[green]{status}[/green]" if status == "active" else f"[yellow]{status}[/yellow]",
            row["created_at"],
        )
    console.print(table)


@app.command("show")
def show(
    template_id: str = typer.Argument(..., help="Template id, e.g. dps-v1."),
    variables: bool = typer.Option(False, "--variables", help="List the intake and computed variables."),
    content: bool = typer.Option(False, "--content", help="List every block of every section."),
) -> None:
    _, store, _ = build("fake", False)
    template = store.templates.get(template_id)
    if template is None:
        raise typer.BadParameter(f"No template '{template_id}'.")

    console.print(
        f"[bold]{template.template_id}[/bold] v{template.version} ({template.status}), "
        f"learned from {', '.join(template.learned_from)}"
    )

    sections = Table("section", "support", "presence", "blocks", "review?")
    for section in template.sections:
        kinds = ", ".join(
            f"{sum(1 for b in section.content if b.kind == kind)} {kind}"
            for kind in ("fixed", "slot_line", "generated")
            if any(b.kind == kind for b in section.content)
        )
        sections.add_row(
            section.canonical_title,
            str(section.support),
            section.presence,
            kinds,
            "[yellow]yes[/yellow]" if section.needs_review else "",
        )
    console.print(sections)

    invariants = Table("invariant", "check", "severity", "description")
    for invariant in template.invariants:
        invariants.add_row(invariant.id, invariant.check, invariant.severity, invariant.description)
    console.print(invariants)

    if variables:
        table = Table("variable", "type", "role", "examples", "note")
        for name in sorted(template.variables):
            spec = template.variables[name]
            role = "computed" if spec.computed else ("required" if spec.required else "optional")
            note = (
                f"[yellow]kept apart from {spec.split_from}[/yellow]" if spec.split_from else ""
            )
            table.add_row(
                name, spec.type, role, ", ".join(e.value for e in spec.examples[:3]), note
            )
        console.print(table)

    if content:
        for section in template.sections:
            console.print(f"\n[bold]{section.canonical_title}[/bold] ({section.support})")
            for block in section.content:
                console.print(f"  {_describe(block)}")


@app.command("approve")
def approve(
    template_id: str = typer.Argument(..., help="Template id to mark active."),
    by: str = typer.Option(..., "--by", help="Name of the lawyer approving it."),
) -> None:
    _, store, _ = build("fake", False)
    template = store.templates.activate(template_id, by)
    if template is None:
        raise typer.BadParameter(f"No template '{template_id}'.")
    console.print(f"[green]{template_id} is now active[/green], approved by {by}.")


def _describe(block) -> str:
    if isinstance(block, FixedSpan):
        lock = "[red]locked[/red]" if block.protection == "locked" else "preferred"
        return f"[cyan]fixed[/cyan]  {block.support} {lock}  {block.text[:90]}"
    if isinstance(block, SlotLine):
        computed = f" [magenta]computes {block.computes}[/magenta]" if block.computes else ""
        return f"[blue]slot[/blue]   {block.support}{computed}  {block.pattern[:90]}"
    if isinstance(block, GeneratedSpan):
        return f"[yellow]draft[/yellow]  {block.support}  {block.instruction[:90]}"
    return str(block)
