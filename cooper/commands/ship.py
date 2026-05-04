import shutil
from pathlib import Path
from typing import Annotated, Optional

import typer

from cooper.bake import bake
from cooper.barrel import ensure_runners, ship_package
from cooper.config import CooperPaths, get_cooper_root
from cooper.plumbing import (
    branch_exists,
    get_head_commit,
    init_bare,
    read_file_from_branch,
    write_file_to_branch,
)
from cooper.resolver import CooperError
from cooper.ui import console


def ship(
    target: Annotated[str, typer.Argument()],
    version: Annotated[Optional[str], typer.Argument()] = None,
    config: Annotated[Optional[Path], typer.Option("--config", "-c")] = None,
    python: Annotated[Optional[str], typer.Option("--python", "-p", help="Python version (e.g., 3.10, 3.11, 3.12)")] = None,
) -> None:
    """Ship a new version of an app or update persona config.

    Optionally specify a Python version with --python if the app requires
    a specific version. Examples:
      cooper ship myapp 1.0.0 --python 3.11
      cooper ship myapp 1.0.0 --python 3.12 --config base.props
    """
    try:
        root = get_cooper_root()
        paths = CooperPaths(root)

        if "/" in target:
            # Persona config update
            app, persona = target.split("/", 1)
            repo = paths.config_git(app)
            if not repo.exists():
                raise CooperError(
                    f"app '{app}' not found — run `cooper ship {app} <version>` first"
                )
            if config is None:
                raise CooperError("--config is required when updating persona config")
            content = config.read_bytes()
            write_file_to_branch(
                repo,
                persona,
                "persona.props",
                content,
                f"ship: update config for {persona}",
            )
            # Re-bake
            base = read_file_from_branch(repo, "main", "base.props") or ""
            persona_props = read_file_from_branch(repo, persona, "persona.props") or ""
            config_hash = (
                get_head_commit(repo, persona)
                if branch_exists(repo, persona)
                else "none"
            )
            active_version = ""
            persona_ver_file = paths.persona_version_file(app, persona)
            app_ver_file = paths.app_version_file(app)
            if persona_ver_file.exists():
                active_version = persona_ver_file.read_text().strip()
            elif app_ver_file.exists():
                active_version = app_ver_file.read_text().strip()
            else:
                active_version = "unknown"
            baked = bake(base, persona_props, app, active_version, config_hash)
            props_path = paths.app_properties(app, persona)
            props_path.write_text(baked)
            console.print(f"[green]✓[/green] updated config for {app}/{persona}")

        elif version is not None:
            # Ship code (and optionally update base config)
            app_name = target

            # Scaffold if needed — track if we created it so we can roll back
            app_dir = paths.app_dir(app_name)
            fresh_scaffold = not app_dir.exists()
            app_dir.mkdir(parents=True, exist_ok=True)
            paths.packages_dir(app_name).mkdir(parents=True, exist_ok=True)
            paths.personas_dir(app_name).mkdir(parents=True, exist_ok=True)

            repo = paths.config_git(app_name)
            if not repo.exists():
                init_bare(repo)

            ensure_runners(root)

            if config is not None:
                content = config.read_bytes()
                write_file_to_branch(
                    repo,
                    "main",
                    "base.props",
                    content,
                    f"ship: base config for {app_name} {version}",
                )

            console.print(f"[dim]  installing {app_name}=={version} via uv pip install[/dim]")
            console.print(f"[dim]  destination: {paths.pkg_dir(app_name, version)}[/dim]")
            if python:
                console.print(f"[dim]  python version: {python}[/dim]")
            try:
                with console.status(f"Installing {app_name}=={version}..."):
                    ship_package(root, app_name, version, python)
            except CooperError as exc:
                console.print(f"[red]✗[/red] ship failed for {app_name}=={version}")
                console.print(f"[dim]  because: {exc}[/dim]")
                if fresh_scaffold:
                    shutil.rmtree(app_dir)
                    console.print(f"[dim]  rolled back: removed partial scaffold for {app_name}[/dim]")
                else:
                    console.print(f"[dim]  scaffold preserved — run: cooper purge {app_name}[/dim]")
                raise typer.Exit(1)

            console.print(f"[green]✓[/green] shipped {app_name}=={version}")
            console.print(f"[dim]  next: cooper onboard {app_name} <persona-name>[/dim]")

        elif config is not None:
            # Update base config only (no version)
            app_name = target
            repo = paths.config_git(app_name)
            if not repo.exists():
                raise CooperError(
                    f"app '{app_name}' not found — run `cooper ship {app_name} <version>` first"
                )
            content = config.read_bytes()
            write_file_to_branch(
                repo,
                "main",
                "base.props",
                content,
                f"ship: update base config for {app_name}",
            )
            # Re-bake all personas
            base = read_file_from_branch(repo, "main", "base.props") or ""
            personas_dir = paths.personas_dir(app_name)
            rebaked = 0
            if personas_dir.exists():
                for persona_dir in personas_dir.iterdir():
                    if not persona_dir.is_dir():
                        continue
                    persona = persona_dir.name
                    persona_props = (
                        read_file_from_branch(repo, persona, "persona.props") or ""
                    )
                    config_hash = (
                        get_head_commit(repo, persona)
                        if branch_exists(repo, persona)
                        else "none"
                    )
                    persona_ver_file = paths.persona_version_file(app_name, persona)
                    app_ver_file = paths.app_version_file(app_name)
                    if persona_ver_file.exists():
                        active_version = persona_ver_file.read_text().strip()
                    elif app_ver_file.exists():
                        active_version = app_ver_file.read_text().strip()
                    else:
                        active_version = "unknown"
                    baked = bake(base, persona_props, app_name, active_version, config_hash)
                    props_path = paths.app_properties(app_name, persona)
                    props_path.write_text(baked)
                    rebaked += 1
            console.print(
                f"[green]✓[/green] updated base config for {app_name}, re-baked {rebaked} persona(s)"
            )

        else:
            console.print("[red]✗[/red] provide a version or --config (or both)")
            raise typer.Exit(1)

    except CooperError as e:
        console.print(f"[red]✗[/red] {e}")
        raise typer.Exit(1)
