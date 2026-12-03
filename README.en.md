[中文](README.md)

# matlab-shell (`msh`)

An interactive terminal MATLAB workspace (TUI) built with `uv` and Python. Drive a local MATLAB installation directly from Windows Terminal, macOS Terminal, or Linux shells with an interactive `>>` prompt—without launching the heavy MATLAB Desktop GUI.

See the **[User Guide](docs/user-guide.en.md)** ([中文指南](docs/user-guide.md)) for full instructions and troubleshooting.

## Prerequisites

- A local licensed **MATLAB R2023b or later** installation (currently verified on **Windows + MATLAB R2026a**; **R2023b–R2025b** and Linux / macOS are experimental based on the same engine layout and have not yet been tested on real installations)
- For source development, match Python to your MATLAB release (`R2023b–R2024a`: up to **3.11**; `R2024b–R2025b`: up to **3.12**; `R2026a`: **3.11–3.13**; **3.11** recommended across all releases) with [`uv`](https://docs.astral.sh/uv/); standalone release archives bundle Python 3.11 so end users need no Python installation

## Installation

### 1. Package Managers (Recommended)

- **Windows (Scoop)**:
  ```powershell
  scoop bucket add muzijin701 https://github.com/muzijin701/scoop-bucket
  scoop install muzijin701/matlab-shell
  ```
- **macOS / Linux (Homebrew)**:
  ```sh
  brew tap muzijin701/tap
  brew install matlab-shell
  ```

### 2. One-Line Install Scripts

- **Windows (PowerShell)**:
  ```powershell
  irm https://raw.githubusercontent.com/muzijin701/matlab-shell/main/install.ps1 | iex
  ```
- **macOS / Linux**:
  ```sh
  curl -fsSL https://raw.githubusercontent.com/muzijin701/matlab-shell/main/install.sh | sh
  ```

### 3. GitHub Releases Standalone Archive

Download the archive for your OS/architecture from [Releases](https://github.com/muzijin701/matlab-shell/releases) (prebuilt binaries cover `windows-x86_64`, `linux-x86_64`, and `macos-arm64`; other architectures can run from source), extract it, and add the extracted folder to `PATH`.

### 4. Run from Source

```powershell
git clone https://github.com/muzijin701/matlab-shell.git
cd matlab-shell
uv sync
uv run msh
```

`msh` provides the interactive terminal UI only and requires a real terminal. For non-interactive scripts, use MATLAB's built-in `matlab -batch`.

## Usage

```powershell
# Open the interactive terminal workspace (starts a Managed Session synced to CWD)
msh

# Attach to an existing Shared Session (run `matlab.engine.shareEngine` in MATLAB first)
msh --attach
msh --attach MySession --cd

# Override MATLAB root or control native Figure windows
msh --matlab-root "C:\Program Files\MATLAB\R2026a" --no-figure
msh --figure
```

### Interactive Features

- **Single-terminal workspace.** Browse Files and Workspace with the mouse. Double-click a variable to inspect it. Scroll Command Output with the wheel or `PageUp` / `PageDown`. In narrow terminals, switch the sidebar with the clickable `Files | Workspace` tabs.
- **Built-in editor.** Double-click an existing text file (up to 2 MB) or use `.open` (supports unquoted path completion). A dedicated toolbar provides `Save`, `Find`, `Edit ▾`, and `Close` buttons alongside `micro`-style single-file shortcuts (`Ctrl+S`/`Q`/`W`/`Z`/`Y`/`X`/`C`/`V`/`A`/`F`/`N`/`P`/`K`/`D`/`L`, `Alt+Up`/`Down`, `Alt+/` comment toggle, `Ctrl+Home`/`End`). Dual Light/Dark MATLAB syntax highlighting covers `.m` files, Command Input, and submitted commands. Saving preserves encoding and line endings.
- **Multiline Auto-Continuation**: Automatically switches to `... ` on unclosed brackets, trailing `...`, or unmatched block keywords (`if`, `for`, `while`, `switch`, `try`, `function`, `classdef`) missing `end`; press `Alt+Enter` for manual newlines.
- **Tiered Tab Completion**: `.`-prefixed Meta-Commands, local paths inside quotes, after `.open`, or after `!`, and Workspace variables + local `.m` script names + common keywords, automatically following `cd` changes.
- **Meta-Commands & Intercepted Commands**: `.help`, `.sessions`, `.attach [name]`, `.vars`, `.open <path>`, `.save`, `.close`, `.info` (includes Data Dir, Config, and Log paths), `.exit`; standalone `clc` clears the local Command Area (and forwards `clc` to a Shared Session's MATLAB Desktop), while `exit` / `quit` exit or detach cleanly.
- **History, interruption, and theme toggle.** Press `Up` or `Ctrl+R` to recall commands across sessions. Click `Interrupt` or press `Ctrl+C` in the Command Area to interrupt a running evaluation. Press `Ctrl+D` at an empty prompt or enter `exit` to leave. Click `Auto` / `Light` / `Dark` on the status bar to switch appearance anytime.

## Data Directory, Configuration & Logging

`matlab-shell` separates its read-only **Program Directory** from user data and auto-creates `config.json` and Command History on first launch (`config.toml` and `appearance.json` are no longer used):

- **Portable Mode (first priority)**: Standalone GitHub Releases archives ship an empty `data/` folder next to the executables for self-contained portable use. Its presence locks the application to Portable Mode: if it is unsafe or not writable, startup fails rather than falling back to the home directory. Source checkouts can also opt into Portable Mode by creating `<repo_root>/data/`.
- **Installed Mode**: Scoop, Homebrew, and one-line install scripts strip `data/` (installing binaries into `%LOCALAPPDATA%\Programs\matlab-shell` on Windows or `~/.local/share/matlab-shell` with symlinks in `~/.local/bin` on macOS / Linux) and store all user data in `~/.matlab-shell` (Windows: `%USERPROFILE%\.matlab-shell`).

> [!NOTE]
> Upgrading from `<= 0.2.1`: legacy `config.toml`, `appearance.json`, and old OS standard folders (`%APPDATA%\matlab-shell`, `%LOCALAPPDATA%\matlab-shell`, `~/Library/Application Support/matlab-shell`, `~/.config/matlab-shell`, `~/.local/share/matlab-shell`) are **not** migrated automatically. On Windows, if you previously ran the old `install.ps1`, manually remove the old `%LOCALAPPDATA%\matlab-shell\bin` entry from User `PATH` and delete the old folder so `msh` resolves to the new installation.

Configuration example (all fields are optional; toggling the theme in the status bar saves `ui.theme` automatically):

```json
{
  "version": 1,
  "matlab": {
    "root": "C:\\Program Files\\MATLAB\\R2026a",
    "no_figure": false
  },
  "ui": {
    "theme": "system",
    "editing_mode": "emacs"
  },
  "logging": {
    "level": "info"
  }
}
```

MATLAB discovery order: `--matlab-root` > `MATLAB_SHELL_ROOT` / `MATLAB_ROOT` > `config.json` (`matlab.root`) > `PATH` > OS default install directories / Windows registry. Diagnostic logs are written strictly to `<Data Directory>/logs/app.log` (rotating at 1 MiB to a single `app.log.prev`, configurable via `logging.level` or `MATLAB_SHELL_LOG_LEVEL` as `debug`/`info`/`warning`/`error`), never to stdout/stderr, and never record MATLAB code, evaluation output, Workspace values, or Editor Pane contents.

## Development & Building

```powershell
uv sync
uv run pytest -m "not matlab" -v
uv run pytest -m matlab -v           # requires local MATLAB R2023b+
uv run python scripts/build_release.py
```

## Conventions

- Domain terminology and architecture decisions live in [`GLOSSARY.md`](GLOSSARY.md) and `docs/adr/`.
- Issue tracking and agent workflow rules live in [`AGENTS.md`](AGENTS.md) and `docs/agents/`.
