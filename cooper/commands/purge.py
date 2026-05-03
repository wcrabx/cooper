import shutil
from typing import Annotated, Optional

import typer

from cooper.barrel import make_writable
from cooper.config import CooperPaths, get_cooper_root
from cooper.resolver import CooperError
from cooper.ui import console


def _active_personas(paths: CooperPaths, app_name: str, version: str) -> list[str]:
    """Return personas/app-level entries currently pinned to version."""
    using: list[str] = []
    app_ver_file = paths.app_version_file(app_name)
    if app_ver_file.exists() and app_ver_file.read_text().strip() == version:
        using.append("[app-level default]")
    personas_dir = paths.personas_dir(app_name)
    if personas_dir.exists():
        for persona_path in personas_dir.iterdir():
            if not persona_path.is_dir():
                continue
            pv_file = paths.persona_version_file(app_name, persona_path.name)
            if pv_file.exists() and pv_file.read_text().strip() == version:
                using.append(persona_path.name)
    return using


def purge(
    app_name: Annotated[str, typer.Argument()],
    version: Annotated[Optional[str], typer.Argument()] = None,
    force: Annotated[bool, typer.Option("--force")] = False,
) -> None:
    """Remove a shipped version or entire app from disk."""
    try:
        root = get_cooper_root()
        paths = CooperPaths(root)
        app_dir = paths.app_dir(app_name)

        if not app_dir.exists():
            raise CooperError(f"app '{app_name}' not found")

        if version is None:
            # Whole-app removal
            active: list[str] = []
            packages_dir = paths.packages_dir(app_name)
            if packages_dir.exists():
                for pkg in packages_dir.iterdir():
                    if pkg.is_dir():
                        active.extend(_active_personas(paths, app_name, pkg.name))

            if active and not force:
                console.print(f"[red]✗[/red] {app_name} has active versions in use: {', '.join(set(active))}")
                console.print(f"[dim]  deactivate first or run: cooper purge {app_name} --force[/dim]")
                raise typer.Exit(1)

            make_writable(app_dir)
            shutil.rmtree(app_dir)
            console.print(f"[green]✓[/green] purged app {app_name}")

        else:
            # Single version removal
            pkg_dir = paths.pkg_dir(app_name, version)
            if not pkg_dir.exists():
                raise CooperError(f"{app_name}=={version} not found")

            using = _active_personas(paths, app_name, version)
            if using and not force:
                console.print(f"[red]✗[/red] {app_name}=={version} is active for: {', '.join(using)}")
                console.print(f"[dim]  use --force to purge anyway[/dim]")
                raise typer.Exit(1)

            make_writable(pkg_dir)
            shutil.rmtree(pkg_dir)
            console.print(f"[green]✓[/green] purged {app_name}=={version}")

    except CooperError as e:
        console.print(f"[red]✗[/red] {e}")
        raise typer.Exit(1)
