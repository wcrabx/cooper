from typing import Annotated

import typer

from cooper.bake import bake
from cooper.barrel import get_active_version
from cooper.config import CooperPaths, get_cooper_root
from cooper.plumbing import (
    branch_exists,
    forward_revert,
    get_head_commit,
    get_log,
    read_file_from_branch,
)
from cooper.resolver import CooperError, resolve
from cooper.ui import console


def _bake_persona(paths: CooperPaths, app: str, persona: str, version: str) -> None:
    repo = paths.config_git(app)
    base = read_file_from_branch(repo, "main", "base.props") or ""
    persona_props = read_file_from_branch(repo, persona, "persona.props") or ""
    config_hash = (
        get_head_commit(repo, persona) if branch_exists(repo, persona) else "none"
    )
    content = bake(base, persona_props, app, version, config_hash)
    paths.app_properties(app, persona).write_text(content)


def rollback(
    address: Annotated[str, typer.Argument()],
    axis: Annotated[str, typer.Argument()],
) -> None:
    """Roll back code version or config for a persona."""
    if axis not in ("code", "config"):
        console.print("[red]✗[/red] axis must be 'code' or 'config'")
        raise typer.Exit(1)

    try:
        root = get_cooper_root()
        paths = CooperPaths(root)
        app, persona = resolve(address, root)

        if axis == "code":
            packages_dir = paths.packages_dir(app)
            if not packages_dir.exists():
                raise CooperError(f"no packages found for {app}")

            versions = sorted(
                d.name for d in packages_dir.iterdir() if d.is_dir()
            )
            if len(versions) < 2:
                raise CooperError(
                    f"no previous version to roll back to for {app}"
                )

            current = get_active_version(root, app, persona)
            if current not in versions:
                raise CooperError(
                    f"current version {current} not found in packages dir"
                )
            idx = versions.index(current)
            if idx == 0:
                raise CooperError(
                    f"no previous version to roll back to for {app}/{persona} "
                    f"(already at oldest: {current})"
                )
            previous = versions[idx - 1]

            # Write previous version
            persona_ver_file = paths.persona_version_file(app, persona)
            app_ver_file = paths.app_version_file(app)
            if persona_ver_file.exists():
                persona_ver_file.write_text(previous)
            else:
                app_ver_file.write_text(previous)

            # Re-bake
            _bake_persona(paths, app, persona, previous)
            console.print(
                f"[green]✓[/green] rolled back {app}/{persona} "
                f"from {current} to {previous}"
            )

        else:  # config
            repo = paths.config_git(app)
            if not repo.exists():
                raise CooperError(f"no config repo for {app}")

            log_entries = get_log(repo, persona)
            if len(log_entries) < 2:
                raise CooperError(
                    f"no previous config to roll back to for {app}/{persona}"
                )

            forward_revert(
                repo, persona, f"revert: restore config for {persona}"
            )

            # Re-bake
            active_version = get_active_version(root, app, persona)
            _bake_persona(paths, app, persona, active_version)
            console.print(
                f"[green]✓[/green] config rolled back for {app}/{persona}"
            )

    except CooperError as e:
        console.print(f"[red]✗[/red] {e}")
        raise typer.Exit(1)
