from pathlib import Path

import pytest
from typer.testing import CliRunner

from cooper.main import app

runner = CliRunner()


# ---------------------------------------------------------------------------
# config set
# ---------------------------------------------------------------------------

def test_config_set_local(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    result = runner.invoke(app, ["config", "set", "cooper_root=/tmp/test"])
    assert result.exit_code == 0
    assert "cooper_root" in result.output
    cfg = tmp_path / ".cooper.toml"
    assert cfg.exists()
    content = cfg.read_text()
    assert "cooper_root" in content


def test_config_set_user(tmp_path, monkeypatch):
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    result = runner.invoke(app, ["config", "set", "cooper_root=/data/apps", "--user"])
    assert result.exit_code == 0
    cfg = tmp_path / ".config" / "cooper" / "config.toml"
    assert cfg.exists()


def test_config_set_invalid_format(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    result = runner.invoke(app, ["config", "set", "noequals"])
    assert result.exit_code == 1
    assert "invalid format" in result.output


def test_config_set_overwrites(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    runner.invoke(app, ["config", "set", "cooper_root=/first"])
    runner.invoke(app, ["config", "set", "cooper_root=/second"])
    cfg = tmp_path / ".cooper.toml"
    content = cfg.read_text()
    assert "/second" in content
    assert "/first" not in content


# ---------------------------------------------------------------------------
# config get
# ---------------------------------------------------------------------------

def test_config_get_env(monkeypatch, tmp_path):
    monkeypatch.setenv("COOPER_ROOT", str(tmp_path))
    result = runner.invoke(app, ["config", "get", "COOPER_ROOT"])
    assert result.exit_code == 0
    # Normalize output (rich may wrap long paths across lines)
    normalized = "".join(result.output.split())
    assert "COOPER_ROOT" in result.output


def test_config_get_from_user_file(tmp_path, monkeypatch):
    monkeypatch.delenv("COOPER_ROOT", raising=False)
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    cfg = tmp_path / ".config" / "cooper" / "config.toml"
    cfg.parent.mkdir(parents=True)
    cfg.write_text('cooper_root = "/data/from_user"\n')

    result = runner.invoke(app, ["config", "get", "cooper_root"])
    assert result.exit_code == 0
    assert "/data/from_user" in result.output


def test_config_get_not_set(tmp_path, monkeypatch):
    monkeypatch.delenv("COOPER_ROOT", raising=False)
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    result = runner.invoke(app, ["config", "get", "cooper_root"])
    assert result.exit_code == 0
    assert "not set" in result.output


def test_config_get_from_local_file(tmp_path, monkeypatch):
    monkeypatch.delenv("COOPER_ROOT", raising=False)
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    monkeypatch.chdir(tmp_path)
    cfg = tmp_path / ".cooper.toml"
    cfg.write_text('cooper_root = "/from_local"\n')
    result = runner.invoke(app, ["config", "get", "cooper_root"])
    assert result.exit_code == 0
    assert "/from_local" in result.output


# ---------------------------------------------------------------------------
# config list
# ---------------------------------------------------------------------------

def test_config_list_env(monkeypatch, tmp_path):
    monkeypatch.setenv("COOPER_ROOT", str(tmp_path))
    result = runner.invoke(app, ["config", "list"])
    assert result.exit_code == 0
    assert "COOPER_ROOT" in result.output
    assert "env:COOPER_ROOT" in result.output


def test_config_list_user(tmp_path, monkeypatch):
    monkeypatch.delenv("COOPER_ROOT", raising=False)
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    cfg = tmp_path / ".config" / "cooper" / "config.toml"
    cfg.parent.mkdir(parents=True)
    cfg.write_text('cooper_root = "/user_root"\n')
    result = runner.invoke(app, ["config", "list"])
    assert result.exit_code == 0
    assert "/user_root" in result.output


def test_config_list_default_cwd(tmp_path, monkeypatch):
    monkeypatch.delenv("COOPER_ROOT", raising=False)
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    import cooper.commands.config as cfg_mod
    monkeypatch.setattr(cfg_mod, "_read_toml", lambda path: {})
    result = runner.invoke(app, ["config", "list"])
    assert result.exit_code == 0
    assert "cwd" in result.output or "COOPER_ROOT" in result.output


def test_config_list_system(tmp_path, monkeypatch):
    monkeypatch.delenv("COOPER_ROOT", raising=False)
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    import cooper.commands.config as cfg_mod

    call_count = {"n": 0}

    def mock_read_toml(path):
        call_count["n"] += 1
        if str(path) == "/etc/cooper/config.toml":
            return {"cooper_root": "/sys_root"}
        return {}

    monkeypatch.setattr(cfg_mod, "_read_toml", mock_read_toml)
    result = runner.invoke(app, ["config", "list"])
    assert result.exit_code == 0
    assert "/sys_root" in result.output


def test_config_set_system(tmp_path, monkeypatch):
    """Test --system flag selects /etc/cooper/config.toml."""
    import cooper.commands.config as cfg_mod

    written = {}

    def mock_write(path, data):
        written["path"] = str(path)
        written["data"] = data

    monkeypatch.setattr(cfg_mod, "_write_toml", mock_write)
    monkeypatch.setattr(cfg_mod, "_read_toml", lambda path: {})

    result = runner.invoke(app, ["config", "set", "cooper_root=/sys", "--system"])
    assert result.exit_code == 0
    assert written["path"] == "/etc/cooper/config.toml"


def test_write_toml_non_string_value(tmp_path):
    """Test _write_toml handles non-string (int) values."""
    from cooper.commands.config import _write_toml
    cfg_file = tmp_path / "test.toml"
    _write_toml(cfg_file, {"port": 8080, "name": "test"})
    content = cfg_file.read_text()
    assert "port = 8080" in content
    assert 'name = "test"' in content


def test_config_get_exception_in_getter(monkeypatch, tmp_path):
    """Test that exception in a getter is caught and skipped."""
    import cooper.commands.config as cfg_mod

    monkeypatch.delenv("COOPER_ROOT", raising=False)
    monkeypatch.setattr(Path, "home", lambda: tmp_path)

    # Make _read_toml raise for the user config, return value for local
    call_count = {"n": 0}

    def mock_read_toml(path):
        call_count["n"] += 1
        if "config" in str(path):
            raise OSError("permission denied")
        return {"cooper_root": "/local_root"}

    monkeypatch.setattr(cfg_mod, "_read_toml", mock_read_toml)
    result = runner.invoke(app, ["config", "get", "cooper_root"])
    assert result.exit_code == 0
