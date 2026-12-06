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
The read-only installation or extraction folder containing the `matlab-shell` executables and bundled runtime, separate from user data.
_Avoid_: App folder, working directory, portable root

**Data Directory**:
The single local root folder storing application configuration, **Command History**, and diagnostic logs, resolved via **Portable Mode** first and **Installed Mode** otherwise.
_Avoid_: Config directory, cache directory, state directory

**Release Archive**:
The bundled program and runtime for one release and platform, shared by package managers, installer scripts, and manual downloads.
_Avoid_: Separate installer package, separate portable package

**Build Staging Directory**:
A private, temporary workspace for an in-progress build. Its files are not ready for distribution.

**Build Output Directory**:
The replaceable output of the last successful local build. It is not a **Data Directory**.

**Portable Mode**:
Self-contained storage mode enabled when the **Program Directory** contains a `data/` subfolder (default after unpacking a **Release Archive** and opt-in for local source checkouts). Its presence locks the application to Portable Mode; if it is unsafe or unwritable, startup fails instead of falling back to **Installed Mode**.
_Avoid_: Green edition, single-folder mode

**Installed Mode**:
Separated storage mode where the **Program Directory** has no bundled `data/` subfolder and the **Data Directory** lives in the user's home folder (`~/.matlab-shell`), so upgrades preserve user data.
_Avoid_: Global install mode, system mode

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
