import subprocess
from pathlib import Path
from unittest.mock import MagicMock, call, patch

import pytest

from cooper.barrel import (
    detect_run_family,
    ensure_runners,
    get_active_version,
    make_immutable,
    make_writable,
    ship_package,
)
from cooper.config import CooperPaths
from cooper.resolver import CooperError


# ---------------------------------------------------------------------------
# ensure_runners
# ---------------------------------------------------------------------------

def test_ensure_runners_creates_scripts(tmp_path):
    ensure_runners(tmp_path)
    uv = tmp_path / "runners" / "uv_runner.sh"
    plain = tmp_path / "runners" / "plain_python.sh"
    assert uv.exists()
    assert plain.exists()
    assert uv.stat().st_mode & 0o111  # executable
    assert plain.stat().st_mode & 0o111


def test_ensure_runners_idempotent(tmp_path):
    ensure_runners(tmp_path)
    ensure_runners(tmp_path)  # second call should not error
    assert (tmp_path / "runners" / "uv_runner.sh").exists()


def test_ensure_runners_content(tmp_path):
    ensure_runners(tmp_path)
    content = (tmp_path / "runners" / "uv_runner.sh").read_text()
    assert "uv run --no-sync" in content
    content2 = (tmp_path / "runners" / "plain_python.sh").read_text()
    assert "UV_PROJECT_ENVIRONMENT" in content2


# ---------------------------------------------------------------------------
# detect_run_family
# ---------------------------------------------------------------------------

def test_detect_run_family_with_venv(tmp_path):
    venv = tmp_path / ".venv"
    venv.mkdir()
    assert detect_run_family(tmp_path) == "uv_runner"


def test_detect_run_family_without_venv(tmp_path):
    assert detect_run_family(tmp_path) == "plain_python"


# ---------------------------------------------------------------------------
# make_immutable / make_writable
# ---------------------------------------------------------------------------

def test_make_immutable_calls_chmod(tmp_path):
    with patch("subprocess.run") as mock_run:
        mock_run.return_value = MagicMock(returncode=0)
        make_immutable(tmp_path)
        mock_run.assert_called_once_with(
            ["chmod", "-R", "a-w", str(tmp_path)], check=True
        )


def test_make_writable_calls_chmod(tmp_path):
    with patch("subprocess.run") as mock_run:
        mock_run.return_value = MagicMock(returncode=0)
        make_writable(tmp_path)
        mock_run.assert_called_once_with(
            ["chmod", "-R", "u+w", str(tmp_path)], check=True
        )


# ---------------------------------------------------------------------------
# ship_package
# ---------------------------------------------------------------------------

def _make_paths(root: Path, app: str, version: str):
    paths = CooperPaths(root)
    paths.packages_dir(app).mkdir(parents=True, exist_ok=True)
    return paths


def test_ship_package_already_shipped(tmp_path):
    app, version = "myapp", "1.0.0"
    paths = CooperPaths(tmp_path)
    pkg_dir = paths.pkg_dir(app, version)
    pkg_dir.mkdir(parents=True)
    with pytest.raises(CooperError, match="already shipped"):
        ship_package(tmp_path, app, version)


def test_ship_package_success(tmp_path):
    app, version = "myapp", "1.0.0"
    paths = CooperPaths(tmp_path)
    paths.app_dir(app).mkdir(parents=True)

    def fake_run(cmd, capture_output=False, env=None, **kwargs):
        if "uv" in cmd[0]:
            # Create a fake .venv
            pkg_dir = paths.pkg_dir(app, version)
            (pkg_dir / ".venv").mkdir(parents=True, exist_ok=True)
            return MagicMock(returncode=0, stderr=b"")
        if "compileall" in cmd:
            return MagicMock(returncode=0, stderr=b"")
        if "chmod" in cmd[0]:
            return MagicMock(returncode=0)
        return MagicMock(returncode=0, stderr=b"")

    with patch("cooper.barrel.subprocess.run", side_effect=fake_run):
        ship_package(tmp_path, app, version)

    run_family_file = paths.run_family_file(app)
    assert run_family_file.exists()
    assert run_family_file.read_text() == "uv_runner"


def test_ship_package_uv_fail(tmp_path):
    app, version = "myapp", "1.0.0"
    paths = CooperPaths(tmp_path)
    paths.app_dir(app).mkdir(parents=True)

    def fake_run(cmd, capture_output=False, env=None, **kwargs):
        if "uv" in str(cmd[0]):
            return MagicMock(returncode=1, stderr=b"uv error")
        return MagicMock(returncode=0, stderr=b"")

    with patch("cooper.barrel.subprocess.run", side_effect=fake_run):
        with pytest.raises(CooperError, match="uv (venv|pip install) failed"):
            ship_package(tmp_path, app, version)

    # pkg_dir should be cleaned up
    assert not paths.pkg_dir(app, version).exists()


def test_ship_package_compileall_fail(tmp_path):
    app, version = "myapp", "1.0.0"
    paths = CooperPaths(tmp_path)
    paths.app_dir(app).mkdir(parents=True)

    def fake_run(cmd, capture_output=False, env=None, **kwargs):
        if "uv" in str(cmd[0]):
            pkg_dir = paths.pkg_dir(app, version)
            pkg_dir.mkdir(parents=True, exist_ok=True)
            return MagicMock(returncode=0, stderr=b"")
        if "compileall" in str(cmd):
            return MagicMock(returncode=1, stderr=b"compile error")
        if "chmod" in str(cmd[0]):
            return MagicMock(returncode=0)
        return MagicMock(returncode=0, stderr=b"")

    with patch("cooper.barrel.subprocess.run", side_effect=fake_run):
        with pytest.raises(CooperError, match="compileall failed"):
            ship_package(tmp_path, app, version)


def test_ship_package_run_family_already_set(tmp_path):
    app, version = "myapp", "1.0.0"
    paths = CooperPaths(tmp_path)
    paths.app_dir(app).mkdir(parents=True)
    # Pre-set run_family_file
    paths.run_family_file(app).write_text("plain_python")

    def fake_run(cmd, capture_output=False, env=None, **kwargs):
        if "uv" in str(cmd[0]):
            pkg_dir = paths.pkg_dir(app, version)
            pkg_dir.mkdir(parents=True, exist_ok=True)
            return MagicMock(returncode=0, stderr=b"")
        if "compileall" in str(cmd):
            return MagicMock(returncode=0, stderr=b"")
        if "chmod" in str(cmd[0]):
            return MagicMock(returncode=0)
        return MagicMock(returncode=0, stderr=b"")

    with patch("cooper.barrel.subprocess.run", side_effect=fake_run):
        ship_package(tmp_path, app, version)

    # Should not overwrite existing run_family
    assert paths.run_family_file(app).read_text() == "plain_python"


# ---------------------------------------------------------------------------
# get_active_version
# ---------------------------------------------------------------------------

def test_get_active_version_persona_pin(tmp_path):
    paths = CooperPaths(tmp_path)
    paths.persona_dir("app", "svc").mkdir(parents=True)
    paths.persona_version_file("app", "svc").write_text("2.0.0")
    paths.app_version_file("app").write_text("1.0.0")
    assert get_active_version(tmp_path, "app", "svc") == "2.0.0"


def test_get_active_version_app_level(tmp_path):
    paths = CooperPaths(tmp_path)
    paths.persona_dir("app", "svc").mkdir(parents=True)
    paths.app_version_file("app").parent.mkdir(parents=True, exist_ok=True)
    paths.app_version_file("app").write_text("1.0.0")
    assert get_active_version(tmp_path, "app", "svc") == "1.0.0"


def test_get_active_version_neither(tmp_path):
    with pytest.raises(CooperError, match="no active version"):
        get_active_version(tmp_path, "app", "svc")
