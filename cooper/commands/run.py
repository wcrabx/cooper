import os
from typing import Annotated

import typer

from cooper.barrel import get_active_version
from cooper.config import CooperPaths, get_cooper_root
from cooper.resolver import CooperError, resolve
from cooper.ui import console


def run(
    ctx: typer.Context,
    address: Annotated[str, typer.Argument()],
) -> None:
    """Run an app persona, forwarding extra args to the binary."""
    try:
        root = get_cooper_root()
        paths = CooperPaths(root)

        app, persona = resolve(address, root)
        version = get_active_version(root, app, persona)
        pkg_dir = paths.pkg_dir(app, version)

        binary = pkg_dir / ".venv" / "bin" / app
        if not binary.exists():
            # List available binaries to help the user
            bin_dir = pkg_dir / ".venv" / "bin"
            available = []
            if bin_dir.exists():
                available = sorted(
                    p.name for p in bin_dir.iterdir()
                    if p.is_file() and not p.name.startswith("_")
                )

            if available:
                binaries_str = ", ".join(available[:5])  # Show first 5
                if len(available) > 5:
                    binaries_str += f", ... ({len(available) - 5} more)"
                raise CooperError(
                    f"binary '{app}' not found in {app}=={version}\n"
                    f"  available: {binaries_str}\n"
                    f"  entry point may differ from app name — check available binaries"
                )
            else:
                raise CooperError(
                    f"no binaries found in {app}=={version} — "
                    f"is the package properly shipped?"
                )

        env = {
            **os.environ,
            "UV_PROJECT_ENVIRONMENT": str(pkg_dir),
            "APP_CONFIG_DIR": str(paths.persona_dir(app, persona)),
            "APP_NAME": app,
        }
        os.execve(str(binary), [str(binary)] + ctx.args, env)

    except CooperError as e:
        console.print(f"[red]✗[/red] {e}")
        raise typer.Exit(1)
