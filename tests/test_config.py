import os
import tomllib
from pathlib import Path

import pytest

from cooper.config import CooperPaths, get_config_sources, get_cooper_root


# ---------------------------------------------------------------------------
# get_cooper_root
# ---------------------------------------------------------------------------

def test_get_cooper_root_env(monkeypatch, tmp_path):
    monkeypatch.setenv("COOPER_ROOT", str(tmp_path))
    assert get_cooper_root() == tmp_path


def test_get_cooper_root_user_config(monkeypatch, tmp_path):
    monkeypatch.delenv("COOPER_ROOT", raising=False)
    cfg_dir = tmp_path / ".config" / "cooper"
    cfg_dir.mkdir(parents=True)
    cfg_file = cfg_dir / "config.toml"
    cfg_file.write_text(f'cooper_root = "/tmp/from_user_cfg"\n')
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    assert get_cooper_root() == Path("/tmp/from_user_cfg")


def test_get_cooper_root_system_config(monkeypatch, tmp_path):
    monkeypatch.delenv("COOPER_ROOT", raising=False)
    # Ensure user config doesn't exist
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    # Patch /etc/cooper/config.toml by monkey-patching the module's Path reference
    etc_cfg = tmp_path / "etc_cooper" / "config.toml"
    etc_cfg.parent.mkdir(parents=True)
    etc_cfg.write_text(f'cooper_root = "/tmp/from_system_cfg"\n')

    import cooper.config as cfg_module
    original = cfg_module._read_toml_key

    def mock_read(path, key):
        if str(path) == "/etc/cooper/config.toml":
            return "/tmp/from_system_cfg"
        return original(path, key)

    monkeypatch.setattr(cfg_module, "_read_toml_key", mock_read)
    assert get_cooper_root() == Path("/tmp/from_system_cfg")


def test_get_cooper_root_cwd(monkeypatch, tmp_path):
    monkeypatch.delenv("COOPER_ROOT", raising=False)
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    # Ensure neither user nor system config exist
    import cooper.config as cfg_module
    monkeypatch.setattr(cfg_module, "_read_toml_key", lambda path, key: None)
    assert get_cooper_root() == Path.cwd()


def test_read_toml_key_missing_file(tmp_path):
    from cooper.config import _read_toml_key
    result = _read_toml_key(tmp_path / "nonexistent.toml", "key")
    assert result is None


def test_read_toml_key_bad_toml(tmp_path):
    from cooper.config import _read_toml_key
    bad = tmp_path / "bad.toml"
    bad.write_text("not valid toml ][")
    result = _read_toml_key(bad, "key")
    assert result is None


def test_read_toml_key_missing_key(tmp_path):
    from cooper.config import _read_toml_key
    f = tmp_path / "cfg.toml"
    f.write_text("other_key = 'value'\n")
    result = _read_toml_key(f, "cooper_root")
    assert result is None


# ---------------------------------------------------------------------------
# get_config_sources
# ---------------------------------------------------------------------------

def test_get_config_sources_env(monkeypatch, tmp_path):
    monkeypatch.setenv("COOPER_ROOT", str(tmp_path))
    sources = get_config_sources()
    # env active, user+system marked not-checked
    assert len(sources) == 3
    label, value, active = sources[0]
    assert "COOPER_ROOT env var" in label
    assert str(tmp_path) == value
    assert active is True
    assert sources[1][1] == "(not checked)"
    assert sources[2][1] == "(not checked)"


def test_get_config_sources_user_config(monkeypatch, tmp_path):
    monkeypatch.delenv("COOPER_ROOT", raising=False)
    cfg_dir = tmp_path / ".config" / "cooper"
    cfg_dir.mkdir(parents=True)
    (cfg_dir / "config.toml").write_text('cooper_root = "/tmp/user"\n')
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    sources = get_config_sources()
    # env not set, user config active
    assert sources[0][2] is False   # env not set
    assert sources[1][2] is True    # user config active
    assert "/tmp/user" in sources[1][1]
    assert sources[2][1] == "(not checked)"


def test_get_config_sources_system_config(monkeypatch, tmp_path):
    monkeypatch.delenv("COOPER_ROOT", raising=False)
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    import cooper.config as cfg_module

    def mock_read(path, key):
        if str(path) == "/etc/cooper/config.toml":
            return "/tmp/sys"
        return None

    monkeypatch.setattr(cfg_module, "_read_toml_key", mock_read)
    sources = get_config_sources()
    # env not set, user not found, system active
    assert sources[0][2] is False
    assert sources[1][2] is False
    assert sources[2][2] is True
    assert "/tmp/sys" in sources[2][1]


def test_get_config_sources_default_cwd(monkeypatch, tmp_path):
    monkeypatch.delenv("COOPER_ROOT", raising=False)
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    import cooper.config as cfg_module
    monkeypatch.setattr(cfg_module, "_read_toml_key", lambda path, key: None)
    sources = get_config_sources()
    # all config files not found, default cwd is last entry and active
    assert len(sources) == 4
    label, value, active = sources[3]
    assert "default" in label
    assert active is True


# ---------------------------------------------------------------------------
# CooperPaths
# ---------------------------------------------------------------------------

def test_cooper_paths(tmp_path):
    p = CooperPaths(tmp_path)
    assert p.apps_dir == tmp_path / "apps"
    assert p.runners_dir == tmp_path / "runners"
    assert p.app_dir("myapp") == tmp_path / "apps" / "myapp"
    assert p.packages_dir("myapp") == tmp_path / "apps" / "myapp" / "packages"
    assert p.pkg_dir("myapp", "1.0.0") == tmp_path / "apps" / "myapp" / "packages" / "1.0.0"
    assert p.config_git("myapp") == tmp_path / "apps" / "myapp" / ".config.git"
    assert p.personas_dir("myapp") == tmp_path / "apps" / "myapp" / "personas"
    assert p.persona_dir("myapp", "svc") == tmp_path / "apps" / "myapp" / "personas" / "svc"
    assert p.app_version_file("myapp") == tmp_path / "apps" / "myapp" / ".app_version"
    assert p.persona_version_file("myapp", "svc") == tmp_path / "apps" / "myapp" / "personas" / "svc" / ".app_version"
    assert p.run_family_file("myapp") == tmp_path / "apps" / "myapp" / ".run_family"
    assert p.app_properties("myapp", "svc") == tmp_path / "apps" / "myapp" / "personas" / "svc" / "app.properties"
