---
status: accepted
---

# Make the Single-Terminal TUI the Only Interactive Interface

[简体中文](0004-keep-interactive-panes-in-one-terminal.md)

[ADR-0005](0005-use-pane-specific-controls-and-bound-the-command-area.en.md) updates the pane controls, sizing, and presentation described here.

`msh` opens the interactive panel layout directly within the current terminal's dimensions; the legacy plain-line REPL and the `--tui` flag are removed so there is only one interactive experience. ([ADR-0006](0006-tui-only-and-standalone-distribution.en.md) later removed One-Shot Execution as well.) Attempting to start without a TTY fails fast before initializing the **Data Directory** or launching MATLAB and directs the user to MATLAB's built-in `matlab -batch`.

The layout keeps the **Files Pane**, **Workspace Pane**, **Editor Pane**, and **Command Area** in one terminal. On narrow terminals, the sidebar switches between **Files Pane** and **Workspace Pane** via clickable `Files | Workspace` tabs at the top of the sidebar. The UI avoids F-key shortcuts (`F2`, `F5`, `F6`): switching panes relies on mouse clicks and commands (`.open <path>` focuses the **Editor Pane**, and `Esc` returns focus to the **Command Area**).

The **Command Area** uses a single unified focus with a top-down streaming flow matching MATLAB's Command Window: while output fits on screen, the `>> ` prompt sits directly beneath the latest output; once full, output scrolls upward above the prompt. Mouse wheel and `PageUp`/`PageDown` browse output history, typing returns to the prompt, and Tab completion triggers on demand (`complete_while_typing` disabled).

The **Editor Pane** is modeless and borrows modern CUA ergonomics from Microsoft Edit and micro—only inside the **Editor Pane** (`Ctrl+S` save, `Ctrl+W` or clickable `[×]` / `.close` close, `Ctrl+Z`/`Ctrl+Y` undo/redo, `Ctrl+A` select all, `Ctrl+X`/`Ctrl+V` cut/paste, `Ctrl+C` copies when text is selected and cancels MATLAB otherwise, `Ctrl+F` find bar, `Shift+Arrows` selection, `Tab`/`Shift+Tab` indent, and `Esc` back to the **Command Area**). Explicit saving (`Ctrl+S`, `[Save]`, or `.save`) preserves original encoding and line endings, shows an unsaved indicator (`●`), and prompts before discarding unsaved edits. `config.json`'s `ui.editing_mode` applies only to the **Command Area**.

The **Session** is authoritative for its working directory and **Workspace**. The **Files Pane** follows the **Session Working Directory**, and double-clicking or pressing `Enter` on a directory runs `cd`. The **Workspace Pane** renders aligned columns (name, dimensions/type, preview) and lets users double-click or press `Enter` on a variable to inspect it with `disp(...)` without overwriting `ans`. Both panes refresh after each local command—including after execution errors—using `builtin(...)`-guarded queries so user variables cannot shadow query functions. In a **Shared Session**, asynchronous polling (~1 s when responsive) reflects changes made in MATLAB Desktop while keeping the last valid state visible when busy.

## Considered Options

- **Single TUI interactive mode (chosen, updated by ADR-0006)**: Eliminates maintaining divergent interactive/batch modes while letting MATLAB's `matlab -batch` handle non-TTY automation.
- **Keep plain-line REPL as default with opt-in `--tui`**: Splits documentation, testing, and user mental models across two interactive interfaces.
- **Built-in modeless CUA Editor Pane vs. launching external `micro` / Microsoft Edit**: Both `micro` and Microsoft Edit are full-screen standalone TTY apps. Suspending the TUI to launch an external editor hides the **Workspace Pane** and **Command Area** while editing, and embedding a PTY inside a pane adds heavy cross-platform complexity and external binary dependencies. Implementing a lean, modeless CUA editor directly in `prompt_toolkit` preserves side-by-side workflow with zero extra binaries.

## Consequences

- Interactive usage requires a TTY terminal; non-TTY automation should use `matlab -batch` (see [ADR-0006](0006-tui-only-and-standalone-distribution.en.md)).
- The **Editor Pane** intentionally stays focused on lean single-file editing without tabs, plugins, multi-cursor editing, or built-in file creation/deletion (users create or manage files via `!` shell escapes or MATLAB commands, and run scripts directly by name or `run(...)`).
