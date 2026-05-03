from typing import Annotated

import typer
from rich.table import Table

from cooper.config import CooperPaths, get_cooper_root
from cooper.plumbing import get_log
from cooper.resolver import CooperError, resolve
from cooper.ui import console


def log(
    target: Annotated[str, typer.Argument(help="app name or app/persona")],
) -> None:
    """Show config commit history.

    Lists all configuration changes (commits) for the target,
    showing when each config was changed and by whom.

    Pass an app name to see history for all personas:
      cooper log myapp

    Pass app/persona to see history for one persona:
      cooper log myapp/prod
    """
    try:
        root = get_cooper_root()
        paths = CooperPaths(root)

        if "/" in target:
            # Single persona: app/persona
            app, persona = resolve(target, root)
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
        else:
            # All personas for an app
            app = target
            app_dir = paths.app_dir(app)
            if not app_dir.exists():
                raise CooperError(f"app '{app}' not found")
            repo = paths.config_git(app)
            if not repo.exists():
                console.print(f"[dim]→[/dim] no config repository for {app}")
                return
            personas_dir = paths.personas_dir(app)
            if not personas_dir.exists():
                console.print(f"[dim]→[/dim] no personas for {app}")
                return
            personas = sorted([p.name for p in personas_dir.iterdir() if p.is_dir()])
            if not personas:
                console.print(f"[dim]→[/dim] no personas for {app}")
                return
            for persona in personas:
                entries = get_log(repo, persona)
                if not entries:
                    console.print(f"[dim]→[/dim] no config history for {app}/{persona}")
                    continue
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
