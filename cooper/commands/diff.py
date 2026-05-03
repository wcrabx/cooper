from typing import Annotated

import typer
from rich.table import Table

from cooper.bake import parse_properties
from cooper.config import CooperPaths, get_cooper_root
from cooper.resolver import CooperError, resolve
from cooper.ui import console


def diff(
    address1: Annotated[str, typer.Argument()],
    address2: Annotated[str, typer.Argument()],
) -> None:
    """Show differences between two persona configs."""
    try:
        root = get_cooper_root()
        paths = CooperPaths(root)

        app1, persona1 = resolve(address1, root)
        app2, persona2 = resolve(address2, root)

        props_path1 = paths.app_properties(app1, persona1)
        props_path2 = paths.app_properties(app2, persona2)

        if not props_path1.exists():
            raise CooperError(
                f"app.properties not found for {address1} — run `cooper activate` first"
            )
        if not props_path2.exists():
            raise CooperError(
                f"app.properties not found for {address2} — run `cooper activate` first"
            )

        keys1 = parse_properties(props_path1.read_text())
        keys2 = parse_properties(props_path2.read_text())

        all_keys = sorted(set(keys1) | set(keys2))

        only_in_1: list[tuple[str, str]] = []
        only_in_2: list[tuple[str, str]] = []
        different: list[tuple[str, str, str]] = []
        identical_count = 0

        for key in all_keys:
            v1 = keys1.get(key)
            v2 = keys2.get(key)
            if v1 is not None and v2 is None:
                only_in_1.append((key, v1))
            elif v2 is not None and v1 is None:
                only_in_2.append((key, v2))
            elif v1 != v2:
                different.append((key, v1 or "", v2 or ""))
            else:
                identical_count += 1

        # Section 1: only in address1
        if only_in_1:
            t = Table(title=f"Only in {address1}", show_header=True)
            t.add_column("Key")
            t.add_column("Value")
            for k, v in only_in_1:
                t.add_row(f"[yellow]{k}[/yellow]", v)
            console.print(t)

        # Section 2: only in address2
        if only_in_2:
            t = Table(title=f"Only in {address2}", show_header=True)
            t.add_column("Key")
            t.add_column("Value")
            for k, v in only_in_2:
                t.add_row(f"[yellow]{k}[/yellow]", v)
            console.print(t)

        # Section 3: different values
        if different:
            t = Table(title="Different values", show_header=True)
            t.add_column("Key")
            t.add_column(address1)
            t.add_column(address2)
            for k, v1, v2 in different:
                t.add_row(f"[yellow]{k}[/yellow]", v1, v2)
            console.print(t)

        if not only_in_1 and not only_in_2 and not different:
            console.print("[dim]→[/dim] configs are identical")

        console.print(f"[green]{identical_count} keys identical[/green]")

    except CooperError as e:
        console.print(f"[red]✗[/red] {e}")
        raise typer.Exit(1)
