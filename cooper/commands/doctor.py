import os
import subprocess
from typing import Annotated, Optional

import typer
from rich.panel import Panel
from rich.table import Table

from cooper.config import CooperPaths, get_config_sources, get_cooper_root
from cooper.plumbing import read_file_from_branch
from cooper.resolver import CooperError
from cooper.ui import console


def doctor(
    app_name: Annotated[Optional[str], typer.Argument()] = None,
) -> None:
    """Run health checks on Cooper-managed apps."""
    try:
        root = get_cooper_root()
        paths = CooperPaths(root)

        # Config provenance panel — full resolution chain
        sources = get_config_sources()
        config_lines = []
        for label, value, active in sources:
            if active:
                config_lines.append(f"  [bold]{label:<40}[/bold] [green]{value}[/green]  ← active")
            else:
                config_lines.append(f"  [dim]{label:<40} {value}[/dim]")
        console.print(Panel(
            "[bold]Cooper configuration[/bold]\n" + "\n".join(config_lines),
            subtitle=f"apps: {paths.apps_dir}",
        ))

        # Determine which apps to check
        apps_dir = paths.apps_dir
        if not apps_dir.exists():
            console.print(f"[yellow]⚠[/yellow]  No apps found at [bold]{apps_dir}[/bold]")
            console.print("[dim]  Get started:[/dim]")
            console.print("[dim]    cooper ship <app-name> <version> --config base.props[/dim]")
            console.print("[dim]    cooper onboard <app-name> <persona-name>[/dim]")
            console.print("[dim]    cooper activate <app-name>/<persona-name> --version <version>[/dim]")
            return

        if app_name:
            app_dirs = [apps_dir / app_name]
            if not app_dirs[0].exists():
                raise CooperError(f"app '{app_name}' not found")
        else:
            app_dirs = sorted(
                d for d in apps_dir.iterdir() if d.is_dir()
            )

        for app_dir in app_dirs:
            app = app_dir.name
            table = Table(title=f"Health checks: {app}")
            table.add_column("Status", justify="center", width=6)
            table.add_column("Check")
            table.add_column("Suggestion")

            # Check 1: .config.git exists and fsck passes
            repo = paths.config_git(app)
            if repo.exists():
                result = subprocess.run(
                    ["git", f"--git-dir={repo}", "fsck"],
                    capture_output=True,
                )
                if result.returncode == 0:
                    table.add_row("[green]✓[/green]", ".config.git fsck", "")
                else:
                    table.add_row(
                        "[red]✗[/red]",
                        ".config.git fsck",
                        f"git --git-dir={repo} fsck --full",
                    )
            else:
                table.add_row(
                    "[red]✗[/red]",
                    ".config.git exists",
                    f"cooper ship {app} <version>",
                )

            # Check 2–6: per-persona checks
            personas_dir = paths.personas_dir(app)
            if personas_dir.exists():
                for persona_path in sorted(personas_dir.iterdir()):
                    if not persona_path.is_dir():
                        continue
                    persona = persona_path.name

                    # Check 2: app.properties exists (only required if config was shipped)
                    repo = paths.config_git(app)
                    base_config = read_file_from_branch(repo, "main", "base.props") if repo.exists() else None
                    has_config = bool(base_config and base_config.strip())

                    props_path = paths.app_properties(app, persona)
                    if props_path.exists():
                        table.add_row(
                            "[green]✓[/green]",
                            f"{persona}: app.properties exists",
                            "",
                        )
                    elif has_config:
                        table.add_row(
                            "[red]✗[/red]",
                            f"{persona}: app.properties missing",
                            f"cooper activate {app}/{persona}",
                        )
                    else:
                        table.add_row(
                            "[dim]–[/dim]",
                            f"{persona}: app.properties (no config)",
                            "",
                        )

                    # Check 3: active version pkg_dir exists
                    persona_ver_file = paths.persona_version_file(app, persona)
                    app_ver_file = paths.app_version_file(app)
                    active_version = None
                    if persona_ver_file.exists():
                        active_version = persona_ver_file.read_text().strip()
                    elif app_ver_file.exists():
                        active_version = app_ver_file.read_text().strip()

                    if active_version:
                        pkg_dir = paths.pkg_dir(app, active_version)
                        if pkg_dir.exists():
                            table.add_row(
                                "[green]✓[/green]",
                                f"{persona}: pkg {active_version} exists",
                                "",
                            )
                        else:
                            # Version is set but missing — this is a critical problem
                            version_source = ""
                            if persona_ver_file.exists():
                                version_source = " (from persona pin)"
                            elif app_ver_file.exists():
                                version_source = " (from app-level)"

                            pkg_parent_dir = paths.packages_dir(app)
                            available = sorted(
                                p.name for p in pkg_parent_dir.iterdir() if p.is_dir()
                            ) if pkg_parent_dir.exists() else []

                            if available:
                                suggestion = f"reset to: cooper activate {app}/{persona} --version {available[-1]}"
                            else:
                                suggestion = f"ship: cooper ship {app} {active_version}"

                            table.add_row(
                                "[red]✗ BROKEN[/red]",
                                f"{persona}: version {active_version} missing{version_source}",
                                suggestion,
                            )

                        # Check 4: pkg_dir is read-only
                        if pkg_dir.exists():
                            is_writable = os.access(str(pkg_dir), os.W_OK)
                            if not is_writable:
                                table.add_row(
                                    "[green]✓[/green]",
                                    f"{persona}: pkg {active_version} is read-only",
                                    "",
                                )
                            else:
                                table.add_row(
                                    "[red]✗[/red]",
                                    f"{persona}: pkg {active_version} is read-only",
                                    f"chmod -R a-w {pkg_dir}",
                                )

                            # Check 4b: Python version
                            python_version_file = pkg_dir / ".python-version"
                            if python_version_file.exists():
                                python_version = python_version_file.read_text().strip()
                                table.add_row(
                                    "[green]✓[/green]",
                                    f"{persona}: Python {python_version}",
                                    "",
                                )
                            else:
                                table.add_row(
                                    "[dim]–[/dim]",
                                    f"{persona}: Python version not recorded",
                                    "",
                                )
                    else:
                        table.add_row(
                            "[yellow]⚠[/yellow]",
                            f"{persona}: no active version set",
                            f"cooper activate {app}/{persona} --version <ver>",
                        )

                    # Check 6: app.properties bake header (only if config exists)
                    if has_config and props_path.exists():
                        content = props_path.read_text()
                        if "# Cooper baked config" in content:
                            table.add_row(
                                "[green]✓[/green]",
                                f"{persona}: app.properties has bake header",
                                "",
                            )
                        else:
                            table.add_row(
                                "[red]✗[/red]",
                                f"{persona}: app.properties missing bake header",
                                f"cooper activate {app}/{persona}",
                            )

            # Check 5: .run_family exists and runner script exists
            run_family_file = paths.run_family_file(app)
            if run_family_file.exists():
                family = run_family_file.read_text().strip()
                runner_path = paths.runners_dir / f"{family}.sh"
                if runner_path.exists():
                    table.add_row(
                        "[green]✓[/green]",
                        f".run_family={family} runner exists",
                        "",
                    )
                else:
                    table.add_row(
                        "[red]✗[/red]",
                        f".run_family={family} runner exists",
                        f"cooper ship {app} <version>  # re-run to create runners",
                    )
            else:
                table.add_row(
                    "[yellow]⚠[/yellow]",
                    ".run_family not set",
                    f"cooper ship {app} <version>",
                )

            # Check: incomplete scaffold (no packages shipped at all)
            packages_dir = paths.packages_dir(app)
            has_packages = packages_dir.exists() and any(
                p.is_dir() for p in packages_dir.iterdir()
            ) if packages_dir.exists() else False
            if not has_packages:
                table.add_row(
                    "[yellow]⚠[/yellow]",
                    "no packages shipped",
                    f"cooper ship {app} <version>  OR  cooper purge {app}  (to remove incomplete scaffold)",
                )

            console.print(table)

    except CooperError as e:
        console.print(f"[red]✗[/red] {e}")
        raise typer.Exit(1)
