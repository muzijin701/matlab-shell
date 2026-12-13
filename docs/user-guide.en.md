# matlab-shell (`msh`) User Guide

[简体中文](user-guide.md)

`matlab-shell` (short command: `msh`) lets you run MATLAB code, browse files, inspect variables, and edit text files right inside your terminal—without launching the full MATLAB Desktop GUI.

---

## 1. Installation & Setup

For a regular installation, follow the [README steps](../README.en.md#install). Run `msh --version` (or `msh -v`) and `msh --paths` to verify the command and directories.

If you set `MATLAB_SHELL_INSTALL_DIR` for the one-line installer, choose an empty directory or an existing `matlab-shell` installation. The installer refuses to replace a directory containing unrelated files.

### Run from source

If there is no release archive for your platform, see the [source setup instructions](development.en.md#development-environment).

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
| Connect to an open MATLAB | `msh --attach` | Attaches to MATLAB Desktop without cold-start delay |
| Connect and sync the working folder | `msh --attach MySession --cd` | Changes MATLAB's working folder to the terminal folder |
| Override MATLAB folder | `msh --matlab-root "C:\Program Files\MATLAB\R2026a"` | Uses the specified MATLAB installation |
| Toggle Figure windows | `msh --no-figure` / `msh --figure` | Suppresses or enables native Figure popups |
| Override Data Directory | `msh --data-dir ./my-data` | Stores config, history, and logs in the specified directory for this run (relative paths resolve from launch CWD) |
| Inspect program and data paths | `msh --paths` / `msh --data-dir ./my-data --paths` | Prints Program Directory, Data Directory, config, and log paths and exits without requiring a TTY |
| Show version or help | `msh -v` / `msh --version` / `msh -h` / `msh --help` | Prints version or usage and exits without creating or modifying any files |

> Note: `msh` supports interactive terminals only. For non-interactive scripts or pipelines, use MATLAB's built-in `matlab -batch`.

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
| `.info` | Show MATLAB root, release, version, working folder, and Data/Config/Log paths |
| `.exit` | Exit `msh` (or detach from a shared session) |

---

## 6. Data Directory & Configuration

Works out of the box. `matlab-shell` separates its read-only **Program Directory** from the **Data Directory**, creating `config.json` and **Command History** on first normal launch. For a given OS user, the **No-Install Version**, one-line installers (Windows default `%LOCALAPPDATA%\Programs\matlab-shell`, macOS / Linux default `~/.local/share/matlab-shell` with symlinks in `~/.local/bin`), Scoop, Homebrew, and source checkouts all default to `~/.matlab-shell` (`%USERPROFILE%\.matlab-shell` on Windows). Creating a `data/` folder beside the program does not change the data location.

To isolate test data or run separate profiles, pass `--data-dir <path>` (there is no parallel environment variable). Relative paths resolve from your working directory when invoking the command. Symlinks and Windows reparse points are rejected, and invalid or unwritable targets fail closed without falling back to `~/.matlab-shell`. `--help`/`-h`, `--version`/`-v`, and `--paths` are strictly read-only queries: they work without a TTY and never create directories, write probes, upgrade configs, or alter permissions.

- **Multiple instances**: `matlab-shell` supports running multiple instances concurrently; config writes, command history appends, and log rotation tolerate multi-process contention.
- **Permissions**: On macOS and Linux, app-owned sensitive directories and files are created and tightened to `0700`/`0600` on normal startup without following symlinks. On Windows, user data relies on home-directory isolation, and specifying a `--data-dir` outside your home directory prints a permission check reminder on startup.

### Upgrading and migrating older data

- **Existing `~/.matlab-shell` users**: No folder move is needed. An existing `version: 1` `config.json` (with `ui.theme`) is validated and automatically upgraded in place to `version: 2` (`ui.appearance`, no backup file created) on first normal launch.
- **Legacy portable `data/` (`0.3.0`–`0.3.1`) users**: Newer releases do not scan or move a `data/` folder beside the program. Exit `matlab-shell`, back up your old `data/` folder (and back up `~/.matlab-shell` separately if both exist), manually copy the `config.json` and `history.txt` files you want to keep into `~/.matlab-shell`, and verify the new version starts cleanly before deleting the old program folder.
- **Earlier versions (`0.2.1` and older)**: Legacy `config.toml`, `appearance.json`, and old OS folders (Windows `%APPDATA%\matlab-shell` / `%LOCALAPPDATA%\matlab-shell`, macOS `~/Library/Application Support/matlab-shell`, Linux `~/.config/matlab-shell` / `~/.local/share/matlab-shell`) are not migrated automatically. Re-enter settings you still need in `config.json` using the example below. If an old Windows script install still takes precedence, remove `%LOCALAPPDATA%\matlab-shell\bin` from your user `PATH` and open a new terminal.

### Configuration and logs

`version` in `config.json` is an independent positive integer **Configuration Schema Version** (currently `2`). All other fields are optional, and toggling the **Appearance Mode** in the UI saves automatically:

```json
{
  "version": 2,
  "matlab": {
    "root": "C:\\Program Files\\MATLAB\\R2026a",
    "no_figure": false
  },
  "ui": {
    "appearance": "system",
    "editing_mode": "emacs"
  },
  "logging": {
    "level": "info"
  }
}
```

MATLAB discovery order: `--matlab-root` > `MATLAB_SHELL_ROOT` / `MATLAB_ROOT` > `config.json` > `PATH` > OS default folders / Windows Registry (newest supported release wins). If `config.json` is malformed, contains duplicate or unknown keys, or uses a newer schema version (`> 2`), startup stops without overwriting the file; fix the reported line/column or key and retry, or rename the file as a backup and restart to generate defaults without deleting the entire Data Directory.

**Application Logs** are written to `logs/app.log` inside the Data Directory. At 1 MiB during runtime, the log atomically rotates to a single `app.log.prev` (roughly 2 MiB max) while always preserving **Command History** (`history.txt`). Logs do not go to stdout or stderr and do not record MATLAB code, evaluation output, Workspace values, or Editor Pane contents. Set `logging.level` in the config or `MATLAB_SHELL_LOG_LEVEL` to `debug`, `info`, `warning`, or `error`.

---

## 7. Troubleshooting

- **MATLAB not found or unsupported release?**
  Make sure **MATLAB R2023b or newer** is installed. If it is in a custom folder not on `PATH`, set `--matlab-root`, `MATLAB_SHELL_ROOT`, or `config.json`.
- **Why don't `input()` and `keyboard` work interactively?**
  The underlying engine has no interactive console stdin stream. Use `disp`/`fprintf` or inspect variables directly in the Workspace/Command panes, and pass parameters as function arguments or workspace variables instead of `input()`.
- **Why doesn't `clc` inside a `.m` script or MATLAB Desktop clear `msh`?**
  Only standalone `clc` entered at the `msh` prompt clears the terminal Command Area (and forwards `clc` to MATLAB Desktop in shared sessions); `clc` inside `.m` scripts or typed in MATLAB Desktop does not clear the terminal.
- **How do I stop `plot()` from popping up windows?**
  Launch with `msh --no-figure` or set `matlab.no_figure` to `true` in `config.json`, and pass `--figure` whenever you want plots visible for a single run.
