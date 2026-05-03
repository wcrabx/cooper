from typing import Annotated

import typer
from rich.table import Table

from cooper.config import CooperPaths, get_cooper_root
from cooper.plumbing import get_log
from cooper.resolver import CooperError, resolve
from cooper.ui import console


def log(
    address: Annotated[str, typer.Argument(help="Persona address in form app/persona")],
) -> None:
    """Show config commit history for a persona.

    Lists all configuration changes (commits) for the given persona,
    showing when each config was changed and by whom.

    Example: cooper log myapp/prod
    """
    try:
        root = get_cooper_root()
        paths = CooperPaths(root)

        app, persona = resolve(address, root)
        repo = paths.config_git(app)

        entries = get_log(repo, persona)
        if not entries:
            console.print(f"[dim]→[/dim] no config history for {persona}")
            return

        table = Table(title=f"Config log: {app}/{persona}")
        table.add_column("Hash", style="cyan")
        table.add_column("Date")
        table.add_column("Message")

        for entry in entries:
            table.add_row(entry["hash"][:8], entry["date"], entry["message"])

        console.print(table)

    except CooperError as e:
        console.print(f"[red]✗[/red] {e}")
        raise typer.Exit(1)
