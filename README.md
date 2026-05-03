# Cooper

Cooper is an application lifecycle manager that separates immutable code from versioned configuration. It enables safe, auditable deployments where code and config can be independently versioned and rolled back.

## Core Concepts

- **Packages**: Immutable, versioned application binaries installed via `uv pip install`
- **Personas**: Named instances of an application, each with independent configuration
- **Config Git**: A bare Git repository that versions configuration using Git plumbing (no working directory)
- **Baking**: Merging base config + persona-specific config into a single `.app_properties` file

## Installation

```bash
pip install -e .
```

## Quick Start

### 1. Ship (Install Code)

Install a new version of an application:

```bash
cooper ship myapp 1.0.0
```

Optionally include base configuration:

```bash
cooper ship myapp 1.0.0 --config base.props
```

### 2. Onboard (Create Persona)

Create a named instance of the application:

```bash
cooper onboard myapp prod
```

Optionally set persona-specific configuration:

```bash
cooper ship myapp/prod --config prod.props
```

### 3. Activate (Link Code to Config)

Activate a persona with a specific version:

```bash
cooper activate myapp/prod --version 1.0.0
```

This:
- Sets the active version for the persona
- Merges base + persona configuration
- Writes `.app_properties` for the runtime

### 4. Run (Execute)

Run the application:

```bash
cooper run myapp/prod arg1 arg2
```

The runtime:
- Sets `APP_NAME`, `APP_CONFIG_DIR`, and `UV_PROJECT_ENVIRONMENT` env vars
- Uses `uv run --no-sync` to execute (no network calls)
- Passes extra arguments to the application

## Configuration Management

### Base Configuration

Global defaults for an application (stored in Git `main` branch):

```bash
cooper ship myapp 1.0.0 --config base.props
```

Update later without shipping code:

```bash
cooper ship myapp --config base.props
```

### Persona Configuration

Instance-specific overrides (stored in Git persona branch):

```bash
cooper ship myapp/prod --config prod.props
```

Keys in persona config override base config keys. The baked result is written to `.app_properties` at `apps/myapp/personas/prod/app.properties`.

## Version Pinning

By default, all personas use the app-level version:

```bash
cooper activate myapp --version 1.0.0
```

Pin a specific persona to a different version:

```bash
cooper activate myapp/prod --version 1.0.1
```

The `activate` command respects persona pins when updating at the app level:

```bash
# Update all personas, skipping those with persona pins
cooper activate myapp --version 1.0.2

# Update all personas, including pinned ones
cooper activate myapp --version 1.0.2 --include-pinned
```

## Rollback

### Code Rollback

Revert to the previous package version:

```bash
cooper rollback myapp/prod code
```

### Config Rollback

Revert to the previous configuration:

```bash
cooper rollback myapp/prod config
```

Creates a forward-reverting commit (preserves audit history) and re-bakes config.

## Diagnostics

### Explain

Show the current state of an app or persona:

```bash
cooper explain myapp
cooper explain myapp/prod
```

Displays:
- Active version (persona pin or app-level)
- Version source (persona pin vs. app-level default)
- Validity (whether the version directory exists)
- Bake timestamp and config hash

### Doctor

Run health checks:

```bash
cooper doctor
cooper doctor myapp
```

Checks:
- Config Git integrity (git fsck)
- Persona configuration setup
- Active version packages exist
- Package directory permissions (read-only)
- Run family and runner script existence

### Log

Show version history for a persona:

```bash
cooper log myapp/prod
```

### Config / Diff

Inspect configuration:

```bash
# Show current config for a persona
cooper config myapp/prod

# Show diff between two versions
cooper diff myapp/prod --from 1.0.0 --to 1.0.1
```

## Directory Structure

```
apps/
├── myapp/
│   ├── .config.git/           # Bare Git repo (config source of truth)
│   ├── packages/
│   │   ├── 1.0.0/
│   │   │   └── .venv/         # UV virtual environment
│   │   │       ├── bin/
│   │   │       │   └── myapp  # Executable
│   │   │       └── lib/
│   │   └── 1.0.1/
│   ├── personas/
│   │   ├── prod/
│   │   │   └── app.properties # Baked config
│   │   └── staging/
│   └── .app_version           # Active version (app-level)
├── anotherapp/
│   └── ...
└── runners/                   # Runner scripts
    ├── uv_runner.sh
    └── plain_python.sh
```

## Testing

Run the test suite:

```bash
pytest
```

Run a specific test:

```bash
pytest tests/test_cmd_ship.py -xvs
```

## Architecture Notes

### Immutability

Package directories are made read-only (`chmod a-w`) after installation. This ensures that:
- No in-place mutations occur
- Rollback is safe (previous version is unchanged)
- Multiple personas can safely share a version

### Git Plumbing Only

Configuration uses Git plumbing commands (hash-object, update-index, commit-tree, update-ref) rather than porcelain. This avoids needing a working directory and keeps the git repo bare and pure.

### Pre-compilation

After installation, Python bytecode is compiled (`compileall`) to:
- Reduce startup latency at runtime
- Catch syntax errors at ship time
- Simplify `uv run --no-sync` execution

## Commands Summary

| Command | Purpose |
|---------|---------|
| `ship` | Install code + optional config |
| `onboard` | Create a new persona |
| `activate` | Set active version and bake config |
| `run` | Execute the app |
| `rollback` | Revert to previous version/config |
| `rollup` | Show what would be activated |
| `explain` | Show current state details |
| `doctor` | Run health checks |
| `log` | Show version history |
| `config` | Show current configuration |
| `diff` | Compare configurations |
| `purge` | Remove app or version |
