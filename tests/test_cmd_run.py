import os
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from typer.testing import CliRunner

from cooper.config import CooperPaths
from cooper.main import app

runner = CliRunner()


def setup_runnable(root: Path, app_name: str, persona: str, version: str):
    paths = CooperPaths(root)
    paths.persona_dir(app_name, persona).mkdir(parents=True)
    paths.app_version_file(app_name).write_text(version)
    binary = paths.pkg_dir(app_name, version) / ".venv" / "bin" / app_name
    binary.parent.mkdir(parents=True)
    binary.write_text("#!/bin/bash\nexec echo hello\n")
    binary.chmod(0o755)
    return paths, binary


# ---------------------------------------------------------------------------

def test_run_success(cooper_root):
    paths, binary = setup_runnable(cooper_root, "myapp", "SvcA", "1.0.0")

    captured_args = {}

    def fake_execve(path, args, env):
        captured_args["path"] = path
        captured_args["args"] = args
        captured_args["env"] = env

    with patch("cooper.commands.run.os.execve", side_effect=fake_execve):
        result = runner.invoke(app, ["run", "myapp/SvcA"])

    assert captured_args["path"] == str(binary)
    assert captured_args["env"]["APP_NAME"] == "myapp"
    assert "APP_CONFIG_DIR" in captured_args["env"]


def test_run_with_extra_args(cooper_root):
    paths, binary = setup_runnable(cooper_root, "myapp", "SvcA", "1.0.0")
    captured = {}

    def fake_execve(path, args, env):
        captured["args"] = args

    with patch("cooper.commands.run.os.execve", side_effect=fake_execve):
        result = runner.invoke(app, ["run", "myapp/SvcA", "--port", "8080"])

    assert "--port" in captured["args"]
    assert "8080" in captured["args"]


def test_run_binary_not_found(cooper_root):
    paths = CooperPaths(cooper_root)
    paths.persona_dir("myapp", "SvcA").mkdir(parents=True)
    paths.app_version_file("myapp").write_text("1.0.0")
    # Don't create binary

    result = runner.invoke(app, ["run", "myapp/SvcA"])
    assert result.exit_code == 1
    assert ("binary" in result.output and "not found" in result.output) or "no binaries found" in result.output


def test_run_persona_not_found(cooper_root):
    result = runner.invoke(app, ["run", "myapp/SvcA"])
    assert result.exit_code == 1


def test_run_no_active_version(cooper_root):
    paths = CooperPaths(cooper_root)
    paths.persona_dir("myapp", "SvcA").mkdir(parents=True)
    # No version file

    result = runner.invoke(app, ["run", "myapp/SvcA"])
    assert result.exit_code == 1
    assert "no active version" in result.output
