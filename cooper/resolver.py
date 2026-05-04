from pathlib import Path

from cooper.ui import console


class CooperError(Exception):
    """Base error class used throughout Cooper."""


def resolve(address: str, root: Path) -> tuple[str, str]:
    """
    Resolve an address (app/persona or bare persona name) to (app, persona).

    - If address contains '/': split into (app, persona), verify persona dir exists.
    - If no '/': glob root/apps/*/personas/{address}, count matches.
    """
    if "/" in address:
        app, persona = address.split("/", 1)
        persona_dir = root / "apps" / app / "personas" / persona
        if not persona_dir.exists():
            # List existing personas to help the user
            personas_dir = root / "apps" / app / "personas"
            existing = []
            if personas_dir.exists():
                existing = sorted(
                    p.name for p in personas_dir.iterdir() if p.is_dir()
                )

            if existing:
                personas_list = ", ".join(existing)
                msg = (
                    f"persona '{persona}' not found in app '{app}'\n"
                    f"  existing: {personas_list}\n"
                    f"  setup: cooper onboard {app} {persona}"
                )
            else:
                msg = (
                    f"persona '{persona}' not found — {app} has no personas yet\n"
                    f"  setup: cooper onboard {app} {persona}"
                )
            raise CooperError(msg)
        return app, persona

    # Bare persona name — search all apps
    matches = list((root / "apps").glob(f"*/personas/{address}"))
    matches = [m for m in matches if m.is_dir()]

    if len(matches) == 1:
        app = matches[0].parent.parent.name
        persona = address
        console.print(f"[dim]→[/dim] resolved to {app}/{persona}")
        return app, persona

    if len(matches) == 0:
        # Check if the bare name is actually an app name
        apps_dir = root / "apps"
        if apps_dir.exists() and (apps_dir / address).is_dir():
            raise CooperError(
                f"'{address}' is an app, not a persona\n"
                f"  setup flow:\n"
                f"    cooper onboard {address} <persona-name>\n"
                f"    cooper activate {address}/<persona-name> --version <version>\n"
                f"    cooper run {address}/<persona-name>"
            )
        # List what was searched
        available_apps = []
        if apps_dir.exists():
            available_apps = sorted(
                p.name for p in apps_dir.iterdir() if p.is_dir()
            )
        if available_apps:
            apps_str = ", ".join(available_apps)
            msg = (
                f"persona '{address}' not found\n"
                f"  searched: {apps_dir}/*/personas/{address}\n"
                f"  found apps: {apps_str}\n"
                f"  use explicit form: cooper run <app>/{address}\n"
                f"  or create: cooper onboard <app> {address}"
            )
        else:
            msg = (
                f"persona '{address}' not found\n"
                f"  searched: {apps_dir}/*/personas/{address}\n"
                f"  no apps in {apps_dir}\n"
                f"  first: cooper ship <app> <version>\n"
                f"  then: cooper onboard <app> {address}"
            )
        raise CooperError(msg)

    # Ambiguous
    apps = sorted(m.parent.parent.name for m in matches)
    apps_str = ", ".join(apps)
    raise CooperError(
        f"ambiguous: '{address}' found in {apps_str} — use app/persona form"
    )
