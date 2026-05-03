This is the **Master Blueprint for Project Cooper**. It defines the organizational structure, the technical engine, and the operational lifecycle.

---

## 1. Physical Layout (The Filesystem)
The root directory (e.g., `~/apps/myapp`) is a self-contained ecosystem. No external dependencies or databases are required.

```text
/myapp/
├── .config.git/          # Bare Git Repo (The Source of Truth)
├── .cooper_state.json    # Local tracking of active links (Doctor's Log)
├── packages/             # The "Barrel Room" (Immutable Code)
│   ├── 1.0/
│   └── 1.1/
└── EUR-Pricer/           # The "Desk" (Persona Runtime)
    ├── bin/              # Symlink to /packages/X.X/
    ├── configs/          # Baked property files
    └── logs/             # Persona-specific output
```

---

## 2. The Core Components

### A. The Barrel Manager (Code)
Handles the storage of immutable binaries. 
*   **Immutability:** Once a directory is created in `/packages`, it is never modified.
*   **Version Tracking:** Managed via simple directory naming.

### B. The Plumbing Engine (Config)
The engine manages a Bare Git repository using low-level commands to avoid a working directory.
*   **`main` branch:** Global defaults (`base.props`).
*   **`<persona>` branches:** Individual desk overrides (`persona.props`).
*   **The "Bake":** A merge operation that stacks `base.props` + `persona.props` into a single `app.properties` file.

### C. The Linker (Activation)
The orchestration layer that connects a specific **Barrel** to a specific **Persona Branch**.

---

## 3. Operational Lifecycle (The Commands)

### Phase I: Ingestion (Shipping)
When new code or global settings arrive.
*   **Code:** `cooper ship myapp 1.1 --path ./build`
    *   Creates `/packages/1.1/` and copies the artifact.
*   **Global Config:** `cooper ship myapp 1.1 --config base.props`
    *   Plumbing: Commits `base.props` to the `main` branch.

### Phase II: Onboarding (Personas)
Establishing a new desk.
*   **Action:** `cooper onboard EUR-Pricer --config eur.props`
    *   Plumbing: Forks `EUR-Pricer` branch from `main`.
    *   Plumbing: Commits `eur.props` to the new branch.

### Phase III: Deployment (Activation)
Bringing the desk to life.
*   **Action:** `cooper activate EUR-Pricer --version 1.1`
    *   Linker: Points `/EUR-Pricer/bin` -> `/packages/1.1/`.
    *   Plumbing: Extracts and merges `base.props` and `persona.props`.
    *   Output: Writes `/EUR-Pricer/configs/app.properties`.

### Phase IV: Emergency Response (Rollback)
Surgical recovery from failures.
*   **Code Rollback:** `cooper rollback EUR-Pricer code`
    *   Linker: Points `/EUR-Pricer/bin` to the *previous* package directory.
*   **Config Rollback:** `cooper rollback EUR-Pricer config`
    *   Plumbing: Identifies `HEAD~1`, creates a **Forward-Reverting Commit**, and triggers a **Re-Bake**.

---

## 4. Implementation Requirements (The Developer Brief)

### The "No-Porcelain" Rule
The specialist must use **Git Plumbing only**. The CLI should execute the following logic for any configuration change:
1.  **Hash:** `git hash-object -w <file>` to create the blob.
2.  **Tree:** `git update-index --add --cacheinfo ...` using a temporary `GIT_INDEX_FILE` unique to that persona.
3.  **Commit:** `git commit-tree` to link the new tree to the branch.
4.  **Update:** `git update-ref` to move the branch pointer.

### The "Bake" Priority
The merge logic for `.properties` files must be strictly ordered:
1.  Load `base.props` keys.
2.  Overwrite with `persona.props` keys.
3.  Write out the final file with a header indicating the **Code Version** and **Config Hash** used.

---

## 5. Summary of Roles

| Component | Responsibility | Standard Used |
| :--- | :--- | :--- |
| **Packages** | Immutable binaries | Filesystem |
| **Config Store** | Versioned DNA | Bare Git (Plumbing) |
| **Activation** | Dynamic linking | Symlinks |
| **Audit** | Change history | Git Log |
| **Validation** | Integrity checks | `cooper doctor` |

---
# Define the run area for this specific version
export UV_PROJECT_ENVIRONMENT="-/apps/myapp/1.2.3"

# Run the app pinned to JFrog version 1.2.3
uv run --from myapp@1.2.3 my-cli-entrypoint

# Executed by the Deployer/Cronicle on the target worker
export UV_PROJECT_ENVIRONMENT="-/apps/myapp/1.2.3"

ipt# Force UV to build the environment fully without actually running the app code
uv pip install myapp==1.2.3 --index-url https://jfrog...

# Executed on schedule
export UV_PROJECT_ENVIRONMENT="-/apps/myapp/1.2.3"

# Use --no-sync to ensure UV NEVER tries to talk to JFrog or check for updates
uv run --no-sync my-cli-entrypoint

python -m compileall -/apps/myapp/1.2.3

#!/bin/bash
# Runs script?
APP_NAME=$1
BASE_PATH="-/apps/$APP_NAME/current"

# Auto-detect if it's a 'python -m' or a bin entry point
export APP_DIR=$BASE_PATH
export LOG_DIR="/var/log/$APP_NAME"
export APP_CONFIG_DIR="/etc/$APP_NAME"
export PYTHONDONTWRITEBYTECODE=1

# Execute using the frozen venv
exec $BASE_PATH/bin/uv run --no-sync python -m $APP_NAME
    

---

### Specialist Prompt for the Build:
"Develop a CLI tool named **Cooper** that manages application instances via a local Bare Git repository and immutable binary directories. The tool must support independent versioning of code (directories) and configuration (git branches). Implement a 'Forward-Revert' rollback mechanism that preserves audit history. Ensure all configuration interactions use Git Plumbing to maintain a workspace-free environment, delivering a single baked `.properties` file to each instance's runtime directory."
