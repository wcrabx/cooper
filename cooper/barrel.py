import os
import shutil
import subprocess
from pathlib import Path

from cooper.config import CooperPaths
from cooper.resolver import CooperError

UV_RUNNER_CONTENT = """\
#!/bin/bash
# Cooper UV runner — expects UV_PROJECT_ENVIRONMENT and APP_NAME in env
exec uv run --no-sync "$APP_NAME" "$@"
"""

PLAIN_PYTHON_CONTENT = """\
#!/bin/bash
# Cooper plain Python runner — expects UV_PROJECT_ENVIRONMENT and APP_NAME in env
exec "$UV_PROJECT_ENVIRONMENT/.venv/bin/$APP_NAME" "$@"
"""


def ensure_runners(root: Path) -> None:
    """Create runners/ directory and runner scripts if they don't exist."""
    runners_dir = root / "runners"
    runners_dir.mkdir(parents=True, exist_ok=True)

    uv_runner = runners_dir / "uv_runner.sh"
    if not uv_runner.exists():
        uv_runner.write_text(UV_RUNNER_CONTENT)
        uv_runner.chmod(0o755)

    plain_runner = runners_dir / "plain_python.sh"
    if not plain_runner.exists():
        plain_runner.write_text(PLAIN_PYTHON_CONTENT)
        plain_runner.chmod(0o755)


def detect_run_family(pkg_dir: Path) -> str:
    """Detect the run family based on what's in pkg_dir."""
    if (pkg_dir / ".venv").exists():
        return "uv_runner"
    return "plain_python"


def make_immutable(path: Path) -> None:
    """Make path recursively read-only."""
    subprocess.run(["chmod", "-R", "a-w", str(path)], check=True)


def make_writable(path: Path) -> None:
    """Make path recursively user-writable (for purge)."""
    subprocess.run(["chmod", "-R", "u+w", str(path)], check=True)


def ship_package(root: Path, app_name: str, version: str, python: str | None = None) -> None:
    """
    Install app_name==version into packages/{version}/.venv using uv pip install.
    Makes the package directory immutable after install.

    Args:
        python: Optional Python version (e.g., "3.11", "3.12").
                If specified, uv will create a venv with that version.
    """
    paths = CooperPaths(root)
    pkg_dir = paths.pkg_dir(app_name, version)

    if pkg_dir.exists():
        raise CooperError(f"{app_name}=={version} already shipped")

    pkg_dir.mkdir(parents=True)

    venv_dir = pkg_dir / ".venv"

    # Create the venv
    venv_cmd = ["uv", "venv", str(venv_dir)]
    if python:
        venv_cmd.extend(["--python", python])
    result = subprocess.run(
        venv_cmd,
        capture_output=True,
    )
    if result.returncode != 0:
        shutil.rmtree(pkg_dir)
        raise CooperError(
            f"uv venv failed for {app_name}=={version}:\n{result.stderr.decode()}"
        )

    # Install the package into the venv
    pip_cmd = ["uv", "pip", "install", "-p", str(venv_dir), f"{app_name}=={version}"]
    result = subprocess.run(
        pip_cmd,
        capture_output=True,
    )
    if result.returncode != 0:
        shutil.rmtree(pkg_dir)
        raise CooperError(
            f"uv pip install failed for {app_name}=={version}:\n{result.stderr.decode()}"
        )

    # Compile Python files
    result = subprocess.run(
        ["python", "-m", "compileall", str(pkg_dir), "-q"],
        capture_output=True,
    )
    if result.returncode != 0:
        make_writable(pkg_dir)
        shutil.rmtree(pkg_dir)
        raise CooperError(
            f"compileall failed for {app_name}=={version}:\n{result.stderr.decode()}"
        )

    # Write run_family if not set
    run_family_file = paths.run_family_file(app_name)
    if not run_family_file.exists():
        family = detect_run_family(pkg_dir)
        run_family_file.write_text(family)

    # Extract and store Python version from venv
    pyvenv_cfg = venv_dir / "pyvenv.cfg"
    if pyvenv_cfg.exists():
        for line in pyvenv_cfg.read_text().splitlines():
            if line.startswith("version_info = "):
                python_version = line.split("=", 1)[1].strip()
                (pkg_dir / ".python-version").write_text(python_version)
                break

    make_immutable(pkg_dir)


def get_active_version(root: Path, app_name: str, persona_name: str) -> str:
    """
    Get the active version for a persona.
    Checks persona .app_version first, then app-level .app_version.
    Raises CooperError if neither exists.
    """
    paths = CooperPaths(root)

    persona_ver_file = paths.persona_version_file(app_name, persona_name)
    if persona_ver_file.exists():
        return persona_ver_file.read_text().strip()

    app_ver_file = paths.app_version_file(app_name)
    if app_ver_file.exists():
        return app_ver_file.read_text().strip()

    raise CooperError(
        f"no active version set for {app_name}/{persona_name} — "
        f"run `cooper activate {app_name}/{persona_name} --version <ver>`"
    )
