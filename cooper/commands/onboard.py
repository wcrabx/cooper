from pathlib import Path
from typing import Annotated, Optional

import typer

from cooper.config import CooperPaths, get_cooper_root
from cooper.plumbing import create_branch_from, write_file_to_branch
from cooper.resolver import CooperError
from cooper.ui import console


def onboard(
    app_name: Annotated[str, typer.Argument()],
    persona_name: Annotated[str, typer.Argument()],
    config: Annotated[Optional[Path], typer.Option("--config", "-c")] = None,
) -> None:
    """Onboard a new persona for an existing app."""
    try:
        root = get_cooper_root()
        paths = CooperPaths(root)

        app_dir = paths.app_dir(app_name)
        if not app_dir.exists():
            raise CooperError(
                f"app '{app_name}' not found — "
                f"run `cooper ship {app_name} <version>` first"
            )

        persona_dir = paths.persona_dir(app_name, persona_name)
        if persona_dir.exists():
            raise CooperError(f"persona '{persona_name}' already exists for '{app_name}'")

        persona_dir.mkdir(parents=True)

        repo = paths.config_git(app_name)
        create_branch_from(repo, persona_name, "main")

        if config is not None:
            content = config.read_bytes()
            write_file_to_branch(
                repo,
                persona_name,
                "persona.props",
                content,
                f"onboard: initial config for {persona_name}",
            )

        console.print(
            f"[green]✓[/green] onboarded persona [bold]{persona_name}[/bold] "
            f"for app [bold]{app_name}[/bold]"
        )

    except CooperError as e:
        console.print(f"[red]✗[/red] {e}")
        raise typer.Exit(1)
