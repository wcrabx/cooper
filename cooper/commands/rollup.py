import io
import tarfile
from pathlib import Path
from typing import Annotated, Optional

import typer

from cooper.barrel import get_active_version
from cooper.config import CooperPaths, get_cooper_root
from cooper.resolver import CooperError, resolve
from cooper.ui import console


def rollup(
    address: Annotated[str, typer.Argument()],
    output: Annotated[Optional[Path], typer.Option("--output", "-o")] = None,
) -> None:
    """Package an app persona into a portable tarball."""
    try:
        root = get_cooper_root()
        paths = CooperPaths(root)

        app, persona = resolve(address, root)
        version = get_active_version(root, app, persona)

        if output is None:
            output = Path.cwd() / f"{persona}-{version}.tar.gz"

        pkg_dir = paths.pkg_dir(app, version)
        props_path = paths.app_properties(app, persona)

        if not pkg_dir.exists():
            raise CooperError(
                f"pkg_dir not found: {pkg_dir} — "
                f"has {app}=={version} been shipped?"
            )
        if not props_path.exists():
            raise CooperError(
                f"app.properties not found for {app}/{persona} — "
                f"run `cooper activate {app}/{persona}` first"
            )

        run_sh_content = f"""\
#!/bin/bash
DIR="$(cd "$(dirname "$0")" && pwd)"
export UV_PROJECT_ENVIRONMENT="$DIR/venv"
export APP_CONFIG_DIR="$DIR"
exec "$DIR/venv/.venv/bin/{app}" "$@"
"""

        with tarfile.open(str(output), "w:gz") as tar:
            # Add .venv/ as venv/
            venv_dir = pkg_dir / ".venv"
            if venv_dir.exists():
                tar.add(str(venv_dir), arcname="venv/.venv")

            # Add app.properties
            tar.add(str(props_path), arcname="app.properties")

            # Add run.sh from memory
            run_sh_bytes = run_sh_content.encode()
            info = tarfile.TarInfo(name="run.sh")
            info.size = len(run_sh_bytes)
            info.mode = 0o755
            tar.addfile(info, io.BytesIO(run_sh_bytes))

        console.print(f"[green]✓[/green] rollup created: {output}")

    except CooperError as e:
        console.print(f"[red]✗[/red] {e}")
        raise typer.Exit(1)
