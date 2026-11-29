[中文](README.md)

# matlab-shell (`msh`)

An interactive terminal MATLAB CLI built with `uv` and Python. Drive a local MATLAB installation directly from Windows Terminal, macOS Terminal, or Linux shells with an interactive `>>` prompt and One-Shot Execution—without launching the heavy MATLAB Desktop GUI.

See the **[User Guide](docs/user-guide.en.md)** ([中文指南](docs/user-guide.md)) for full instructions and troubleshooting.

## Prerequisites

- A local licensed **MATLAB R2023b or later** installation (currently verified on **Windows + MATLAB R2026a**; **R2023b–R2025b** and Linux / macOS are experimental based on the same engine layout and have not yet been tested on real installations)
- For source / Python toolchain installs, match Python to your MATLAB release (`R2023b–R2024a`: up to **3.11**; `R2024b–R2025b`: up to **3.12**; `R2026a`: **3.11–3.13**; **3.11** recommended across all releases) with [`uv`](https://docs.astral.sh/uv/); standalone release archives bundle Python 3.11 so end users need no Python installation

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

Download the archive for your OS/architecture from [Releases](https://github.com/muzijin701/matlab-shell/releases) (prebuilt binaries cover `windows-x86_64`, `linux-x86_64`, and `macos-arm64`; other architectures can install via `uv tool` / `pipx` below), extract it, and add the extracted folder to `PATH`.

### 4. Python Package Managers

```powershell
uv tool install --python 3.11 git+https://github.com/muzijin701/matlab-shell.git
# Or via pipx / pip
pipx install --python 3.11 git+https://github.com/muzijin701/matlab-shell.git
```

## Usage

```powershell
# Open the interactive terminal workspace (starts a Managed Session synced to CWD)
msh

# One-Shot Execution (pipe-safe stdout; diagnostics go to stderr)
msh demo.m
msh -c "disp(1 + 1)"

# Run a script and stay in the interactive workspace with Variables preserved
msh -i demo.m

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
- **Meta-Commands & Intercepted Commands**: `.help`, `.sessions`, `.attach [name]`, `.vars`, `.open <path>`, `.save`, `.close`, `.info`, `.exit`; standalone `clc` clears the local Command Area (and forwards `clc` to a Shared Session's MATLAB Desktop), while `exit` / `quit` exit or detach cleanly.
- **History, interruption, and theme toggle.** Press `Up` or `Ctrl+R` to recall commands across sessions. Click `Interrupt` or press `Ctrl+C` in the Command Area to interrupt a running evaluation. Press `Ctrl+D` at an empty prompt or enter `exit` to leave. Click `Auto` / `Light` / `Dark` on the status bar to switch appearance anytime.

## Optional Configuration (`config.toml`)

Works with zero configuration. To persist defaults, create `config.toml` in your OS config directory (Windows: `%APPDATA%\matlab-shell\config.toml`; macOS: `~/Library/Application Support/matlab-shell/config.toml`; Linux: `~/.config/matlab-shell/config.toml`):

```toml
matlab_root = "C:\\Program Files\\MATLAB\\R2026a"
editing_mode = "emacs" # or "vi"
no_figure = false
theme = "system" # "system" (auto-detect, default), "light", or "dark"
```

Discovery precedence: `--matlab-root` > `MATLAB_SHELL_ROOT` / `MATLAB_ROOT` > `config.toml` > `PATH` > OS default install directories / Windows registry.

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
