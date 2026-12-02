"""In-memory fakes for testing above the SessionBackend and SessionPanels seams."""

from __future__ import annotations

import io
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, TextIO

from prompt_toolkit.completion import Completer

from matlab_shell.backend import ExecutionHandle, MatlabSession
from matlab_shell.discovery import MatlabInstallation
from matlab_shell.errors import MatlabExecutionError
from matlab_shell.session_state import (
    WORKSPACE_QUERY,
    SessionState,
    parse_workspace_snapshot_json,
)


@dataclass
class EvalScriptResponse:
    """Scripted response for a fake MATLAB evaluation."""

    stdout: str = ""
    stderr: str = ""
    error: Exception | None = None


class FakeExecutionHandle:
    """In-memory ExecutionHandle fake supporting multi-poll and Ctrl+C tests."""

    def __init__(
        self,
        outcome: Any = None,
        error: Exception | None = None,
        *,
        on_done: Callable[[int], bool] | None = None,
    ) -> None:
        self._outcome = outcome
        self._error = error
        self._on_done = on_done
        self._poll_count = 0
        self.cancelled = False

    def done(self) -> bool:
        self._poll_count += 1
        if self._on_done is not None:
            return self._on_done(self._poll_count)
        return True

    def cancel(self) -> bool:
        self.cancelled = True
        return True

    def result(self) -> Any:
        if self._error is not None:
            raise self._error
        return self._outcome


class _FakeSnapshotHandle:
    """Adapter converting FakeMatlabSession eval_async(WORKSPACE_QUERY) output into SessionState."""

    def __init__(self, handle: ExecutionHandle, buf: io.StringIO, fallback_cwd: str) -> None:
        self._handle = handle
        self._buf = buf
        self._fallback_cwd = fallback_cwd

    def done(self) -> bool:
        return self._handle.done()

    def cancel(self) -> bool:
        return self._handle.cancel()

    def result(self) -> SessionState:
        res = self._handle.result()
        if isinstance(res, SessionState):
            return res
        raw = self._buf.getvalue().strip()
        if raw:
            return parse_workspace_snapshot_json(raw)
        return SessionState(Path(self._fallback_cwd or "."))


class FakeMatlabSession:
    """In-memory MatlabSession fake recording all interactions."""

    def __init__(
        self,
        *,
        installation: MatlabInstallation,
        is_shared: bool = False,
        session_name: str | None = None,
        initial_cwd: str = "",
        handler: Callable[[str, TextIO, TextIO], None] | None = None,
        async_handler: Callable[[str, TextIO, TextIO], ExecutionHandle] | None = None,
        snapshot_handler: Callable[[], ExecutionHandle] | None = None,
        inspect_handler: Callable[[str, TextIO, TextIO], ExecutionHandle] | None = None,
    ) -> None:
        self._installation = installation
        self._is_shared = is_shared
        self._session_name = session_name
        self._handler = handler
        self._async_handler = async_handler
        self._snapshot_handler = snapshot_handler
        self._inspect_handler = inspect_handler
        self.cwd = initial_cwd
        self.cwd_history: list[str] = []
        self.eval_history: list[str] = []
        self.inspect_history: list[str] = []
        self.handles: list[ExecutionHandle] = []
        self.closed = False

    @property
    def installation(self) -> MatlabInstallation:
        return self._installation

    @property
    def is_shared(self) -> bool:
        return self._is_shared

    @property
    def session_name(self) -> str | None:
        return self._session_name

    def cd(self, path: str) -> str:
        self.cwd = path
        self.cwd_history.append(path)
        return path

    def pwd(self) -> str:
        return self.cwd

    def eval(self, code: str, *, stdout: TextIO, stderr: TextIO) -> None:
        self.eval_history.append(code)
        if self._handler is not None:
            self._handler(code, stdout, stderr)

    def eval_async(self, code: str, *, stdout: TextIO, stderr: TextIO) -> ExecutionHandle:
        if self._async_handler is not None:
            self.eval_history.append(code)
            handle = self._async_handler(code, stdout, stderr)
            self.handles.append(handle)
            return handle
        try:
            self.eval(code, stdout=stdout, stderr=stderr)
            handle: ExecutionHandle = FakeExecutionHandle()
        except Exception as exc:
            handle = FakeExecutionHandle(error=exc)
        self.handles.append(handle)
        return handle

    def snapshot_async(self) -> ExecutionHandle:
        if self._snapshot_handler is not None:
            handle = self._snapshot_handler()
            self.handles.append(handle)
            return handle
        buf = io.StringIO()
        handle = self.eval_async(WORKSPACE_QUERY, stdout=buf, stderr=io.StringIO())
        return _FakeSnapshotHandle(handle, buf, self.cwd)

    def inspect_variable_async(self, name: str, *, stdout: TextIO, stderr: TextIO) -> ExecutionHandle:
        self.inspect_history.append(name)
        if self._inspect_handler is not None:
            handle = self._inspect_handler(name, stdout, stderr)
        else:
            handle = FakeExecutionHandle()
        self.handles.append(handle)
        return handle

    def close(self) -> None:
        self.closed = True


@dataclass
class StartManagedCall:
    """Recorded call to SessionBackend.start_managed."""

    installation: MatlabInstallation
    no_figure: bool


class FakeSessionBackend:
    """Configurable in-memory SessionBackend for end-to-end tests."""

    def __init__(
        self,
        *,
        responses: dict[str, EvalScriptResponse] | None = None,
        default_handler: Callable[[str, TextIO, TextIO], None] | None = None,
        async_handler: Callable[[str, TextIO, TextIO], ExecutionHandle] | None = None,
        snapshot_handler: Callable[[], ExecutionHandle] | None = None,
        inspect_handler: Callable[[str, TextIO, TextIO], ExecutionHandle] | None = None,
        shared_sessions: tuple[str, ...] = (),
        shared_initial_cwd: str = "",
        start_error: Exception | None = None,
    ) -> None:
        self.responses = responses or {}
        self.default_handler = default_handler
        self.async_handler = async_handler
        self.snapshot_handler = snapshot_handler
        self.inspect_handler = inspect_handler
        self.shared_sessions = shared_sessions
        self.shared_initial_cwd = shared_initial_cwd
        self.start_error = start_error
        self.start_calls: list[StartManagedCall] = []
        self.sessions: list[FakeMatlabSession] = []

    def _handle_eval(self, code: str, stdout: TextIO, stderr: TextIO) -> None:
        if code in self.responses:
            resp = self.responses[code]
            if resp.stdout:
                stdout.write(resp.stdout)
                stdout.flush()
            if resp.stderr:
                stderr.write(resp.stderr)
                stderr.flush()
            if resp.error is not None:
                raise resp.error
            return
        if self.default_handler is not None:
            self.default_handler(code, stdout, stderr)
            return
        if "error(" in code:
            raise MatlabExecutionError("Simulated MATLAB execution error")

    def start_managed(
        self,
        installation: MatlabInstallation,
        *,
        no_figure: bool = False,
    ) -> MatlabSession:
        self.start_calls.append(StartManagedCall(installation=installation, no_figure=no_figure))
        if self.start_error is not None:
            raise self.start_error
        session = FakeMatlabSession(
            installation=installation,
            is_shared=False,
            handler=self._handle_eval,
            async_handler=self.async_handler,
            snapshot_handler=self.snapshot_handler,
            inspect_handler=self.inspect_handler,
        )
        self.sessions.append(session)
        return session

    def find_shared(self, installation: MatlabInstallation) -> tuple[str, ...]:
        return self.shared_sessions

    def attach_shared(
        self,
        installation: MatlabInstallation,
        name: str | None = None,
    ) -> MatlabSession:
        session = FakeMatlabSession(
            installation=installation,
            is_shared=True,
            session_name=name or (self.shared_sessions[0] if self.shared_sessions else None),
            initial_cwd=self.shared_initial_cwd,
            handler=self._handle_eval,
            async_handler=self.async_handler,
            snapshot_handler=self.snapshot_handler,
            inspect_handler=self.inspect_handler,
        )
        self.sessions.append(session)
        return session


class FakePanels:
    """Lightweight in-memory SessionPanels implementation for deterministic REPL tests."""

    commands = (".open", ".save", ".close")

    def __init__(
        self,
        steps: Iterable[str | BaseException],
        *,
        stdout: io.StringIO | None = None,
        stderr: io.StringIO | None = None,
        clear_screen: Callable[[], None] | None = None,
        on_step: Callable[[str], None] | None = None,
        confirm_exit_result: bool = True,
    ) -> None:
        self._steps = iter(steps)
        self.output_stream = stdout if stdout is not None else io.StringIO()
        self.status_stream = stderr if stderr is not None else io.StringIO()
        self.error_stream = self.status_stream
        self._clear_screen = clear_screen
        self._on_step = on_step
        self._confirm_exit_result = confirm_exit_result
        self.prompts: list[str] = []
        self.cleared_count = 0
        self.completer: Completer | None = None
        self.installation: MatlabInstallation | None = None
        self.executing_history: list[bool] = []
        self.help_written = False
        self.cancelled_pending = False

    def set_completer(self, completer: Completer) -> None:
        self.completer = completer

    def set_installation(self, installation: MatlabInstallation) -> None:
        self.installation = installation

    def refresh(self, session: MatlabSession, *, fallback: Path) -> SessionState | None:
        handle = session.snapshot_async()
        try:
            state = handle.result()
        except MatlabExecutionError:
            cwd_raw = session.pwd().strip()
            return SessionState(Path(cwd_raw) if cwd_raw else fallback)
        if not str(state.cwd) or state.cwd == Path("."):
            cwd_raw = session.pwd().strip()
            if cwd_raw:
                return SessionState(Path(cwd_raw), state.variables)
            return SessionState(fallback, state.variables)
        return state

    def set_executing(self, executing: bool) -> None:
        self.executing_history.append(executing)

    def take_cancel_request(self) -> bool:
        return False

    def prompt(self, message: str) -> str:
        self.prompts.append(message)
        try:
            nxt = next(self._steps)
        except StopIteration as exc:
            raise EOFError from exc
        if isinstance(nxt, BaseException):
            raise nxt
        if self._on_step is not None:
            self._on_step(nxt)
        return nxt

    def prompt_command(
        self,
        session: MatlabSession,
        accept_state: Callable[[SessionState], None],
        *,
        on_inspect: Callable[[str], None] | None = None,
    ) -> str:
        del session, accept_state, on_inspect
        return self.prompt(">> ")

    def handle_meta_command(self, line: str, cwd: Path) -> bool:
        del line, cwd
        return False

    def confirm_exit(self) -> bool:
        return self._confirm_exit_result

    def write_help(self) -> None:
        self.help_written = True
        self.output_stream.write("Panel commands:\n  .open <path>\n  .save\n  .close\n")

    def clear_output(self) -> None:
        self.cleared_count += 1
        if self._clear_screen is not None:
            self._clear_screen()
        else:
            from matlab_shell.meta import CLEAR_SCREEN_SEQUENCE

            self.output_stream.write(CLEAR_SCREEN_SEQUENCE)
            self.output_stream.flush()

    def cancel_pending(self) -> None:
        self.cancelled_pending = True
