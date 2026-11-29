[中文](user-guide.md)

# matlab-shell (`msh`) User Guide

`matlab-shell` (short command: `msh`) lets you run MATLAB code, browse files, inspect variables, and edit text files right inside your terminal—without launching the full MATLAB Desktop GUI.

---

## 1. Installation & Setup

### 1. Requirements

- A local licensed **MATLAB R2023b or later** installation (verified on **Windows + R2026a**; other releases and macOS / Linux are experimental).
- **No Python installation required** when using the standalone package or installer scripts. Source / Python toolchain installs must match your MATLAB release: **R2023b–R2024a** supports up to Python **3.11**, **R2024b–R2025b** up to **3.12**, and **R2026a** supports **3.11–3.13** (**3.11** is recommended across all releases).

### 2. Install

- **Package Managers (Recommended)**:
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
- **One-Line Install Scripts** (automatically verifies `SHA256SUMS.txt`):
  - **Windows (PowerShell)**:
    ```powershell
    irm https://raw.githubusercontent.com/muzijin701/matlab-shell/main/install.ps1 | iex
    ```
  - **macOS / Linux**:
    ```sh
    curl -fsSL https://raw.githubusercontent.com/muzijin701/matlab-shell/main/install.sh | sh
    ```
  > If you set a custom `MATLAB_SHELL_INSTALL_DIR`, that directory must be empty or contain only a previous `matlab-shell` install; otherwise the installer aborts without deleting anything.
- **Manual Archive**: Download an archive from [Releases](https://github.com/muzijin701/matlab-shell/releases) (`windows-x86_64`, `linux-x86_64`, `macos-arm64`), extract it, and add the folder to `PATH`.
- **Python Toolchain**:
  ```powershell
  uv tool install --python 3.11 git+https://github.com/muzijin701/matlab-shell.git
  # or
  pipx install --python 3.11 git+https://github.com/muzijin701/matlab-shell.git
  ```

### 3. Verify

```powershell
msh --version
```

---

## 2. Getting Started in the Terminal UI

Run `msh` (or `matlab-shell`) in your terminal to open the workspace: **Files** and **Workspace** on the left, and the **Command Area** on the right (in narrow terminals, click the `Files` / `Workspace` tabs at the top of the sidebar to switch). Click any pane to work in it.

### 1. Browse Files & Folders

- Double-click a folder to change directory. Click its arrow to expand or collapse it.
- Running `cd` at the `>>` prompt updates the **Files** pane automatically.

### 2. Inspect Workspace Variables

- The **Workspace** pane lists variables in aligned columns (**Name / Size & Type / Preview**).
- Double-click a variable to print its full value in the Command Area. This preserves `ans`.

### 3. View & Edit Text Files

- Double-click any plain-text file (or enter `.open path` at `>>`) to open the **built-in editor** above the Command Area (opens existing plain-text files up to 2 MB, with high-contrast Light/Dark syntax highlighting up to 128 KB and automatic plain-text fallback above that threshold for responsiveness; binary files are rejected, and UTF-16 files should include a BOM for reliable detection).
- To create a new file, run a shell command with `!` (such as `!touch demo.m`), then open it with `.open`.
- To run a `.m` script, simply type its name (such as `demo`) or `run('demo.m')` at `>>`.

**Common Editor Keys & Toolbar** (`micro`-style single-file shortcuts active only inside the editor):

| Action | Shortcut / Control |
|---|---|
| Save (keeps encoding, BOM, and line endings) | Click `Save`, press `Ctrl+S`, or enter `.save` |
| Close (`●` marks unsaved edits and prompts before closing) | Click `Close`, press `Ctrl+Q` / `Ctrl+W`, or enter `.close` |
| Undo / Redo | Choose `Undo` / `Redo` from `Edit ▾`, or press `Ctrl+Z` / `Ctrl+Y` |
| Copy / Cut / Paste / Select All | Choose from `Edit ▾`, or press `Ctrl+C` / `Ctrl+X` / `Ctrl+V` / `Ctrl+A` |
| Cut whole line / Duplicate line or selection | Press `Ctrl+K` to cut line; press `Ctrl+D` or click `Duplicate` |
| Move lines / Toggle comment | Press `Alt+Up` / `Alt+Down` to move lines; press `Alt+/` or click `Comment` |
| Find & navigate matches | Click `Find` or press `Ctrl+F`; use `Next`/`Prev` or press `Ctrl+N`/`Ctrl+P` even after closing the Find bar (`Esc`) |
| Go to line number | Click `Go to line` in `Edit ▾` or press `Ctrl+L`, enter line number, and press `Enter` |
| Selection, file bounds & indent | Drag with mouse, `Shift+Arrows`, or `Ctrl+Shift+Left/Right`; `Ctrl+Home`/`End`; `Tab` / `Shift+Tab` |
| Return to Command Input | Click the Command Area or press `Esc` (closes menu / clears selection first) |

With the editor open, the Command Area usually occupies 8–16 rows and scrolls in place. In very short terminals, click `Command` or `Editor` to switch between them.

### 4. Command Area Tips

- **Multiline input**: Unclosed brackets, trailing `...`, or open blocks (`if`, `for`, `function`, etc. missing `end`) automatically continue on `Enter` with `... ` in Command Input (submitted commands echo cleanly for easy copying); press `Alt+Enter` for a manual newline.
- **Tab completion**: Press `Tab` to complete dot-commands, paths inside quotes, after `.open`, or after `!`, Workspace variables, local `.m` files, and common keywords.
- **Scroll & history**: Scroll output with the mouse wheel or `PageUp` / `PageDown`; browse past commands with `Up`/`Down` or `Ctrl+R`.
- **Shell commands, clear, interrupt & theme.** Prefix a command with `!` to run it in the shell and type `clc` to clear output. In the Command Area, `Ctrl+C` clears idle input or interrupts an evaluation. Click `Interrupt` in the status bar during a calculation, or click `Auto` / `Light` / `Dark` on the right to switch themes anytime. Enter `exit` or `quit`, or press `Ctrl+D` at an empty prompt to leave.

---

## 3. Common Launch Commands

| Goal | Example | Behavior |
|---|---|---|
| Open interactive UI | `msh` | Starts MATLAB synced to your current terminal folder |
| Run a script and exit | `msh demo.m` | Prints output to `stdout`; great for scripts |
| Run one expression and exit | `msh -c "disp(1 + 1)"` | Ideal for automation and piping (e.g. `> out.txt`) |
| Run a script then stay interactive | `msh -i demo.m` | Keeps variables open in the terminal UI |
| Connect to an open MATLAB | `msh --attach` | Attaches to MATLAB Desktop without cold-start delay |
| Override MATLAB folder | `msh --matlab-root "C:\Program Files\MATLAB\R2026a"` | Uses the specified MATLAB installation |
| Toggle Figure windows | `msh --no-figure` / `msh --figure` | Suppresses or enables native Figure popups |

> Note: Interactive mode requires a real terminal (TTY). In scripts, pipes, or CI, use `msh demo.m` or `msh -c "..."`.

---

## 4. Connecting to an Already-Open MATLAB

To reuse an active MATLAB Desktop workspace without waiting for a new engine startup:

1. In MATLAB Desktop's Command Window, run:
   ```matlab
   matlab.engine.shareEngine
   % Or give it a name:
   matlab.engine.shareEngine('MySession')
   ```
2. Attach from your terminal:
   ```powershell
   msh --attach                 # Connects directly if 1 exists, or prompts to pick (Ctrl+C cancels)
   msh --attach MySession       # Connect by name
   msh --attach MySession --cd  # Also sync MATLAB's folder to your terminal folder
   ```
3. Both sides share the same workspace and working folder (changes made in MATLAB Desktop appear in the panes within ~1 second). Running `clc` in `msh` clears both the terminal Command Area and MATLAB Desktop's Command Window. Exiting `msh` detaches cleanly without closing MATLAB Desktop.

---

## 5. Dot Commands

Type `.`-prefixed commands at `>>` to control the shell and panes:

| Command | Description |
|---|---|
| `.help` | Show available commands and tips |
| `.open <path>` | Open an existing plain-text file in the editor |
| `.save` | Save the open file in the editor |
| `.close` | Close the editor (prompts if unsaved changes exist) |
| `.vars` | Print a summary of Workspace variables (`whos`) |
| `.sessions` | List available shared MATLAB sessions |
| `.attach [name]` | Switch to a shared MATLAB session |
| `.info` | Show MATLAB root path, release, version, and working folder |
| `.exit` | Exit `msh` (or detach from a shared session) |

---

## 6. Optional Configuration

Works out of the box with zero configuration. To save defaults, create `config.toml` at:

- **Windows**: `%APPDATA%\matlab-shell\config.toml`
- **macOS**: `~/Library/Application Support/matlab-shell/config.toml`
- **Linux**: `${XDG_CONFIG_HOME:-~/.config}/matlab-shell/config.toml`

```toml
# Explicit MATLAB installation folder
matlab_root = "C:\\Program Files\\MATLAB\\R2026a"

# Command Area key mode: "emacs" (default) or "vi" (Editor Pane is always modeless)
editing_mode = "emacs"

# Suppress native Figure windows by default (override per-run with --figure)
no_figure = false

# Appearance theme: "system" (follow OS, default), "light", or "dark"
theme = "system"
```

MATLAB discovery order: `--matlab-root` > `MATLAB_SHELL_ROOT` / `MATLAB_ROOT` > `config.toml` > `PATH` > OS default folders / Windows Registry (newest supported release wins).

---

## 7. Troubleshooting

- **MATLAB not found or unsupported release?**
  Make sure **MATLAB R2023b or newer** is installed. If it is in a custom folder not on `PATH`, set `--matlab-root`, `MATLAB_SHELL_ROOT`, or `config.toml`.
- **Why don't `input()` and `keyboard` work interactively?**
  The underlying engine has no interactive console stdin stream. Use `disp`/`fprintf` or inspect variables directly in the Workspace/Command panes, and pass parameters as function arguments or workspace variables instead of `input()`.
- **Why doesn't `clc` inside a `.m` script or MATLAB Desktop clear `msh`?**
  Only standalone `clc` entered at the `msh` prompt clears the terminal Command Area (and forwards `clc` to MATLAB Desktop in shared sessions); `clc` inside `.m` scripts or typed in MATLAB Desktop does not clear the terminal.
- **How do I stop `plot()` from popping up windows?**
  Launch with `msh --no-figure` or set `no_figure = true` in `config.toml`, and pass `--figure` whenever you want plots visible for a single run.
