"""Interactive MATLAB REPL loop driven by SessionBackend and SessionPanels."""

from __future__ import annotations

import io
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any, Protocol, TextIO

from prompt_toolkit.completion import Completer
from prompt_toolkit.key_binding import KeyBindings

from matlab_shell.backend import ExecutionHandle, MatlabSession, SessionBackend
from matlab_shell.completer import META_COMMAND_NAMES, MatlabCompleter
from matlab_shell.discovery import MatlabInstallation
from matlab_shell.errors import (
    UNSUPPORTED_KEYBOARD_MESSAGE,
    MatlabExecutionError,
    MatlabShellError,
    contains_keyboard_call,
    format_execution_error,
)
from matlab_shell.meta import (
    clear_terminal_screen,
    dispatch_meta_command,
    is_meta_command,
    open_session,
)
from matlab_shell.multiline import is_complete_statement
from matlab_shell.paths import DataLocation
from matlab_shell.session_state import SessionState


class SessionPanels(Protocol):
    """TUI panel interface consumed by `run_repl`."""

    commands: tuple[str, ...]
    output_stream: TextIO
    status_stream: TextIO
    error_stream: TextIO

    def set_completer(self, completer: Completer) -> None: ...

    def set_installation(self, installation: MatlabInstallation) -> None: ...

    def refresh(self, session: MatlabSession, *, fallback: Path) -> SessionState | None: ...

    def set_executing(self, executing: bool) -> None: ...

    def take_cancel_request(self) -> bool: ...

    def prompt(self, message: str) -> str: ...

    def prompt_command(
        self,
        session: MatlabSession,
        accept_state: Callable[[SessionState], None],
        *,
        on_inspect: Callable[[str], None] | None = None,
    ) -> str: ...

    def handle_meta_command(self, line: str, cwd: Path) -> bool: ...

    def confirm_exit(self) -> bool: ...

    def write_help(self) -> None: ...

    def clear_output(self) -> None: ...

    def cancel_pending(self) -> None: ...


def build_repl_key_bindings() -> KeyBindings:
    """Create Enter / Alt+Enter key bindings supporting automatic multiline continuation."""
    kb = KeyBindings()

    @kb.add("enter")
    def _on_enter(event: Any) -> None:
        buf = event.current_buffer
        if buf.complete_state and buf.complete_state.current_completion:
            buf.apply_completion(buf.complete_state.current_completion)
            return
        if is_complete_statement(buf.text):
            buf.validate_and_handle()
        else:
            buf.insert_text("\n")

    @kb.add("escape", "enter")
    def _on_alt_enter(event: Any) -> None:
        event.current_buffer.insert_text("\n")

    return kb


def is_exit_command(line: str) -> bool:
    """Return True for `exit` / `quit` (with optional trailing semicolon)."""
    return line.strip().rstrip(";").strip().lower() in {"exit", "quit"}


def is_clear_command(line: str) -> bool:
    """Return True for standalone `clc` (with optional trailing semicolon)."""
    return line.strip().rstrip(";").strip().lower() == "clc"


def _run_execution_handle(
    start_handle: Callable[[], ExecutionHandle],
    *,
    stderr: TextIO,
    err_buf: io.StringIO,
    poll_interval: float,
    cancel_requested: Callable[[], bool] | None,
) -> bool:
    handle: ExecutionHandle | None = None
    try:
        handle = start_handle()
        while not handle.done():
            if cancel_requested is not None and cancel_requested():
                raise KeyboardInterrupt
            time.sleep(poll_interval)
        handle.result()
    except KeyboardInterrupt:
        if handle is None:
            stderr.write("^C — Execution cancelled.\n")
            stderr.flush()
            return False
        try:
            if handle.cancel():
                stderr.write("^C — Execution cancelled.\n")
                stderr.flush()
                return True
            stderr.write("^C — Cancellation requested (waiting for engine to return).\n")
            stderr.flush()
            while not handle.done():
                time.sleep(poll_interval)
            try:
                handle.result()
            except MatlabExecutionError:
                pass
            return True
        except MatlabExecutionError as exc:
            stderr.write(f"{format_execution_error(exc, err_buf.getvalue())}\n")
            stderr.flush()
            return False
    except MatlabExecutionError as exc:
        stderr.write(f"{format_execution_error(exc, err_buf.getvalue())}\n")
        stderr.flush()
        return handle is not None

    buffered_err = err_buf.getvalue()
    if buffered_err:
        stderr.write(buffered_err)
        if not buffered_err.endswith("\n"):
            stderr.write("\n")
        stderr.flush()
    return True


def execute_statement(
    session: MatlabSession,
    code: str,
    *,
    stdout: TextIO,
    stderr: TextIO,
    poll_interval: float = 0.02,
    cancel_requested: Callable[[], bool] | None = None,
) -> bool:
    """Execute a statement and report whether its Session state can be read again."""
    if contains_keyboard_call(code):
        stderr.write(f"{UNSUPPORTED_KEYBOARD_MESSAGE}\n")
        stderr.flush()
        return False

    err_buf = io.StringIO()
    return _run_execution_handle(
        lambda: session.eval_async(code, stdout=stdout, stderr=err_buf),
        stderr=stderr,
        err_buf=err_buf,
        poll_interval=poll_interval,
        cancel_requested=cancel_requested,
    )


def inspect_variable(
    session: MatlabSession,
    name: str,
    *,
    stdout: TextIO,
    stderr: TextIO,
    poll_interval: float = 0.02,
    cancel_requested: Callable[[], bool] | None = None,
) -> bool:
    """Display a Workspace variable via Engine scope without mutating `ans`."""
    err_buf = io.StringIO()
    return _run_execution_handle(
        lambda: session.inspect_variable_async(name, stdout=stdout, stderr=err_buf),
        stderr=stderr,
        err_buf=err_buf,
        poll_interval=poll_interval,
        cancel_requested=cancel_requested,
    )


def _select_shared_session_interactively(
    available: tuple[str, ...],
    *,
    panels: SessionPanels,
    stderr: TextIO,
) -> str:
    stderr.write("Multiple Shared Sessions found:\n")
    for idx, name in enumerate(available, start=1):
        stderr.write(f"  [{idx}] {name}\n")
    stderr.flush()

    while True:
        try:
            choice = panels.prompt(f"Select session [1-{len(available)}, default 1]: ").strip()
        except (EOFError, KeyboardInterrupt) as exc:
            raise MatlabShellError("Shared Session selection cancelled.") from exc
        if not choice:
            return available[0]
        if choice.isdigit():
            idx = int(choice)
            if 1 <= idx <= len(available):
                return available[idx - 1]
        if choice in available:
            return choice
        stderr.write(f"Invalid selection '{choice}'. Enter a number 1-{len(available)} or session name.\n")
        stderr.flush()


def run_repl(
    *,
    backend: SessionBackend,
    installation: MatlabInstallation,
    cwd: Path,
    panels: SessionPanels,
    no_figure: bool = False,
    attach_name: str | None = None,
    sync_cwd_on_attach: bool = False,
    poll_interval: float = 0.02,
    data_location: DataLocation | None = None,
) -> int:
    """Open a Managed or Shared Session and run the TUI Command Area loop."""
    stdout = panels.output_stream
    status_err = panels.status_stream
    workspace_vars: list[str] = []
    session_cwd: Path = cwd

    completer = MatlabCompleter(
        get_workspace_vars=lambda: workspace_vars,
        get_cwd=lambda: session_cwd,
        meta_commands=META_COMMAND_NAMES + panels.commands,
    )
    panels.set_completer(completer)
    panels.set_installation(installation)

    def choose_shared(available: tuple[str, ...]) -> str:
        return _select_shared_session_interactively(available, panels=panels, stderr=status_err)

    session = open_session(
        backend=backend,
        installation=installation,
        cwd=cwd,
        stderr=status_err,
        no_figure=no_figure,
        attach_name=attach_name,
        sync_cwd_on_attach=sync_cwd_on_attach,
        choose_shared=choose_shared,
    )

    def accept_state(state: SessionState) -> None:
        nonlocal session_cwd, workspace_vars
        session_cwd = state.cwd
        workspace_vars = [variable.name for variable in state.variables]

    def refresh_state() -> None:
        state = panels.refresh(session, fallback=session_cwd)
        if state is not None:
            accept_state(state)

    def execute(code: str) -> bool:
        panels.set_executing(True)
        try:
            return execute_statement(
                session,
                code,
                stdout=stdout,
                stderr=panels.error_stream,
                poll_interval=poll_interval,
                cancel_requested=panels.take_cancel_request,
            )
        finally:
            panels.set_executing(False)

    def inspect_var(name: str) -> None:
        panels.set_executing(True)
        ok = False
        try:
            ok = inspect_variable(
                session,
                name,
                stdout=stdout,
                stderr=panels.error_stream,
                poll_interval=poll_interval,
                cancel_requested=panels.take_cancel_request,
            )
        finally:
            panels.set_executing(False)
        if ok:
            refresh_state()

    try:
        refresh_state()

        ready_release = f" {installation.release}" if installation.release else ""
        exit_verb = "detach" if session.is_shared else "quit"
        status_err.write(
            f"MATLAB{ready_release} ready. Type '.help' for commands, 'exit' or Ctrl+D to {exit_verb}.\n"
        )
        status_err.flush()

        while True:
            try:
                line = panels.prompt_command(session, accept_state, on_inspect=inspect_var)
            except KeyboardInterrupt:
                continue
            except EOFError:
                status_err.write("\n")
                status_err.flush()
                break

            if not line.strip():
                continue

            if is_meta_command(line):
                if panels.handle_meta_command(line, session_cwd):
                    continue
                outcome = dispatch_meta_command(
                    line,
                    session=session,
                    backend=backend,
                    installation=installation,
                    cwd=session_cwd,
                    stdout=stdout,
                    stderr=status_err,
                    choose_shared=choose_shared,
                    include_tips=False,
                    data_location=data_location,
                )
                if outcome.action == "exit":
                    if not panels.confirm_exit():
                        continue
                    break
                if outcome.action == "switch" and outcome.new_session is not None:
                    session = outcome.new_session
                    session_cwd = cwd
                    workspace_vars = []
                    refresh_state()
                elif line.strip().lower().startswith(".vars"):
                    refresh_state()
                elif line.strip().lower() == ".help":
                    panels.write_help()
                continue

            if is_clear_command(line):
                clear_terminal_screen(stdout, panels.clear_output)
                if session.is_shared:
                    try:
                        session.eval("clc", stdout=io.StringIO(), stderr=io.StringIO())
                    except MatlabShellError as exc:
                        status_err.write(
                            f"Warning: Cleared local screen, but failed to clear Shared Session: {exc}\n"
                        )
                        status_err.flush()
                continue

            if is_exit_command(line):
                if not panels.confirm_exit():
                    continue
                break

            if execute(line):
                refresh_state()
        return 0
    finally:
        panels.cancel_pending()
        was_shared = session.is_shared
        shared_name = session.session_name
        session.close()
        if was_shared:
            label = f" ({shared_name})" if shared_name else ""
            status_err.write(f"Detached from Shared Session{label}.\n")
            status_err.flush()
