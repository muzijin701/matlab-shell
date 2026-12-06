---
status: accepted
---

# Make `matlab-shell` TUI-Only and Focus on Standalone Distribution

[简体中文](0006-tui-only-and-standalone-distribution.md)

`matlab-shell` drops **One-Shot Execution** (`msh <script.m>`, `-c`, `-i`), legacy plain-line REPL test branches, and global Python package installs (`uv tool`, `pipx`, `pip`). The application now opens the single-terminal TUI exclusively (requiring a TTY) while retaining `--version`, `--help`, and transient session-launch overrides (`--attach`, `--cd`, `--matlab-root`, `--figure` / `--no-figure`), and distributes only through standalone release archives, package managers (Scoop, Homebrew), one-line install scripts, and local source development (`uv run`).

## Considered Options

- **Retaining One-Shot Execution (`msh <script.m>`, `msh -c`, `msh -i`)**: Previously chosen in [ADR-0004](0004-keep-interactive-panes-in-one-terminal.en.md), but duplicates MATLAB's own `matlab -batch` for non-interactive scripts and CI pipelines while forcing a dual CLI/TUI entrypoint, runner code, and documentation. Deliberate trade-off: `matlab -batch` cannot attach to an open **Shared Session**, so dropping `-c` also gives up `msh --attach -c "..."` one-off command injection from external scripts.
- **Stripping all CLI flags down to `--version` / `--help`**: Rejected because `msh --attach [NAME] [--cd]` avoids the ~3–5s **Managed Session** cold start when connecting directly to an open MATLAB Desktop **Shared Session**, and `--matlab-root` / `--figure` provide low-friction per-launch overrides without editing configuration.
- **Continuing `uv tool` / `pipx` / `pip` global distribution**: Dropped to align with standalone distribution (`seu-lecture-reserve-http`, `wx-mini-video`), avoid user Python-version mismatches against MATLAB Engine compatibility, and keep `site-packages` installs from confusing **Portable Mode** resolution.

## Consequences

- Non-TTY invocations fail fast before initializing the **Data Directory** or launching MATLAB, directing users to MATLAB's built-in `matlab -batch`.
- `runner.py` and internal `PromptDriver` / `panels is None` REPL branches are removed; tests drive `run_repl` or `TerminalPanels` directly.
- Users on architectures without prebuilt release archives run from source via `uv sync` / `uv run msh`.
