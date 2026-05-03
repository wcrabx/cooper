import os
import tomllib
from pathlib import Path


def _read_toml_key(path: Path, key: str) -> str | None:
    """Read a single key from a TOML file, returning None if file/key absent."""
    if not path.exists():
        return None
    try:
        with open(path, "rb") as f:
            data = tomllib.load(f)
        return data.get(key)
    except (tomllib.TOMLDecodeError, OSError):
        return None


def get_cooper_root() -> Path:
    """Resolve COOPER_ROOT via priority chain."""
    # 1. Environment variable
    env_val = os.environ.get("COOPER_ROOT")
    if env_val:
        return Path(env_val)

    # 2. ~/.config/cooper/config.toml
    user_cfg = Path.home() / ".config" / "cooper" / "config.toml"
    val = _read_toml_key(user_cfg, "cooper_root")
    if val:
        return Path(val)

    # 3. /etc/cooper/config.toml
    system_cfg = Path("/etc/cooper/config.toml")
    val = _read_toml_key(system_cfg, "cooper_root")
    if val:
        return Path(val)

    # 4. cwd
    return Path.cwd()


def get_config_sources() -> list[tuple[str, str, bool]]:
    """Return the full resolution chain as (label, value, active) tuples.

    Each entry represents one source that was checked, in priority order.
    active=True means this source won and determined the value.
    """
    results: list[tuple[str, str, bool]] = []
    resolved = False

    env_val = os.environ.get("COOPER_ROOT")
    if env_val:
        results.append(("COOPER_ROOT env var", env_val, True))
        resolved = True
    else:
        results.append(("COOPER_ROOT env var", "(not set)", False))

    user_cfg = Path.home() / ".config" / "cooper" / "config.toml"
    if not resolved:
        val = _read_toml_key(user_cfg, "cooper_root")
        if val:
            results.append((str(user_cfg), val, True))
            resolved = True
        else:
            results.append((str(user_cfg), "(not found)", False))
    else:
        results.append((str(user_cfg), "(not checked)", False))

    system_cfg = Path("/etc/cooper/config.toml")
    if not resolved:
        val = _read_toml_key(system_cfg, "cooper_root")
        if val:
            results.append((str(system_cfg), val, True))
            resolved = True
        else:
            results.append((str(system_cfg), "(not found)", False))
    else:
        results.append((str(system_cfg), "(not checked)", False))

    if not resolved:
        results.append(("default (cwd)", str(Path.cwd()), True))

    return results


class CooperPaths:
    """Paths helper for a given COOPER_ROOT."""

    def __init__(self, root: Path) -> None:
        self.root = root

    @property
    def apps_dir(self) -> Path:
        return self.root / "apps"

    @property
    def runners_dir(self) -> Path:
        return self.root / "runners"

    def app_dir(self, app: str) -> Path:
        return self.root / "apps" / app

    def packages_dir(self, app: str) -> Path:
        return self.root / "apps" / app / "packages"

    def pkg_dir(self, app: str, version: str) -> Path:
        return self.root / "apps" / app / "packages" / version

    def config_git(self, app: str) -> Path:
        return self.root / "apps" / app / ".config.git"

    def personas_dir(self, app: str) -> Path:
        return self.root / "apps" / app / "personas"

    def persona_dir(self, app: str, persona: str) -> Path:
        return self.root / "apps" / app / "personas" / persona

    def app_version_file(self, app: str) -> Path:
        return self.root / "apps" / app / ".app_version"

    def persona_version_file(self, app: str, persona: str) -> Path:
        return self.root / "apps" / app / "personas" / persona / ".app_version"

    def run_family_file(self, app: str) -> Path:
        return self.root / "apps" / app / ".run_family"

    def app_properties(self, app: str, persona: str) -> Path:
        return self.root / "apps" / app / "personas" / persona / "app.properties"
