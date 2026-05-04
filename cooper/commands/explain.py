from typing import Annotated

import typer
from rich.panel import Panel
from rich.table import Table

from cooper.bake import parse_properties
from cooper.config import CooperPaths, get_cooper_root
from cooper.plumbing import branch_exists, get_head_commit, read_file_from_branch
from cooper.resolver import CooperError
from cooper.ui import console


def _get_available_versions(paths: CooperPaths, app: str) -> list[str]:
    """Get list of shipped versions for an app."""
    packages_dir = paths.packages_dir(app)
    if not packages_dir.exists():
        return []
    return sorted(
        p.name for p in packages_dir.iterdir() if p.is_dir()
    )


def explain(
    target: Annotated[str, typer.Argument()],
) -> None:
    """Explain the current config state of an app or persona."""
    try:
        root = get_cooper_root()
        paths = CooperPaths(root)

        if "/" in target:
            # Persona-level explanation
            app, persona = target.split("/", 1)
            persona_dir = paths.persona_dir(app, persona)
            if not persona_dir.exists():
                raise CooperError(f"persona '{target}' not found")

            repo = paths.config_git(app)
            base_content = read_file_from_branch(repo, "main", "base.props") or ""
            persona_content = read_file_from_branch(repo, persona, "persona.props") or ""

            config_ref = "none"
            if branch_exists(repo, persona):
                config_ref = get_head_commit(repo, persona)[:8]

            props_path = paths.app_properties(app, persona)
            baked_content = props_path.read_text() if props_path.exists() else ""

            base_keys = parse_properties(base_content)
            persona_keys = parse_properties(persona_content)
            baked_keys = parse_properties(baked_content)

            # Extract bake header info
            last_baked = "unknown"
            for line in baked_content.splitlines():
                if line.startswith("# baked="):
                    last_baked = line[len("# baked="):]
                    break

            console.print(Panel(f"[bold]{app}/{persona}[/bold]  config ref: {config_ref}"))

            table = Table(title="Properties")
            table.add_column("Key")
            table.add_column("Value")
            table.add_column("Source")
            table.add_column("Config Ref")

            for key in sorted(baked_keys.keys()):
                value = baked_keys[key]
                if key in persona_keys:
                    source = "[cyan]persona[/cyan]"
                elif key in base_keys:
                    source = "[blue]base[/blue]"
                else:
                    source = "[dim]unknown[/dim]"
                table.add_row(key, value, source, config_ref)

            console.print(table)
            console.print(f"[dim]last baked: {last_baked}[/dim]")

        else:
            # App-level explanation
            app = target
            app_dir = paths.app_dir(app)
            if not app_dir.exists():
                raise CooperError(f"app '{app}' not found")

            personas_dir = paths.personas_dir(app)
            console.print(Panel(f"[bold]{app}[/bold]"))

            table = Table(title=f"Personas for {app}")
            table.add_column("Persona")
            table.add_column("Active Version")
            table.add_column("Source")
            table.add_column("Valid")
            table.add_column("Python")
            table.add_column("app.properties")
            table.add_column("Last Baked")

            available = _get_available_versions(paths, app)

            if personas_dir.exists():
                for persona_path in sorted(personas_dir.iterdir()):
                    if not persona_path.is_dir():
                        continue
                    persona = persona_path.name

                    # Active version and source
                    persona_ver_file = paths.persona_version_file(app, persona)
                    app_ver_file = paths.app_version_file(app)

                    if persona_ver_file.exists():
                        active_version = persona_ver_file.read_text().strip()
                        version_source = "[cyan]persona pin[/cyan]"
                    elif app_ver_file.exists():
                        active_version = app_ver_file.read_text().strip()
                        version_source = "[blue]app-level[/blue]"
                    else:
                        active_version = "none"
                        version_source = "[dim]–[/dim]"

                    # Validate version exists and get Python version
                    python_version = "[dim]–[/dim]"
                    if active_version != "none":
                        pkg_dir = paths.pkg_dir(app, active_version)
                        if pkg_dir.exists():
                            valid = "[green]✓[/green]"
                            # Extract Python version
                            python_version_file = pkg_dir / ".python-version"
                            if python_version_file.exists():
                                python_version = python_version_file.read_text().strip()
                        else:
                            valid = f"[red]✗ missing[/red]"
                            if available:
                                valid += f"\n  [dim]available: {', '.join(available)}[/dim]"
                    else:
                        valid = "[dim]–[/dim]"

                    # app.properties
                    props_path = paths.app_properties(app, persona)
                    props_exists = "[green]yes[/green]" if props_path.exists() else "[red]no[/red]"

                    # Last baked
                    last_baked = "unknown"
                    if props_path.exists():
                        for line in props_path.read_text().splitlines():
                            if line.startswith("# baked="):
                                last_baked = line[len("# baked="):]
                                break

                    table.add_row(
                        persona,
                        active_version,
                        version_source,
                        valid,
                        python_version,
                        props_exists,
                        last_baked,
                    )

            console.print(table)

    except CooperError as e:
        console.print(f"[red]✗[/red] {e}")
        raise typer.Exit(1)
