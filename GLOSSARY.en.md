# matlab-shell Glossary

[简体中文](GLOSSARY.md)

An interactive terminal TUI workspace for driving a local MATLAB installation directly from a system console without launching the MATLAB Desktop GUI.

## Language

**Session**:
A running MATLAB execution environment bound to a `matlab-shell` invocation, owning a **Workspace** and a **Session Working Directory**.
_Avoid_: Engine, instance, process, kernel

**Managed Session**:
A **Session** created by `matlab-shell` on startup and automatically shut down when `matlab-shell` exits.
_Avoid_: Private session, standalone session, ephemeral session

**Shared Session**:
An externally started MATLAB **Session** published for attachment; `matlab-shell` connects to it on demand and detaches without shutting it down on exit.
_Avoid_: Remote session, daemon, persistent session

**Workspace**:
The in-memory variables in a **Session**'s MATLAB base workspace, preserved across commands.
_Avoid_: Scope, environment, memory

**Session Working Directory**:
The active **Session**'s current MATLAB folder, as reported by `pwd`.

**Program Directory**:
The installed or unpacked folder containing the `matlab-shell` executables, bundled runtime, and license notices. The application runs with read-only access to it and keeps personal settings, history, and logs elsewhere.
_Avoid_: Portable app directory, working directory, portable root

**Data Directory**:
The single user data root storing `matlab-shell` configuration, **Command History**, and **Application Logs**, located by default at `~/.matlab-shell` under the user's home directory (and overridable via `--data-dir`), shared identically across all installation and unpacking channels.
_Avoid_: Portable data directory, installed data directory, config directory, cache directory, state directory

**Application Log**:
Diagnostic information recorded for troubleshooting (stored in `<Data Directory>/logs/app.log`), kept separate from **Command History**.
_Avoid_: User history, activity history

**Configuration Schema Version**:
An independent positive integer identifying the structure of `config.json`, incremented only when the configuration schema changes and decoupled from application release versions.
_Avoid_: Application version, config revision date

**Appearance Mode**:
The terminal UI color-scheme preference (`system`, `light`, or `dark`), persisted under `ui.appearance` in `config.json`.
_Avoid_: Theme, skin, color scheme

**No-Install Version**:
A copy of `matlab-shell` that runs directly after the user extracts the **Release Package**. By default, it shares the same **Data Directory** as an installed copy for the same user.
_Avoid_: Portable version, portable edition

**Release Package**:
The single standalone archive (`.zip` or `.tar.gz`) built for one version and one platform without any bundled user data directory, shared by manual unpacking, installer scripts, Scoop, and Homebrew.
_Avoid_: Complete bundle, standalone release package, release archive, portable package

**Build Staging Directory**:
A private, temporary workspace for an in-progress build. Its files are not ready for distribution.

**Build Output Directory**:
The replaceable output of the last successful local build (`dist/`). It is not a **Data Directory**.

**Files Pane**:
The area of the interactive terminal interface that shows the local directory tree rooted at the **Session Working Directory**.

**Workspace Pane**:
The area of the interactive terminal interface that shows variables in the active **Session**'s **Workspace**.

**Command Area**:
The area of the interactive terminal interface that contains **Command Input** and **Command Output**.

**Command Input**:
The editable part of the **Command Area** where users enter MATLAB statements and **Meta-Commands**.

**Command Output**:
The transcript in the **Command Area**, containing submitted commands, MATLAB output, and messages from `matlab-shell`.

**Command History**:
The list of previously submitted commands available for recall in **Command Input**.

**Editor Pane**:
The area of the interactive terminal interface where an open text file is displayed for reading and editing.

**Meta-Command**:
A `.`-prefixed control command entered at the interactive prompt to manage `matlab-shell` or inspect the active **Session**, rather than being evaluated as MATLAB code.
_Avoid_: Slash command, magic command, builtin

**Intercepted Command**:
A standalone MATLAB command (`exit`, `quit`, or `clc`) handled specially at the interactive prompt rather than sent directly as ordinary MATLAB code.
_Avoid_: Local alias, shell builtin, hijacked command
