---
status: superseded
superseded_by: 0009-single-user-data-dir-and-config-v2.en.md
---

# Use a Two-Tier Data Directory, Single `config.json`, and File-Only Rotating Logs

[简体中文](0007-two-tier-data-dir-single-config-and-file-logging.md)

`matlab-shell` replaces OS-specific split config/data directories (`%APPDATA%`, `%LOCALAPPDATA%`, `~/Library/Application Support`, `XDG_*`) with a single two-tier **Data Directory** (**Portable Mode** `<Program Directory>/data` → **Installed Mode** `~/.matlab-shell`), consolidates `config.toml` and `appearance.json` into a single versioned `config.json` (`version: 1`), and adds file-only rotating diagnostics under `<Data Directory>/logs/app.log`.

## Considered Options

- **OS-standard directories with automatic legacy migration**: Rejected because splitting `config.toml` and `history.txt` / `appearance.json` across OS locations complicates user backups and portable USB/archive deployments, whereas sibling tools (`seu-lecture-reserve-http`, `wx-mini-video`) standardize on `data/` vs `~/.<app>` and treat legacy layout replacement cleanly without migration code.
- **Keeping `config.toml` with a third-party TOML writer (`tomlkit`) or adding `pydantic`**: Rejected because `tomllib` in the standard library is read-only, adding `tomlkit` or `pydantic` (`pydantic-core`) increases PyInstaller bundle size and cold-start overhead for a small schema, and `json` + `dataclasses` handles strict duplicate/unknown-key validation and atomic theme write-back with zero extra dependencies.
- **Third-party logging (`loguru`, `structlog`) or terminal stderr logging**: Rejected because terminal stderr output corrupts `prompt_toolkit` full-screen rendering and extra logging dependencies add packaging weight; Python's standard `logging` with a lazy, symlink-safe single-backup `.prev` handler (`1 MiB` limit) keeps footprint minimal.

## Consequences

- If neither writable `<Program Directory>/data` nor writable `~/.matlab-shell` is available, `matlab-shell` fails fast instead of falling back to OS standard paths. Non-frozen source checkouts only enter **Portable Mode** when `pyproject.toml` is present (and never from `site-packages`).
- Standalone release archives ship an empty `data/` folder so unpacked usage defaults to **Portable Mode**; `install.ps1`, `install.sh`, Scoop, and Homebrew remove `data/` during installation so installed binaries separate the **Program Directory** from `~/.matlab-shell`.
- `config.json` (`matlab`, `ui`, `logging` groups) is auto-created on first run, fails fast without overwriting if corrupt, and is atomically updated when toggling theme in the TUI. Old `config.toml` and `appearance.json` files are ignored without automatic migration.
- Logs never write to `stdout`/`stderr` and never record user MATLAB code, evaluation output, **Workspace** variable values, or **Editor Pane** file contents.
