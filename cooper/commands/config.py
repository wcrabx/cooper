import tomllib
from pathlib import Path
from typing import Annotated

import typer
from rich.table import Table

from cooper.resolver import CooperError
from cooper.ui import console

app = typer.Typer(help="Manage Cooper configuration.")


def _read_toml(path: Path) -> dict:
    """Read a TOML file, returning empty dict if absent."""
    if not path.exists():
        return {}
    with open(path, "rb") as f:
        return tomllib.load(f)


def _write_toml(path: Path, data: dict) -> None:
    """Write a dict as TOML to path, creating parent dirs if needed."""
    path.parent.mkdir(parents=True, exist_ok=True)
    # Simple key=value TOML writer (no nested tables needed here)
    lines = []
    for k, v in data.items():
        if isinstance(v, str):
            lines.append(f'{k} = "{v}"')
        else:
            lines.append(f"{k} = {v}")
    path.write_text("\n".join(lines) + "\n")


@app.command("set")
def config_set(
    key_value: Annotated[str, typer.Argument(help="KEY=value to set")],
    user: Annotated[bool, typer.Option("--user")] = False,
    system: Annotated[bool, typer.Option("--system")] = False,
) -> None:
    """Set a Cooper configuration value."""
    try:
        if "=" not in key_value:
            raise CooperError(f"invalid format '{key_value}' — expected KEY=value")

        key, _, value = key_value.partition("=")
        key = key.strip()
        value = value.strip()

        if system:
            target = Path("/etc/cooper/config.toml")
        elif user:
            target = Path.home() / ".config" / "cooper" / "config.toml"
        else:
            target = Path(".cooper.toml")

        data = _read_toml(target)
        data[key] = value
        _write_toml(target, data)
        console.print(f"[green]✓[/green] set {key}={value} in {target}")

    except CooperError as e:
        console.print(f"[red]✗[/red] {e}")
        raise typer.Exit(1)


@app.command("get")
def config_get(
    key: Annotated[str, typer.Argument(help="Key to look up")],
) -> None:
    """Get a Cooper configuration value."""
    import os

    sources = [
        (lambda: os.environ.get(key), f"env:{key}"),
        (
            lambda: _read_toml(Path.home() / ".config" / "cooper" / "config.toml").get(key),
            str(Path.home() / ".config" / "cooper" / "config.toml"),
        ),
        (
            lambda: _read_toml(Path("/etc/cooper/config.toml")).get(key),
            "/etc/cooper/config.toml",
        ),
        (
            lambda: _read_toml(Path(".cooper.toml")).get(key),
            ".cooper.toml",
        ),
    ]

    for getter, source in sources:
        try:
            value = getter()
        except Exception:
            value = None
        if value is not None:
            from rich.markup import escape
            console.print(f"{key} = {value}  [dim]\\[{escape(source)}][/dim]")
            return

    console.print(f"[yellow]⚠[/yellow] {key} is not set")


@app.command("list")
def config_list() -> None:
    """List all Cooper configuration settings with provenance."""
    import os

    table = Table(title="Cooper configuration")
    table.add_column("Setting")
    table.add_column("Value")
    table.add_column("Source")

    # COOPER_ROOT from env
    env_val = os.environ.get("COOPER_ROOT")
    if env_val:
        table.add_row("COOPER_ROOT", env_val, "env:COOPER_ROOT")
    else:
        # Check user config
        user_cfg = Path.home() / ".config" / "cooper" / "config.toml"
        val = _read_toml(user_cfg).get("cooper_root")
        if val:
            table.add_row("COOPER_ROOT", val, str(user_cfg))
        else:
            # Check system config
            system_cfg = Path("/etc/cooper/config.toml")
            val = _read_toml(system_cfg).get("cooper_root")
            if val:
                table.add_row("COOPER_ROOT", val, str(system_cfg))
            else:
                import os as _os
                table.add_row("COOPER_ROOT", str(Path.cwd()), "default: cwd")

    console.print(table)
