from typing import Annotated, Optional

import typer
from rich.table import Table

from cooper.bake import bake
from cooper.config import CooperPaths, get_cooper_root
from cooper.plumbing import branch_exists, get_head_commit, read_file_from_branch
from cooper.resolver import CooperError, resolve
from cooper.ui import console


def _get_available_versions(paths: CooperPaths, app: str) -> list[str]:
    """Get list of shipped versions for an app."""
    packages_dir = paths.packages_dir(app)
    if not packages_dir.exists():
        return []
    return sorted(
        p.name for p in packages_dir.iterdir() if p.is_dir()
    )


def _bake_persona(
    paths: CooperPaths,
    app: str,
    persona: str,
    active_version: str,
) -> None:
    repo = paths.config_git(app)
    base = read_file_from_branch(repo, "main", "base.props") or ""
    persona_props = read_file_from_branch(repo, persona, "persona.props") or ""
    config_hash = (
        get_head_commit(repo, persona) if branch_exists(repo, persona) else "none"
    )
    content = bake(base, persona_props, app, active_version, config_hash)
    props_path = paths.app_properties(app, persona)
    props_path.write_text(content)


def activate(
    address: Annotated[str, typer.Argument()],
    version: Annotated[Optional[str], typer.Option("--version", "-v")] = None,
    include_pinned: Annotated[bool, typer.Option("--include-pinned")] = False,
) -> None:
    """Activate a version and/or regenerate baked configs."""
    try:
        root = get_cooper_root()
        paths = CooperPaths(root)

        if "/" in address:
            # Explicit form: app/persona
            app, persona = address.split("/", 1)
            persona_dir = paths.persona_dir(app, persona)
            if not persona_dir.exists():
                raise CooperError(f"persona '{address}' not found")

            if version:
                # Validate version exists before setting
                pkg_dir = paths.pkg_dir(app, version)
                if not pkg_dir.exists():
                    available = _get_available_versions(paths, app)
                    if available:
                        versions_str = ", ".join(available)
                        raise CooperError(
                            f"version {version} not found for {app}\n"
                            f"  available: {versions_str}\n"
                            f"  ship it first: cooper ship {app} {version}"
                        )
                    else:
                        raise CooperError(
                            f"version {version} not found — no versions shipped for {app}\n"
                            f"  ship first: cooper ship {app} {version}"
                        )
                # Write version to persona .app_version
                paths.persona_version_file(app, persona).write_text(version)

            # Determine active version
            persona_ver_file = paths.persona_version_file(app, persona)
            app_ver_file = paths.app_version_file(app)
            if persona_ver_file.exists():
                active_version = persona_ver_file.read_text().strip()
            elif app_ver_file.exists():
                active_version = app_ver_file.read_text().strip()
            else:
                available = _get_available_versions(paths, app)
                if available:
                    versions_str = ", ".join(available)
                    raise CooperError(
                        f"no active version for {address}\n"
                        f"  available: {versions_str}\n"
                        f"  set with: cooper activate {address} --version <version>"
                    )
                else:
                    raise CooperError(
                        f"no versions shipped for {app} — run `cooper ship {app} <version>` first"
                    )

            _bake_persona(paths, app, persona, active_version)
            console.print(
                f"[green]✓[/green] activated {app}/{persona} @ {active_version}"
            )

        else:
            # Bare name: try fuzzy resolution first (persona), fall back to app-level
            try:
                app, persona = resolve(address, root)
                # Found a persona — treat as single persona activation
                if version:
                    # Validate version exists before setting
                    pkg_dir = paths.pkg_dir(app, version)
                    if not pkg_dir.exists():
                        available = _get_available_versions(paths, app)
                        if available:
                            versions_str = ", ".join(available)
                            raise CooperError(
                                f"version {version} not found for {app}\n"
                                f"  available: {versions_str}\n"
                                f"  ship it first: cooper ship {app} {version}"
                            )
                        else:
                            raise CooperError(
                                f"version {version} not found — no versions shipped for {app}\n"
                                f"  ship first: cooper ship {app} {version}"
                            )
                    paths.persona_version_file(app, persona).write_text(version)
                persona_ver_file = paths.persona_version_file(app, persona)
                app_ver_file = paths.app_version_file(app)
                if persona_ver_file.exists():
                    active_version = persona_ver_file.read_text().strip()
                elif app_ver_file.exists():
                    active_version = app_ver_file.read_text().strip()
                else:
                    available = _get_available_versions(paths, app)
                    if available:
                        versions_str = ", ".join(available)
                        raise CooperError(
                            f"no active version for {app}/{persona}\n"
                            f"  available: {versions_str}\n"
                            f"  set with: cooper activate {app}/{persona} --version <version>"
                        )
                    else:
                        raise CooperError(
                            f"no versions shipped for {app} — run `cooper ship {app} <version>` first"
                        )
                _bake_persona(paths, app, persona, active_version)
                console.print(
                    f"[green]✓[/green] activated {app}/{persona} @ {active_version}"
                )
                return
            except CooperError as e:
                # If it's the "is an app" error, try app-level activation
                if "is an app" not in str(e):
                    raise
                app = address

            # App-level: activate all personas
            app_dir = paths.app_dir(app)
            if not app_dir.exists():
                raise CooperError(f"app '{app}' not found")

            if version:
                # Validate version exists before setting
                pkg_dir = paths.pkg_dir(app, version)
                if not pkg_dir.exists():
                    available = _get_available_versions(paths, app)
                    if available:
                        versions_str = ", ".join(available)
                        raise CooperError(
                            f"version {version} not found for {app}\n"
                            f"  available: {versions_str}\n"
                            f"  ship it first: cooper ship {app} {version}"
                        )
                    else:
                        raise CooperError(
                            f"version {version} not found — no versions shipped for {app}\n"
                            f"  ship first: cooper ship {app} {version}"
                        )
                paths.app_version_file(app).write_text(version)

            personas_dir = paths.personas_dir(app)
            updated: list[str] = []
            skipped: list[str] = []

            if personas_dir.exists():
                for persona_path in sorted(personas_dir.iterdir()):
                    if not persona_path.is_dir():
                        continue
                    persona = persona_path.name
                    persona_ver_file = paths.persona_version_file(app, persona)
                    has_pin = persona_ver_file.exists()

                    if has_pin and not include_pinned:
                        skipped.append(persona)
                        continue

                    # Get active version
                    if persona_ver_file.exists():
                        active_version = persona_ver_file.read_text().strip()
                    else:
                        app_ver_file = paths.app_version_file(app)
                        if app_ver_file.exists():
                            active_version = app_ver_file.read_text().strip()
                        else:
                            skipped.append(persona)
                            continue

                    _bake_persona(paths, app, persona, active_version)
                    updated.append(persona)

            table = Table(title=f"Activate {app}")
            table.add_column("Persona")
            table.add_column("Status")
            table.add_column("Version")
            for p in updated:
                pv = paths.persona_version_file(app, p)
                av = paths.app_version_file(app)
                ver = pv.read_text().strip() if pv.exists() else (av.read_text().strip() if av.exists() else "?")
                table.add_row(p, "[green]updated[/green]", ver)
            for p in skipped:
                table.add_row(p, "[yellow]skipped (pinned)[/yellow]", "")
            console.print(table)

    except CooperError as e:
        console.print(f"[red]✗[/red] {e}")
        raise typer.Exit(1)
