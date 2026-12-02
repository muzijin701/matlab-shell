"""Tests for interactive REPL loop, history, syntax highlighting, interruption, and error mapping."""

from __future__ import annotations

from pathlib import Path
from typing import TextIO

import pytest
from prompt_toolkit.completion import CompleteEvent
from prompt_toolkit.document import Document
from prompt_toolkit.input.defaults import create_pipe_input
from prompt_toolkit.output.defaults import DummyOutput
from pygments.lexers.matlab import MatlabLexer

from matlab_shell.completer import MatlabCompleter
from matlab_shell.discovery import MatlabInstallation
from matlab_shell.errors import (
    UNSUPPORTED_INPUT_MESSAGE,
    UNSUPPORTED_KEYBOARD_MESSAGE,
    MatlabExecutionError,
    contains_keyboard_call,
)
from matlab_shell.meta import CLEAR_SCREEN_SEQUENCE
from matlab_shell.paths import DataLocation
from matlab_shell.repl import run_repl
from matlab_shell.tui import TerminalPanels
from tests.fakes import FakeExecutionHandle, FakePanels, FakeSessionBackend
from tests.test_discovery import make_fake_matlab_root


def _make_stateful_workspace_backend() -> FakeSessionBackend:
    workspace: dict[str, int] = {}

    def handler(code: str, stdout: TextIO, _stderr: TextIO) -> None:
        stripped = code.strip().rstrip(";")
        if stripped == "a = 10":
            workspace["a"] = 10
        elif stripped == "b = a + 5":
            workspace["b"] = workspace["a"] + 5
        elif stripped == "disp(b)":
            stdout.write(f"    {workspace['b']}\n")
            stdout.flush()
        elif stripped.startswith("!echo "):
            stdout.write(f"{stripped[6:]}\n")
            stdout.flush()

    return FakeSessionBackend(default_handler=handler)


def _installation(tmp_path: Path) -> MatlabInstallation:
    root = make_fake_matlab_root(tmp_path, "R2026a", release="R2026a")
    return MatlabInstallation(root=root, release="R2026a", version="26.1", source="env")


@pytest.mark.parametrize("exit_step", ["exit", "quit", "exit;", EOFError()])
def test_repl_preserves_workspace_and_exits_cleanly(
    tmp_path: Path,
    exit_step: str | BaseException,
) -> None:
    inst = _installation(tmp_path)
    backend = _make_stateful_workspace_backend()
    panels = FakePanels(["a = 10;", "   ", "b = a + 5;", "disp(b)", exit_step])

    code = run_repl(
        backend=backend,
        installation=inst,
        cwd=tmp_path,
        panels=panels,
    )

    assert code == 0
    assert panels.output_stream.getvalue() == "    15\n"
    assert "Starting MATLAB (R2026a)" in panels.status_stream.getvalue()
    assert "MATLAB R2026a ready." in panels.status_stream.getvalue()
    assert panels.prompts[0] == ">> "
    assert backend.sessions[0].closed is True
    assert panels.cancelled_pending is True


def test_history_persists_across_sessions_in_plain_text_file(tmp_path: Path) -> None:
    from prompt_toolkit.history import FileHistory

    history_file = tmp_path / "nested" / "history.txt"
    with create_pipe_input() as pipe:
        panels = TerminalPanels(
            cwd=tmp_path,
            history_path=history_file,
            terminal_input=pipe,
            terminal_output=DummyOutput(),
        )
        panels.command.buffer.history.append_string("x = 123;")

    assert history_file.is_file()
    assert "x = 123;" in history_file.read_text(encoding="utf-8")

    reloaded = FileHistory(str(history_file))
    assert "x = 123;" in list(reloaded.load_history_strings())


def test_terminal_panels_configures_matlab_lexer_history_and_manual_completion(
    tmp_path: Path,
) -> None:
    from prompt_toolkit.history import FileHistory

    history_file = tmp_path / "history.txt"
    with create_pipe_input() as pipe:
        panels = TerminalPanels(
            cwd=tmp_path,
            history_path=history_file,
            terminal_input=pipe,
            terminal_output=DummyOutput(),
        )
        assert isinstance(panels.command.buffer.history, FileHistory)
        assert panels.command.buffer.complete_while_typing() is False
        assert panels.command.lexer is not None
        assert panels.command.lexer.pygments_lexer_cls is MatlabLexer


def test_ctrl_c_idle_clears_buffer_and_active_cancels_execution(tmp_path: Path) -> None:
    inst = _installation(tmp_path)

    def async_handler(code: str, stdout: TextIO, _stderr: TextIO) -> FakeExecutionHandle:
        if code == "pause(10)":
            def interrupt_on_second_poll(poll_count: int) -> bool:
                if poll_count >= 2:
                    raise KeyboardInterrupt
                return False

            return FakeExecutionHandle(on_done=interrupt_on_second_poll)
        stdout.write("still alive\n")
        stdout.flush()
        return FakeExecutionHandle()

    backend = FakeSessionBackend(async_handler=async_handler)
    panels = FakePanels(
        [
            KeyboardInterrupt(),  # idle Ctrl+C
            "pause(10)",          # active Ctrl+C during execution
            "disp('still alive')",
            "exit",
        ]
    )

    code = run_repl(
        backend=backend,
        installation=inst,
        cwd=tmp_path,
        panels=panels,
    )

    assert code == 0
    assert panels.output_stream.getvalue() == "still alive\n"
    assert "Execution cancelled" in panels.status_stream.getvalue()
    assert backend.sessions[0].handles[1].cancelled is True  # type: ignore[attr-defined]
    assert backend.sessions[0].closed is True


def test_unsupported_input_and_keyboard_give_friendly_errors(tmp_path: Path) -> None:
    inst = _installation(tmp_path)

    def handler(code: str, stdout: TextIO, stderr: TextIO) -> None:
        if code == "x = input('en: ')":
            raise MatlabExecutionError(
                "Error using matlab.internal.engine.input\n"
                "The 'input' command is not supported in MATLAB started by Engine without Desktop."
            )
        if code == "y = input('zh: ')":
            stderr.write("由不带 Desktop 的 Engine 启动的 MATLAB 不支持 'input' 命令。\n")
            raise MatlabExecutionError(
                "File D:\\matlab\\+matlab\\+internal\\+engine\\input.m, line 20"
            )
        stdout.write(f"ran:{code}\n")

    backend = FakeSessionBackend(default_handler=handler)
    panels = FakePanels(
        [
            "x = input('en: ')",
            "y = input('zh: ')",
            "keyboard",
            "disp('keyboard')",
            "% keyboard",
            "exit",
        ]
    )

    code = run_repl(
        backend=backend,
        installation=inst,
        cwd=tmp_path,
        panels=panels,
    )

    assert code == 0
    assert panels.output_stream.getvalue() == "ran:disp('keyboard')\nran:% keyboard\n"
    err_text = panels.status_stream.getvalue()
    assert err_text.count(UNSUPPORTED_INPUT_MESSAGE) == 2
    assert UNSUPPORTED_KEYBOARD_MESSAGE in err_text
    assert "matlab.internal.engine.input" not in err_text
    assert "keyboard" not in backend.sessions[0].eval_history

    assert contains_keyboard_call("keyboard") is True
    assert contains_keyboard_call("x = 1; keyboard") is True
    assert contains_keyboard_call("a'; keyboard") is True
    assert contains_keyboard_call("disp('keyboard')") is False
    assert contains_keyboard_call("% keyboard") is False
    assert contains_keyboard_call("%{\nkeyboard\n%}") is False
    assert contains_keyboard_call("s.keyboard = 1") is False
    assert contains_keyboard_call("s . keyboard = 1") is False


def test_clc_intercept_cd_sync_and_ctrl_c_before_handle(tmp_path: Path) -> None:
    from unittest.mock import patch

    inst = _installation(tmp_path)
    subdir = tmp_path / "sub_pkg"
    subdir.mkdir()
    (subdir / "inner_fn.m").write_text("disp(1);\n", encoding="utf-8")

    backend: FakeSessionBackend

    def handler(code: str, _stdout: TextIO, _stderr: TextIO) -> None:
        if code.strip() == "cd sub_pkg":
            backend.sessions[-1].cwd = str(subdir)

    backend = FakeSessionBackend(default_handler=handler)
    cleared: list[bool] = []
    loc = DataLocation(root=tmp_path / "data", source="portable")
    panels = FakePanels(
        ["clc", "clc;", "cd sub_pkg", ".info", ".exit"],
        clear_screen=lambda: cleared.append(True),
    )

    code = run_repl(
        backend=backend,
        installation=inst,
        cwd=tmp_path,
        panels=panels,
        data_location=loc,
    )
    assert code == 0
    assert cleared == [True, True]
    assert "clc" not in backend.sessions[0].eval_history
    assert "clc;" not in backend.sessions[0].eval_history
    out_text = panels.output_stream.getvalue()
    assert f"Session CWD:   {subdir}" in out_text
    assert f"Data Dir:      {loc.root} (portable)" in out_text
    assert f"Config:        {loc.config_path}" in out_text
    assert f"Log:           {loc.app_log_path}" in out_text

    # Without custom clear_screen, clc writes CLEAR_SCREEN_SEQUENCE directly
    backend_seq = FakeSessionBackend()
    panels_seq = FakePanels(["clc", ".exit"])
    code_seq = run_repl(
        backend=backend_seq,
        installation=inst,
        cwd=tmp_path,
        panels=panels_seq,
    )
    assert code_seq == 0
    assert CLEAR_SCREEN_SEQUENCE in panels_seq.output_stream.getvalue()

    # Ctrl+C raised inside eval_async (before handle returned) must not raise UnboundLocalError
    def raise_before_handle(code: str, _stdout: TextIO, _stderr: TextIO) -> FakeExecutionHandle:
        if code == "long_task":
            raise KeyboardInterrupt
        return FakeExecutionHandle()

    backend_int = FakeSessionBackend(async_handler=raise_before_handle)
    panels_int = FakePanels(["long_task", ".exit"])
    code_int = run_repl(
        backend=backend_int,
        installation=inst,
        cwd=tmp_path,
        panels=panels_int,
    )
    assert code_int == 0
    assert "Execution cancelled" in panels_int.status_stream.getvalue()

    # Ctrl+C when cancel() or done() raises MatlabExecutionError stays in REPL and reports diagnostic
    class FailingCancelHandle(FakeExecutionHandle):
        def done(self) -> bool:
            if self._poll_count >= 1:
                raise KeyboardInterrupt
            self._poll_count += 1
            return False

        def cancel(self) -> bool:
            raise MatlabExecutionError("cancel failed")

    class FailingWaitHandle(FakeExecutionHandle):
        def done(self) -> bool:
            self._poll_count += 1
            if self._poll_count == 2:
                raise KeyboardInterrupt
            if self._poll_count >= 3:
                raise MatlabExecutionError("poll failed")
            return False

        def cancel(self) -> bool:
            return False

    def fail_on_cancel_handler(code: str, stdout: TextIO, _stderr: TextIO) -> FakeExecutionHandle:
        if code == "task1":
            return FailingCancelHandle()
        if code == "task2":
            return FailingWaitHandle()
        stdout.write("recovered\n")
        return FakeExecutionHandle()

    panels_cancel = FakePanels(["task1", "task2", "disp('ok')", ".exit"])
    code_cancel = run_repl(
        backend=FakeSessionBackend(async_handler=fail_on_cancel_handler),
        installation=inst,
        cwd=tmp_path,
        panels=panels_cancel,
    )
    assert code_cancel == 0
    assert "cancel failed" in panels_cancel.status_stream.getvalue()
    assert "poll failed" in panels_cancel.status_stream.getvalue()
    assert "recovered" in panels_cancel.output_stream.getvalue()

    # Verify run_repl wires MatlabCompleter with live Session CWD
    captured_completer: list[MatlabCompleter] = []

    def check_step(step: str) -> None:
        if step == "exit":
            items = [
                c.text
                for c in captured_completer[0].get_completions(
                    Document("inner_"),
                    CompleteEvent(completion_requested=True),
                )
            ]
            assert "inner_fn" in items

    session_backend = FakeSessionBackend(
        default_handler=lambda code, _o, _e: setattr(
            session_backend.sessions[-1], "cwd", str(subdir)
        )
        if code == "cd sub_pkg"
        else None
    )
    orig_completer_cls = MatlabCompleter

    def spy_completer(*, get_workspace_vars, get_cwd, meta_commands=()):  # type: ignore[no-untyped-def]
        comp = orig_completer_cls(
            get_workspace_vars=get_workspace_vars,
            get_cwd=get_cwd,
            meta_commands=meta_commands,
        )
        captured_completer.append(comp)
        return comp

    with patch("matlab_shell.repl.MatlabCompleter", side_effect=spy_completer):
        rc = run_repl(
            backend=session_backend,
            installation=inst,
            cwd=tmp_path,
            panels=FakePanels(["cd sub_pkg", "exit"], on_step=check_step),
        )
    assert rc == 0


def test_shell_escape_passthrough(tmp_path: Path) -> None:
    inst = _installation(tmp_path)
    backend = _make_stateful_workspace_backend()
    panels = FakePanels(["!echo hello_shell", "exit"])

    code = run_repl(
        backend=backend,
        installation=inst,
        cwd=tmp_path,
        panels=panels,
    )

    assert code == 0
    assert panels.output_stream.getvalue() == "hello_shell\n"
    assert "!echo hello_shell" in backend.sessions[0].eval_history
