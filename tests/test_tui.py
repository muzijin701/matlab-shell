"""Exercise single-terminal panels, built-in CUA Editor, and Shared Session updates."""

from __future__ import annotations

import codecs
import ctypes
import io
import json
import os
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event
from types import SimpleNamespace
from typing import TextIO

import pytest
from prompt_toolkit.clipboard import ClipboardData, InMemoryClipboard
from prompt_toolkit.data_structures import Size
from prompt_toolkit.input import PipeInput, create_pipe_input
from prompt_toolkit.output import DummyOutput

from matlab_shell.cli import run_cli
from matlab_shell.discovery import MatlabInstallation
from matlab_shell.errors import MatlabExecutionError
from matlab_shell.repl import run_repl
from matlab_shell.session_state import WORKSPACE_QUERY
from matlab_shell.tui import TerminalPanels
from matlab_shell.tui_clipboard import _win_write_clipboard
from matlab_shell.tui_files import MAX_EDITOR_FILE_BYTES, read_text_file, write_text_file
from tests.fakes import FakeExecutionHandle, FakeSessionBackend, ScriptedPromptDriver
from tests.test_discovery import make_fake_matlab_root


def wait_until(predicate: Callable[[], bool]) -> None:
    deadline = time.monotonic() + 5
    while not predicate():
        if time.monotonic() >= deadline:
            raise AssertionError("Terminal did not reach the expected state")
        time.sleep(0.01)


class ResizableOutput(DummyOutput):
    size = Size(rows=48, columns=80)

    def get_size(self) -> Size:
        return self.size


def rendered_label(panels: TerminalPanels, label: str) -> tuple[int, int] | None:
    screen = panels.app.renderer.last_rendered_screen
    if screen is None:
        return None
    for row, cells in screen.data_buffer.items():
        text = "".join(cells[column].char or " " for column in range(panels.app.output.get_size().columns))
        column = text.find(label)
        if column >= 0:
            return column + 1, row + 1
    return None


def click_label(panels: TerminalPanels, terminal: PipeInput, label: str) -> None:
    try:
        wait_until(lambda: rendered_label(panels, label) is not None)
    except AssertionError as exc:
        lines = panels.app.renderer.last_rendered_screen
        screen = [] if lines is None else [
            "".join(cells[column].char for column in sorted(cells))
            for _, cells in sorted(lines.data_buffer.items())
        ]
        raise AssertionError(f"{label!r} is missing from the rendered terminal: {screen}") from exc
    position = rendered_label(panels, label)
    assert position is not None
    column, row = position
    terminal.send_text(f"\x1b[<0;{column};{row}M\x1b[<0;{column};{row}m")


def test_repl_refreshes_after_a_command_changes_state_then_fails(tmp_path: Path) -> None:
    root = make_fake_matlab_root(tmp_path, "R2026a")
    moved = tmp_path / "subfolder"
    moved.mkdir()
    variables: list[str] = []

    def evaluate(code: str, stdout: TextIO, _stderr: TextIO) -> None:
        if code == "cd subfolder; x = 1; error('boom')":
            backend.sessions[0].cd(str(moved))
            variables.append("x")
            raise MatlabExecutionError("boom")
        if "who" in code:
            stdout.write("\n".join(variables))

    backend = FakeSessionBackend(default_handler=evaluate)
    out, err = io.StringIO(), io.StringIO()
    result = run_cli(
        [],
        backend=backend,
        cwd=tmp_path,
        env={"MATLAB_SHELL_ROOT": str(root)},
        stdout=out,
        stderr=err,
        prompt_driver=ScriptedPromptDriver(["cd subfolder; x = 1; error('boom')", ".info", ".exit"]),
        history_path=tmp_path / "history",
        config_path=tmp_path / "missing.toml",
    )
    assert result == 0
    assert f"Session CWD:   {moved}" in out.getvalue()
    assert "boom" in err.getvalue()


def test_read_and_write_text_files_preserves_encoding_and_rejects_bad_inputs(tmp_path: Path) -> None:
    lf_json = tmp_path / "data.json"
    lf_json.write_bytes(b'{"a": 1}\n')
    doc_json = read_text_file(lf_json)
    assert doc_json.encoding == "utf-8"
    assert doc_json.line_endings == ("\n",)
    assert doc_json.text == '{"a": 1}\n'

    crlf_txt = tmp_path / "notes.txt"
    crlf_txt.write_bytes(b"line1\r\nline2\r\n")
    doc_txt = read_text_file(crlf_txt)
    assert doc_txt.line_endings == ("\r\n", "\r\n")
    assert doc_txt.newline_label == "CRLF"
    write_text_file(doc_txt, "alpha\nbeta\n")
    assert crlf_txt.read_bytes() == b"alpha\r\nbeta\r\n"

    utf16_file = tmp_path / "u16.txt"
    utf16_file.write_bytes("hello\r\n世界".encode("utf-16"))
    doc_u16 = read_text_file(utf16_file)
    assert doc_u16.encoding in {"utf-16-le", "utf-16-be"}
    assert "世界" in doc_u16.text

    with pytest.raises(FileNotFoundError):
        read_text_file(tmp_path / "missing.txt")

    binary_file = tmp_path / "data.mat"
    binary_file.write_bytes(b"MATLAB 5.0\x00\x01\x02")
    with pytest.raises(ValueError, match="Binary"):
        read_text_file(binary_file)

    big_file = tmp_path / "big.txt"
    big_file.write_bytes(b"a" * (MAX_EDITOR_FILE_BYTES + 1))
    with pytest.raises(ValueError, match="too large"):
        read_text_file(big_file)


def test_save_preserves_bom_and_individual_line_endings(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "mixed.m"
    original = "a\r\nb\nc\rd"
    path.write_bytes(codecs.BOM_UTF16_BE + original.encode("utf-16-be"))
    doc = read_text_file(path)
    assert doc.newline_label == "Mixed"
    assert write_text_file(doc, doc.text) == doc
    assert path.read_bytes() == codecs.BOM_UTF16_BE + original.encode("utf-16-be")

    saved = write_text_file(doc, "a\nafter a\nb\nchanged c\nd\n")
    expected = "a\r\nafter a\r\nb\nchanged c\rd\r"
    assert path.read_bytes() == codecs.BOM_UTF16_BE + expected.encode("utf-16-be")
    assert read_text_file(path) == saved
    assert write_text_file(saved, saved.text) == saved

    without_bom = tmp_path / "without-bom.m"
    without_bom.write_bytes("first\r\nsecond".encode("utf-16-le"))
    write_text_file(read_text_file(without_bom), "first\nchanged")
    assert without_bom.read_bytes() == "first\r\nchanged".encode("utf-16-le")

    def deny_replace(_source: Path, _target: Path) -> None:
        raise PermissionError("File is busy")

    monkeypatch.setattr(os, "replace", deny_replace)
    with pytest.raises(PermissionError, match="File is busy"):
        write_text_file(saved, "do not overwrite")
    assert path.read_bytes() == codecs.BOM_UTF16_BE + expected.encode("utf-16-be")
    assert set(tmp_path.iterdir()) == {path, without_bom}


def test_windows_clipboard_prepares_unicode_data_before_emptying(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[str] = []
    memory = ctypes.create_string_buffer(64)

    def api(name: str, result: int) -> Callable[..., int]:
        def call(*args: object) -> int:
            calls.append(name)
            if name == "OpenClipboard":
                assert args == (17,)
            if name == "SetClipboardData":
                assert args == (13, 21)
                data = "hello\r\n世界\0".encode("utf-16-le")
                assert memory.raw[:len(data)] == data
            return result
        return call

    user32 = SimpleNamespace(
        CreateWindowExW=api("CreateWindowExW", 17),
        DestroyWindow=api("DestroyWindow", 1),
        OpenClipboard=api("OpenClipboard", 1),
        CloseClipboard=api("CloseClipboard", 1),
        EmptyClipboard=api("EmptyClipboard", 1),
        SetClipboardData=api("SetClipboardData", 21),
    )
    kernel32 = SimpleNamespace(
        GlobalAlloc=api("GlobalAlloc", 21),
        GlobalLock=api("GlobalLock", ctypes.addressof(memory)),
        GlobalUnlock=api("GlobalUnlock", 1),
        GlobalFree=api("GlobalFree", 1),
    )
    monkeypatch.setattr(ctypes, "windll", SimpleNamespace(user32=user32, kernel32=kernel32), raising=False)
    assert _win_write_clipboard("hello\n世界")
    assert calls == [
        "GlobalAlloc", "GlobalLock", "GlobalUnlock", "CreateWindowExW", "OpenClipboard",
        "EmptyClipboard", "SetClipboardData", "CloseClipboard", "DestroyWindow",
    ]

    calls.clear()
    user32.CreateWindowExW = api("CreateWindowExW", 0)
    assert not _win_write_clipboard("new text")
    assert calls == ["GlobalAlloc", "GlobalLock", "GlobalUnlock", "CreateWindowExW", "GlobalFree"]


def test_terminal_opens_scripts_navigates_and_refreshes_shared_state(tmp_path: Path) -> None:
    original = tmp_path / "original"
    destination = original / "subfolder"
    destination.mkdir(parents=True)
    for index in range(60):
        (original / f"file-{index:02d}.txt").touch()
    script = destination / "hello world.m"
    script.write_text("disp('hello')\n", encoding="utf-8")
    notes = destination / "notes.md"
    notes.write_text("# Notes\n", encoding="utf-8")
    remote = {"cwd": original, "value": "1"}

    def evaluate(code: str, stdout: TextIO, _stderr: TextIO) -> FakeExecutionHandle:
        if code == WORKSPACE_QUERY:
            data = json.dumps(
                [
                    str(remote["cwd"]),
                    {"name": "x", "class": "double", "size": [1, 1]},
                    [["x", remote["value"]]],
                    [],
                ]
            )
            stdout.write(data)
        elif code == f"cd('{destination}');":
            remote["cwd"] = destination
        elif code == "cd ..":
            remote["cwd"] = original
        return FakeExecutionHandle()

    backend = FakeSessionBackend(async_handler=evaluate, shared_sessions=("Desktop",))
    with create_pipe_input() as terminal:
        panels = TerminalPanels(
            cwd=tmp_path,
            history_path=tmp_path / "history",
            terminal_input=terminal,
            terminal_output=DummyOutput(),
            refresh_interval=0.08,
            clipboard=InMemoryClipboard(),
        )
        first_frame = Event()

        def on_render(_app: object) -> None:
            if panels._awaiting and "1×1 double" in panels.workspace_text:
                first_frame.set()

        panels.app.after_render += on_render

        def drive_terminal() -> None:
            try:
                assert first_frame.wait(5), "The initial MATLAB state was not rendered"
                assert panels.command.buffer.complete_while_typing() is False
                assert panels._transcript_window.content.is_focusable() is False

                terminal.send_text("\x1b[<65;5;5M" * 8)
                wait_until(lambda: panels.files.scroll_row > 0
                           and rendered_label(panels, "subfolder") is None)
                terminal.send_text("\x1b[<64;5;5M" * 8)
                wait_until(lambda: rendered_label(panels, "subfolder") is not None)

                # Double-click destination folder in Files Pane (starts at row 4 because of narrow tab bar).
                entry = next(item for item in panels._file_tree.entries if item.path == destination)
                row = panels._file_tree.entries.index(entry) + 4
                terminal.send_text(f"\x1b[<0;5;{row}M\x1b[<0;5;{row}m" * 2)
                wait_until(lambda: panels._awaiting and panels._file_tree.cwd == destination)

                # Focus Command Area directly and open a non-.m text file.
                panels._schedule(panels.app.layout.focus, panels.command)
                wait_until(lambda: panels.app.layout.has_focus(panels.command.buffer))
                terminal.send_text('.open "notes.md"\r')
                wait_until(lambda: panels._awaiting and panels._editor_path == notes)
                # .open automatically focuses Editor Pane, and Esc returns to Command Area.
                wait_until(lambda: panels.app.layout.has_focus(panels.editor.buffer))
                assert panels.editor.buffer.read_only() is False
                assert "# Notes" in panels.editor.text

                terminal.send_text("\x1b")  # Esc -> back to Command Area
                wait_until(lambda: panels.app.layout.has_focus(panels.command.buffer))
                terminal.send_text(".close\r")
                wait_until(lambda: panels._awaiting and panels._editor_path is None)

                # Inspect Workspace variable with a double-click after selecting its tab.
                terminal.send_text("\x1b[<0;11;1M\x1b[<0;11;1m")  # Click [ Workspace ] tab on narrow terminal
                wait_until(lambda: panels._show_workspace() and not panels._show_files())
                wait_until(lambda: panels.app.layout.has_focus(panels.workspace_control))
                click_label(panels, terminal, "1×1 double")
                click_label(panels, terminal, "1×1 double")
                wait_until(
                    lambda: "x" in backend.sessions[0].inspect_history
                    and ">> disp(x)" in panels.transcript_buffer.text
                )

                # Shared Session clc forwards to MATLAB Desktop.
                panels._schedule(panels.app.layout.focus, panels.command)
                wait_until(lambda: panels.app.layout.has_focus(panels.command.buffer))
                terminal.send_text("clc\r")
                wait_until(lambda: "clc" in backend.sessions[0].eval_history)

                # Remote Desktop change reflects automatically.
                remote.update(cwd=destination, value="2")
                wait_until(
                    lambda: panels._file_tree.cwd == destination
                    and "1×1 double 2" in panels.workspace_text
                )
                assert backend.sessions[0].is_shared
                assert f"cd('{destination}');" in backend.sessions[0].eval_history
            finally:
                panels._schedule(panels._request_exit)

        with ThreadPoolExecutor() as executor:
            driver = executor.submit(drive_terminal)
            assert (
                panels.run(
                    lambda: run_repl(
                        backend=backend,
                        installation=MatlabInstallation(tmp_path, "R2026a", "26.1", "test"),
                        cwd=tmp_path,
                        stdout=panels.output_stream,
                        stderr=panels.output_stream,
                        history_path=tmp_path / "history",
                        attach_name="Desktop",
                        clear_screen=panels.clear_output,
                        panels=panels,
                    )
                )
                == 0
            )
            driver.result()
    assert backend.sessions[0].closed


def test_editor_cua_editing_save_find_and_unsaved_confirm(tmp_path: Path) -> None:
    target = tmp_path / "memo.txt"
    target.write_bytes(b"hello world\r\nsecond line\r\n")
    (tmp_path / "other.txt").write_text("other file", encoding="utf-8")

    def evaluate(code: str, stdout: TextIO, _stderr: TextIO) -> FakeExecutionHandle:
        if code == WORKSPACE_QUERY:
            stdout.write(json.dumps([str(tmp_path), [], [], []]))
        return FakeExecutionHandle()

    backend = FakeSessionBackend(async_handler=evaluate)
    clipboard = InMemoryClipboard()
    with create_pipe_input() as terminal:
        panels = TerminalPanels(
            cwd=tmp_path,
            history_path=tmp_path / "history",
            editing_mode="vi",  # Must NOT affect Editor Pane
            terminal_input=terminal,
            terminal_output=DummyOutput(),
            clipboard=clipboard,
        )
        ready = Event()
        panels.app.after_render += lambda _app: ready.set() if panels._awaiting else None

        def drive() -> None:
            try:
                assert ready.wait(5)
                terminal.send_text('.open "memo.txt"\r')
                wait_until(
                    lambda: panels._editor_path == target
                    and panels.app.layout.has_focus(panels.editor.buffer)
                )

                # Type, undo, redo, copy selection without interrupting MATLAB, paste, find, and Ctrl+S save.
                terminal.send_text("XYZ ")
                wait_until(lambda: panels.editor.text.startswith("XYZ hello"))
                assert panels.is_editor_dirty is True

                terminal.send_text("\x1a")  # Ctrl+Z undo last typed char (' ')
                wait_until(lambda: panels.editor.text.startswith("XYZhello"))
                terminal.send_text("\x19")  # Ctrl+Y redo
                wait_until(lambda: panels.editor.text.startswith("XYZ hello"))

                terminal.send_text("\x01")  # Ctrl+A select all
                terminal.send_text("\x03")  # Ctrl+C copy selection (must NOT cancel!)
                wait_until(lambda: clipboard.get_data().text.startswith("XYZ hello"))

                terminal.send_text("\x06second\r")  # Ctrl+F find 'second'
                wait_until(lambda: panels._search_active)
                terminal.send_text("\x1b")  # Esc closes find bar back to editor
                wait_until(lambda: not panels._search_active)

                terminal.send_text("\x13")  # Ctrl+S explicit save
                wait_until(lambda: not panels.is_editor_dirty)
                assert target.read_bytes() == b"XYZ hello world\r\nsecond line\r\n"

                # Modify again, Ctrl+W triggers unsaved confirmation, 'd' discards & closes.
                terminal.send_text("!")
                wait_until(lambda: panels.is_editor_dirty)
                terminal.send_text("\x17")  # Ctrl+W
                wait_until(lambda: panels._pending_confirm is not None)
                terminal.send_text("d")
                wait_until(lambda: panels._pending_confirm is None and panels._editor_path is None)
                assert target.read_bytes() == b"XYZ hello world\r\nsecond line\r\n"

                # Reopen, edit, try .exit -> confirm -> cancel ('c'), then confirm again -> save ('s').
                terminal.send_text('.open "memo.txt"\r')
                wait_until(lambda: panels._editor_path == target)
                terminal.send_text("FINAL ")
                wait_until(
                    lambda: panels.is_editor_dirty
                    and rendered_label(panels, " ● Save ") is not None
                )
                terminal.send_text("\x1b")  # Esc back to Command Area
                wait_until(lambda: panels.app.layout.has_focus(panels.command.buffer))
                terminal.send_text('.open "./memo.txt"\r')
                wait_until(lambda: panels.app.layout.has_focus(panels.editor.buffer))
                assert panels.editor.text.startswith("FINAL XYZ ")
                assert panels._pending_confirm is None
                click_label(panels, terminal, " Edit ▾ ")
                wait_until(lambda: panels._editor_menu_open)
                click_label(panels, terminal, " Undo ")
                wait_until(
                    lambda: panels.editor.text.startswith("FINALXYZ") and not panels._editor_menu_open
                )
                click_label(panels, terminal, " Edit ▾ ")
                wait_until(lambda: panels._editor_menu_open)
                click_label(panels, terminal, " Redo ")
                wait_until(lambda: panels.editor.text.startswith("FINAL XYZ "))
                terminal.send_text("\x1b")
                wait_until(lambda: panels.app.layout.has_focus(panels.command.buffer))
                terminal.send_text(".open other.txt\r")
                wait_until(lambda: panels._pending_confirm is not None)
                pending = panels._pending_confirm
                wait_until(lambda: rendered_label(panels, "Cancel (Esc)") is not None)
                click_label(panels, terminal, " Close ")
                click_label(panels, terminal, "Cancel (Esc)")
                wait_until(lambda: panels._pending_confirm is None and panels._awaiting)
                assert pending is not None and pending.prompt.endswith("before opening other.txt?")
                assert panels._editor_path == target and panels.is_editor_dirty
                assert panels.app.layout.has_focus(panels.command.buffer)
                terminal.send_text(".exit\r")
                try:
                    wait_until(lambda: panels._pending_confirm is not None)
                except AssertionError as exc:
                    raise AssertionError(
                        f"Exit confirmation missing. Input: {panels.command.text!r}. "
                        f"Output: {panels.transcript_buffer.text!r}"
                    ) from exc
                terminal.send_text("c")  # Cancel exit
                wait_until(lambda: panels._pending_confirm is None and panels._awaiting)

                terminal.send_text(".exit\r")
                wait_until(lambda: panels._pending_confirm is not None)
                terminal.send_text("s")  # Save and exit
            except BaseException:
                panels._schedule(panels._request_exit)
                raise

        with ThreadPoolExecutor() as executor:
            driver = executor.submit(drive)
            assert (
                panels.run(
                    lambda: run_repl(
                        backend=backend,
                        installation=MatlabInstallation(tmp_path, "R2026a", "26.1", "test"),
                        cwd=tmp_path,
                        stdout=panels.output_stream,
                        stderr=panels.output_stream,
                        history_path=tmp_path / "history",
                        editing_mode="vi",
                        clear_screen=panels.clear_output,
                        panels=panels,
                    )
                )
                == 0
            )
            driver.result()

    assert target.read_bytes().startswith(b"FINAL XYZ hello world\r\n")


def test_command_history_output_scroll_and_resizing(tmp_path: Path) -> None:
    script = tmp_path / "colors.m"
    script.write_text("function x = fun()\nx = 12345;\nend\n", encoding="utf-8")
    output = ResizableOutput()
    long_running = FakeExecutionHandle(on_done=lambda _: False)

    def evaluate(code: str, stdout: TextIO, _stderr: TextIO) -> FakeExecutionHandle:
        if code == WORKSPACE_QUERY:
            vars_data = [
                {"name": name, "class": "double", "size": [1, 1]}
                for name in ("measurementMean", "x")
            ]
            stdout.write(json.dumps([str(tmp_path), vars_data, [["measurementMean", "41"], ["x", "42"]], []]))
        elif code == "disp(12345)":
            stdout.write("".join(f"Output line {row}\n" for row in range(100)))
        elif code == "pause(99)":
            return long_running
        return FakeExecutionHandle()

    with create_pipe_input() as terminal:
        panels = TerminalPanels(
            cwd=tmp_path, history_path=tmp_path / "history", terminal_input=terminal,
            terminal_output=output, clipboard=InMemoryClipboard(),
        )

        def drive() -> None:
            try:
                wait_until(lambda: panels._awaiting)
                click_label(panels, terminal, "Workspace")
                wait_until(lambda: rendered_label(panels, "Value") is not None
                           and rendered_label(panels, "41") is not None
                           and rendered_label(panels, "42") is not None)
                click_label(panels, terminal, "Command")
                wait_until(lambda: panels.app.layout.has_focus(panels.command.buffer))
                terminal.send_text("disp(12345)\r")
                window = panels._transcript_window
                wait_until(
                    lambda: panels._awaiting
                    and "Output line 99" in panels.transcript_buffer.text
                    and window.render_info is not None
                    and window.vertical_scroll > 20
                    and rendered_label(panels, "Output line 99") is not None
                )
                bottom = window.vertical_scroll
                terminal.send_text("\x1b[5~")
                wait_until(lambda: window.vertical_scroll < bottom)
                terminal.send_text("\x1b[6~")
                wait_until(lambda: window.vertical_scroll == bottom and panels._transcript_follow)
                transcript = panels.transcript_buffer.document
                code_row = next(i for i, line in enumerate(transcript.lines) if line == ">> disp(12345)")
                code_fragments = panels._transcript_lexer.lex_document(transcript)(code_row)
                assert any(style.startswith("class:pygments.") for style, _ in code_fragments)
                next_row = panels._transcript_lexer.lex_document(transcript)(code_row + 1)
                assert [(style, text) for style, text in next_row if text] == [("", "Output line 0")]

                terminal.send_text("\x12")
                wait_until(lambda: panels.app.layout.has_focus(panels.command_search.control))
                terminal.send_text("12345\r")
                wait_until(lambda: panels.command.text == "disp(12345)"
                           and panels.app.layout.has_focus(panels.command.buffer))
                terminal.send_text("\x03.open colors.m\r")
                wait_until(lambda: panels._editor_path == script and panels._command_height().max == 15)
                wait_until(lambda: (position := rendered_label(panels, "Command")) is not None
                           and position[1] == 33)
                lexer = panels.editor.control.lexer
                highlighted = lexer.lex_document(panels.editor.buffer.document)(0)
                assert ("class:pygments.keyword", "function") in highlighted

                output.size = Size(rows=10, columns=80)
                panels.app.invalidate()
                wait_until(lambda: panels._command_height().max == 5 and rendered_label(panels, " Save "))
                output.size = Size(rows=6, columns=80)
                panels.app.invalidate()
                wait_until(lambda: panels._compact_main() and not panels._show_command())
                click_label(panels, terminal, " Command   Editor ")
                wait_until(lambda: panels._show_command() and panels._command_focused())
                output.size = Size(rows=4, columns=80)
                panels.app.invalidate()
                wait_until(lambda: rendered_label(panels, ">> ") is not None)
                output.size = Size(rows=48, columns=80)
                panels.app.invalidate()
                wait_until(lambda: panels._awaiting and panels._show_editor()
                           and panels._command_height().max == 15
                           and rendered_label(panels, "colors.m") is not None)

                terminal.send_text("pause(99)\r")
                wait_until(lambda: rendered_label(panels, " Interrupt ") is not None)
                click_label(panels, terminal, "colors.m")
                wait_until(lambda: panels.app.layout.has_focus(panels.editor.buffer))
                terminal.send_text("\x03Q")
                wait_until(lambda: panels.editor.text.startswith("Q"))
                assert not panels._cancel.is_set() and not long_running.cancelled
                terminal.send_text("\x1a")
                click_label(panels, terminal, " Interrupt ")
                wait_until(lambda: long_running.cancelled and panels._awaiting)
                assert panels.editor.text == script.read_text(encoding="utf-8")
            finally:
                panels._schedule(panels._request_exit)

        with ThreadPoolExecutor() as executor:
            driver = executor.submit(drive)
            assert panels.run(lambda: run_repl(
                backend=FakeSessionBackend(async_handler=evaluate),
                installation=MatlabInstallation(tmp_path, "R2026a", "26.1", "test"),
                cwd=tmp_path, stdout=panels.output_stream, stderr=panels.output_stream,
                history_path=tmp_path / "history", panels=panels,
            )) == 0
            driver.result()


def test_tui_multi_shared_session_ctrl_c_and_early_eof_no_deadlock(tmp_path: Path) -> None:
    backend = FakeSessionBackend(shared_sessions=("S1", "S2"))
    with create_pipe_input() as terminal:
        panels = TerminalPanels(
            cwd=tmp_path,
            history_path=tmp_path / "history",
            terminal_input=terminal,
            terminal_output=DummyOutput(),
            clipboard=InMemoryClipboard(),
        )
        prompted = Event()
        panels.app.after_render += (
            lambda _app: prompted.set()
            if panels._awaiting and "Select session" in panels._prompt_message
            else None
        )

        def cancel_selection() -> None:
            assert prompted.wait(5)
            terminal.send_text("\x03")  # Ctrl+C cancels Shared Session picker cleanly

        with ThreadPoolExecutor() as executor:
            driver = executor.submit(cancel_selection)
            with pytest.raises(Exception, match="Shared Session selection cancelled"):
                panels.run(
                    lambda: run_repl(
                        backend=backend,
                        installation=MatlabInstallation(tmp_path, "R2026a", "26.1", "test"),
                        cwd=tmp_path,
                        stdout=panels.output_stream,
                        stderr=panels.output_stream,
                        history_path=tmp_path / "history",
                        attach_name="",
                        clear_screen=panels.clear_output,
                        panels=panels,
                    )
                )
            driver.result()

    # Early EOFError before pre_run must return cleanly instead of blocking on outcome.result().
    with create_pipe_input() as terminal:
        panels2 = TerminalPanels(
            cwd=tmp_path,
            history_path=tmp_path / "history2",
            terminal_input=terminal,
            terminal_output=DummyOutput(),
            clipboard=InMemoryClipboard(),
        )
        panels2.app.run = lambda **_kw: (_ for _ in ()).throw(EOFError())  # type: ignore[method-assign]
        assert panels2.run(lambda: 0) == 0


def test_interactive_requires_tty_and_tui_flag_is_removed(tmp_path: Path) -> None:
    root = make_fake_matlab_root(tmp_path, "R2026a")
    backend = FakeSessionBackend()
    err = io.StringIO()
    result = run_cli(
        [],
        backend=backend,
        cwd=tmp_path,
        env={"MATLAB_SHELL_ROOT": str(root)},
        stdout=io.StringIO(),
        stderr=err,
        config_path=tmp_path / "missing.toml",
    )
    assert result == 1
    assert "requires a terminal" in err.getvalue()
    assert "msh -c" in err.getvalue()
    assert backend.start_calls == []

    with pytest.raises(SystemExit) as exc_info:
        run_cli(["--tui"], backend=backend, cwd=tmp_path)
    assert exc_info.value.code == 2


def test_dual_theme_switching_cjk_status_and_error_stream_styling(tmp_path: Path) -> None:
    from prompt_toolkit.utils import get_cwidth

    from matlab_shell.tui_theme import DARK_PALETTE, LIGHT_PALETTE, load_appearance_mode

    cjk_dir = tmp_path / "中文测试目录_非常长的子目录名称用于验证截断"
    cjk_dir.mkdir()
    appearance_file = tmp_path / "appearance.json"

    def evaluate(code: str, stdout: TextIO, _stderr: TextIO) -> FakeExecutionHandle:
        if code == WORKSPACE_QUERY:
            stdout.write(json.dumps([str(cjk_dir), [], [], []]))
        return FakeExecutionHandle()

    backend = FakeSessionBackend(async_handler=evaluate)
    output = ResizableOutput()
    output.size = Size(rows=24, columns=72)
    with create_pipe_input() as terminal:
        panels = TerminalPanels(
            cwd=cjk_dir,
            history_path=tmp_path / "history",
            terminal_input=terminal,
            terminal_output=output,
            clipboard=InMemoryClipboard(),
            appearance_path=appearance_file,
            detect_dark=lambda: True,
        )

        def drive() -> None:
            try:
                wait_until(lambda: panels._awaiting)
                # Default Pygments light-background theme is disabled; body stays high-contrast.
                assert panels._is_dark is True
                op_attrs = panels.app.renderer.style.get_attrs_for_style_str("class:pygments.operator")
                assert op_attrs.color != "666666"
                attrs = panels.app.renderer.style.get_attrs_for_style_str("class:editor.body")
                assert attrs.color == DARK_PALETTE.foreground.lstrip("#")

                # Status bar fits within terminal columns even with CJK path.
                status_cells = sum(get_cwidth(fragment[1]) for fragment in panels._status())
                assert status_cells <= output.size.columns

                # Clicking theme pill cycles Auto -> Light -> Dark and persists appearance.json.
                wait_until(lambda: rendered_label(panels, " Auto ") is not None)
                click_label(panels, terminal, " Auto ")
                wait_until(lambda: panels._theme_mode == "light" and not panels._is_dark)
                light_attrs = panels.app.renderer.style.get_attrs_for_style_str("class:editor.body")
                assert light_attrs.color == LIGHT_PALETTE.foreground.lstrip("#")
                assert load_appearance_mode(appearance_file) == "light"

                click_label(panels, terminal, " Light ")
                wait_until(lambda: panels._theme_mode == "dark" and panels._is_dark)
                assert load_appearance_mode(appearance_file) == "dark"

                # Meta-Command errors & warnings use error/warning styles while startup info uses info.
                terminal.send_text(".unknown\r")
                wait_until(lambda: "Unknown meta-command" in panels.transcript_buffer.text)
                doc = panels.transcript_buffer.document
                err_row = next(
                    i for i, line in enumerate(doc.lines) if "Unknown meta-command" in line
                )
                err_frags = panels._transcript_lexer.lex_document(doc)(err_row)
                assert any("output.error" in style for style, _ in err_frags)
                ready_row = next(i for i, line in enumerate(doc.lines) if "ready." in line)
                ready_frags = panels._transcript_lexer.lex_document(doc)(ready_row)
                assert any("output.info" in style for style, _ in ready_frags)
            finally:
                panels._schedule(panels._request_exit)

        with ThreadPoolExecutor() as executor:
            driver = executor.submit(drive)
            assert (
                panels.run(
                    lambda: run_repl(
                        backend=backend,
                        installation=MatlabInstallation(tmp_path, "R2026a", "26.1", "test"),
                        cwd=cjk_dir,
                        stdout=panels.output_stream,
                        stderr=panels.status_stream,
                        history_path=tmp_path / "history",
                        panels=panels,
                    )
                )
                == 0
            )
            driver.result()

    # Explicit config theme overrides persisted appearance.json.
    with create_pipe_input() as terminal:
        panels_override = TerminalPanels(
            cwd=tmp_path,
            history_path=tmp_path / "history2",
            terminal_input=terminal,
            terminal_output=DummyOutput(),
            theme_mode="light",
            appearance_path=appearance_file,
            detect_dark=lambda: True,
        )
        assert panels_override._theme_mode == "light"
        assert panels_override._is_dark is False


def test_command_multiline_prefix_and_micro_editor_shortcuts(tmp_path: Path) -> None:
    m_file = tmp_path / "script.m"
    m_file.write_text("alpha\nbeta\nalpha\n", encoding="utf-8")
    py_file = tmp_path / "helper.py"
    py_file.write_text("value = 1\n", encoding="utf-8")

    def evaluate(code: str, stdout: TextIO, _stderr: TextIO) -> FakeExecutionHandle:
        if code == WORKSPACE_QUERY:
            stdout.write(json.dumps([str(tmp_path), [], [], []]))
        elif "for k = 1:2" in code:
            stdout.write("1\n2\n")
        return FakeExecutionHandle()

    backend = FakeSessionBackend(async_handler=evaluate)
    clipboard = InMemoryClipboard()
    with create_pipe_input() as terminal:
        panels = TerminalPanels(
            cwd=tmp_path,
            history_path=tmp_path / "history",
            terminal_input=terminal,
            terminal_output=ResizableOutput(),
            clipboard=clipboard,
        )

        def drive() -> None:
            try:
                wait_until(lambda: panels._awaiting)
                # Multiline Command Input displays `... ` on line 2+, while echo stays clean.
                terminal.send_text("for k = 1:2\rdisp(k)\r")
                wait_until(lambda: panels.command.buffer.document.line_count == 3)
                assert panels._command_line_prefix(0, 0)[0][1] == ">> "
                assert panels._command_line_prefix(1, 0)[0][1] == "... "
                terminal.send_text("end\r")
                wait_until(lambda: panels._awaiting and "disp(k)" in panels.transcript_buffer.text)
                assert "... disp(k)" not in panels.transcript_buffer.text

                # Open .m file and exercise micro shortcuts.
                terminal.send_text(".open script.m\r")
                wait_until(
                    lambda: panels._editor_path == m_file
                    and panels.app.layout.has_focus(panels.editor.buffer)
                )

                # Ctrl+F searches, Esc closes bar, Ctrl+N / Ctrl+P navigate matches.
                terminal.send_text("\x06alpha\r")
                wait_until(lambda: panels._search_active)
                terminal.send_text("\x1b")
                wait_until(lambda: not panels._search_active)
                first_pos = panels.editor.buffer.cursor_position
                terminal.send_text("\x0e")  # Ctrl+N -> next match
                wait_until(lambda: panels.editor.buffer.cursor_position != first_pos)
                terminal.send_text("\x10")  # Ctrl+P -> previous match
                wait_until(lambda: panels.editor.buffer.cursor_position == first_pos)

                # Ctrl+L opens Go to line bar, jumps and clamps to line 3.
                terminal.send_text("\x0c99\r")
                wait_until(
                    lambda: not panels._goto_active
                    and panels.editor.buffer.document.cursor_position_row == 2
                )

                # Ctrl+Home -> line 0, Ctrl+D duplicates line, Alt+Down moves line down, Ctrl+K cuts line.
                terminal.send_text("\x1b[1;5H")  # Ctrl+Home
                wait_until(lambda: panels.editor.buffer.cursor_position == 0)
                terminal.send_text("\x04")  # Ctrl+D
                wait_until(lambda: panels.editor.text == "alpha\nalpha\nbeta\nalpha\n")

                terminal.send_text("\x1b[1;5H")  # Ctrl+Home
                wait_until(lambda: panels.editor.buffer.cursor_position == 0)
                terminal.send_text("\x1b/")  # Alt+/ comment line 1 with `% `
                wait_until(lambda: panels.editor.text.startswith("% alpha\n"))
                terminal.send_text("\x1b/")  # Alt+/ uncomments
                wait_until(lambda: panels.editor.text.startswith("alpha\n"))

                terminal.send_text("\x1b\x1b[B")  # Alt+Down moves line 0 down to line 1
                wait_until(lambda: panels.editor.buffer.document.cursor_position_row == 1)
                terminal.send_text("\x1b\x1b[B")  # Alt+Down moves line 1 ("alpha") past "beta"
                wait_until(lambda: panels.editor.text == "alpha\nbeta\nalpha\nalpha\n")
                terminal.send_text("\x1b\x1b[A")  # Alt+Up moves it back up to line 1
                wait_until(lambda: panels.editor.text == "alpha\nalpha\nbeta\nalpha\n")
                terminal.send_text("\x1b\x1b[B")  # Move back to line 2 ("alpha\nbeta\nalpha\nalpha\n")
                wait_until(lambda: panels.editor.text == "alpha\nbeta\nalpha\nalpha\n")

                terminal.send_text("\x0b")  # Ctrl+K cuts current line ("alpha\n")
                wait_until(lambda: panels.editor.text == "alpha\nbeta\nalpha\n")
                assert clipboard.get_data().text == "alpha\n"

                # Ctrl+Shift+Right selects word, Ctrl+D duplicates selection.
                terminal.send_text("\x1b[1;5H")
                wait_until(lambda: panels.editor.buffer.cursor_position == 0)
                terminal.send_text("\x1b[1;6C")  # Ctrl+Shift+Right
                wait_until(lambda: panels.editor.buffer.selection_state is not None)
                terminal.send_text("\x04")  # Duplicate selected "alpha"
                wait_until(
                    lambda: panels.editor.text.startswith("alphaalpha\n")
                    and rendered_label(panels, " ● Save ") is not None
                )

                # Non-overlapping Edit menu triggers Comment; Ctrl+Z undoes; Ctrl+Q closes cleanly.
                click_label(panels, terminal, " Edit ▾ ")
                wait_until(lambda: panels._editor_menu_open and rendered_label(panels, " Comment ") is not None)
                click_label(panels, terminal, " Comment ")
                wait_until(lambda: panels.editor.text.startswith("% alphaalpha\n"))
                terminal.send_text("\x11")  # Ctrl+Q triggers unsaved prompt, 'd' discards and closes
                wait_until(lambda: panels._pending_confirm is not None)
                terminal.send_text("d")
                wait_until(lambda: panels._editor_path is None)

                # Open .py file and verify Alt+/ uses `# ` comment prefix.
                wait_until(lambda: panels.app.layout.has_focus(panels.command.buffer))
                terminal.send_text(".open helper.py\r")
                wait_until(lambda: panels._editor_path == py_file)
                terminal.send_text("\x1b/")
                wait_until(lambda: panels.editor.text == "# value = 1\n")
                terminal.send_text("\x11")
                wait_until(lambda: panels._pending_confirm is not None)
                terminal.send_text("d")
                wait_until(lambda: panels._editor_path is None)
            finally:
                panels._schedule(panels._request_exit)

        with ThreadPoolExecutor() as executor:
            driver = executor.submit(drive)
            assert (
                panels.run(
                    lambda: run_repl(
                        backend=backend,
                        installation=MatlabInstallation(tmp_path, "R2026a", "26.1", "test"),
                        cwd=tmp_path,
                        stdout=panels.output_stream,
                        stderr=panels.status_stream,
                        history_path=tmp_path / "history",
                        panels=panels,
                    )
                )
                == 0
            )
            driver.result()


def test_mixed_line_endings_220_repeated_lines_and_line_moves(tmp_path: Path) -> None:
    repeated = tmp_path / "repeated220.m"
    parts = ["head\r\n"] + ["same" + ("\r\n" if i % 2 == 0 else "\n") for i in range(220)] + ["tail"]
    repeated.write_bytes("".join(parts).encode("utf-8"))
    doc = read_text_file(repeated)
    edited = "head2\ninserted\n" + "\n".join(["same"] * 220) + "\ntail2"
    saved = write_text_file(doc, edited)
    assert saved.line_endings[2:222] == doc.line_endings[1:221]

    mixed = tmp_path / "mixed_move.m"
    mixed.write_bytes(b"a\rb\nc\r\nd")
    mixed_doc = read_text_file(mixed)
    write_text_file(mixed_doc, "b\na\nc\nd")
    assert mixed.read_bytes() == b"b\na\rc\r\nd"
    mixed_doc2 = read_text_file(mixed)
    write_text_file(mixed_doc2, "b\nc\na\nd")
    assert mixed.read_bytes() == b"b\nc\r\na\rd"


def test_click_output_focuses_command_history_prefix_and_menu_height(tmp_path: Path) -> None:
    from prompt_toolkit.history import FileHistory

    script = tmp_path / "demo.m"
    script.write_text("line1\n", encoding="utf-8")
    history_file = tmp_path / "history"
    history = FileHistory(str(history_file))
    for item in ("disp(1)", "plot(x)", "disp(2)"):
        history.append_string(item)

    def evaluate(code: str, stdout: TextIO, _stderr: TextIO) -> FakeExecutionHandle:
        if code == WORKSPACE_QUERY:
            stdout.write(json.dumps([str(tmp_path), [], [], []]))
        elif code == "disp(1)":
            stdout.write("Output-Click-Target\n")
        return FakeExecutionHandle()

    backend = FakeSessionBackend(async_handler=evaluate)
    with create_pipe_input() as terminal:
        panels = TerminalPanels(
            cwd=tmp_path,
            history_path=history_file,
            terminal_input=terminal,
            terminal_output=ResizableOutput(),
            clipboard=InMemoryClipboard(),
        )

        def drive() -> None:
            try:
                wait_until(lambda: panels._awaiting)
                # Up/Down filter Command History by typed prefix.
                terminal.send_text("disp")
                wait_until(lambda: panels.command.text == "disp")
                terminal.send_text("\x1b[A")  # Up
                wait_until(lambda: panels.command.text == "disp(2)")
                terminal.send_text("\x1b[A")  # Up
                wait_until(lambda: panels.command.text == "disp(1)")
                terminal.send_text("\r")
                wait_until(
                    lambda: panels._awaiting
                    and "Output-Click-Target" in panels.transcript_buffer.text
                )

                # Open file so Editor Pane has focus, then click Command Output -> focus returns to Command.
                terminal.send_text(".open demo.m\r")
                wait_until(
                    lambda: panels._editor_path == script
                    and panels.app.layout.has_focus(panels.editor.buffer)
                )

                # At 80 cols, Edit menu wraps across 3 rows and _editor_min_height reflects it.
                click_label(panels, terminal, " Edit ▾ ")
                wait_until(lambda: panels._editor_menu_open)
                assert panels._editor_menu_row_count() == 3
                assert panels._editor_min_height() == 7
                terminal.send_text("\x1b")  # Close Edit menu, keep focus in Editor
                wait_until(
                    lambda: not panels._editor_menu_open
                    and panels.app.layout.has_focus(panels.editor.buffer)
                )

                click_label(panels, terminal, "Output-Click-Target")
                wait_until(lambda: panels.app.layout.has_focus(panels.command.buffer))
                terminal.send_text("z")
                wait_until(lambda: panels.command.text == "z")
                assert panels.editor.text == "line1\n"
            finally:
                panels._schedule(panels._request_exit)

        with ThreadPoolExecutor() as executor:
            driver = executor.submit(drive)
            assert (
                panels.run(
                    lambda: run_repl(
                        backend=backend,
                        installation=MatlabInstallation(tmp_path, "R2026a", "26.1", "test"),
                        cwd=tmp_path,
                        stdout=panels.output_stream,
                        stderr=panels.status_stream,
                        history_path=history_file,
                        panels=panels,
                    )
                )
                == 0
            )
            driver.result()


def test_color_depth_respects_colorterm_and_overrides() -> None:
    from prompt_toolkit.output.color_depth import ColorDepth

    from matlab_shell.tui_theme import resolve_color_depth

    assert resolve_color_depth({"TERM": "xterm-256color"}) is None
    assert resolve_color_depth({"TERM": "xterm-256color", "COLORTERM": "truecolor"}) == ColorDepth.TRUE_COLOR
    assert resolve_color_depth({"TERM": "xterm-256color", "COLORTERM": "24bit"}) == ColorDepth.TRUE_COLOR
    assert resolve_color_depth({"COLORTERM": "truecolor", "NO_COLOR": "1"}) is None
    assert (
        resolve_color_depth({"COLORTERM": "truecolor", "PROMPT_TOOLKIT_COLOR_DEPTH": "DEPTH_8_BIT"})
        is None
    )


def test_snapshot_async_unified_contract_and_error_degradation(tmp_path: Path) -> None:
    from matlab_shell.session_state import (
        SessionState,
        StateRequest,
        WorkspaceVariable,
        parse_workspace_snapshot_json,
    )

    payload = json.dumps(
        [
            str(tmp_path),
            [[], {"name": "a", "class": "double", "size": [1, 1], "sparse": False}, {"name": "bad", "class": "Obj", "size": [1, 1], "sparse": False}],
            [["a", "7"], []],
            [[]],
        ]
    )
    parsed = parse_workspace_snapshot_json(payload)
    assert parsed == SessionState(
        tmp_path,
        (
            WorkspaceVariable("a", "double", (1, 1), "7"),
            WorkspaceVariable("bad", "Obj", (1, 1), ""),
        ),
    )

    backend = FakeSessionBackend(snapshot_handler=lambda: FakeExecutionHandle(outcome=parsed))
    session = backend.start_managed(MatlabInstallation(tmp_path, "R2026a", "26.1", "test"))
    assert StateRequest(session).result() == parsed


def test_editor_tracks_line_endings_across_moves_cuts_pastes_undo_and_blank_lines(
    tmp_path: Path,
) -> None:
    identical = tmp_path / "identical_mixed.m"
    identical.write_bytes(b"same\rsame\nsame\r\n")

    cr_blank = tmp_path / "cr_blank_lf.m"
    cr_blank.write_bytes(b"a\rb\nc")

    def evaluate(code: str, stdout: TextIO, _stderr: TextIO) -> FakeExecutionHandle:
        if code == WORKSPACE_QUERY:
            stdout.write(json.dumps([str(tmp_path), [], [], []]))
        return FakeExecutionHandle()

    backend = FakeSessionBackend(async_handler=evaluate)
    clipboard = InMemoryClipboard()
    with create_pipe_input() as terminal:
        panels = TerminalPanels(
            cwd=tmp_path,
            history_path=tmp_path / "history",
            terminal_input=terminal,
            terminal_output=ResizableOutput(),
            clipboard=clipboard,
        )

        def drive() -> None:
            try:
                wait_until(lambda: panels._awaiting)
                terminal.send_text(".open identical_mixed.m\r")
                wait_until(
                    lambda: panels._editor_path == identical
                    and panels.app.layout.has_focus(panels.editor.buffer)
                )

                # Alt+Down swaps line 0 (\r) and line 1 (\n) even though text is identical.
                terminal.send_text("\x1b\x1b[B")
                wait_until(lambda: panels.is_editor_dirty)
                terminal.send_text("\x13")  # Ctrl+S
                wait_until(lambda: not panels.is_editor_dirty)
                assert identical.read_bytes() == b"same\nsame\rsame\r\n"

                # Undo / Redo also restore line-ending ownership.
                terminal.send_text("\x1a")  # Ctrl+Z
                wait_until(lambda: panels.is_editor_dirty)
                terminal.send_text("\x13")
                wait_until(lambda: not panels.is_editor_dirty)
                assert identical.read_bytes() == b"same\rsame\nsame\r\n"

                terminal.send_text("\x19")  # Ctrl+Y
                wait_until(lambda: panels.is_editor_dirty)
                terminal.send_text("\x13")
                wait_until(lambda: not panels.is_editor_dirty)
                assert identical.read_bytes() == b"same\nsame\rsame\r\n"

                # Ctrl+K cut line with \n ending and Ctrl+V paste below preserves its \n ending.
                terminal.send_text("\x1b[1;5H")  # Ctrl+Home -> row 0 (ending \n)
                wait_until(lambda: panels.editor.buffer.cursor_position == 0)
                terminal.send_text("\x0b")  # Ctrl+K
                wait_until(lambda: panels.editor.text == "same\nsame\n")
                terminal.send_text("\x16")  # Ctrl+V pastes back at row 0
                wait_until(lambda: panels.editor.text == "same\nsame\nsame\n")
                terminal.send_text("\x13")
                wait_until(lambda: not panels.is_editor_dirty)
                assert identical.read_bytes() == b"same\nsame\rsame\r\n"

                # Deleting 'b' in `a\rb\nc` must not collapse CR + blank line + LF into CRLF.
                terminal.send_text("\x1b")
                wait_until(lambda: panels.app.layout.has_focus(panels.command.buffer))
                terminal.send_text(".open cr_blank_lf.m\r")
                wait_until(lambda: panels._editor_path == cr_blank)
                panels._schedule(lambda: setattr(panels.editor.buffer, "cursor_position", 3))
                wait_until(lambda: panels.editor.buffer.cursor_position == 3)
                terminal.send_text("\x7f")  # Backspace deletes 'b' leaving "a\n\nc"
                wait_until(lambda: panels.editor.text == "a\n\nc")
                terminal.send_text("\x13")
                wait_until(lambda: not panels.is_editor_dirty)
                assert read_text_file(cr_blank).text == "a\n\nc"
            finally:
                panels._schedule(panels._request_exit)

        with ThreadPoolExecutor() as executor:
            driver = executor.submit(drive)
            assert (
                panels.run(
                    lambda: run_repl(
                        backend=backend,
                        installation=MatlabInstallation(tmp_path, "R2026a", "26.1", "test"),
                        cwd=tmp_path,
                        stdout=panels.output_stream,
                        stderr=panels.status_stream,
                        history_path=tmp_path / "history",
                        panels=panels,
                    )
                )
                == 0
            )
            driver.result()


def test_editable_line_endings_exact_spans_and_large_file_speed() -> None:
    from matlab_shell.tui_files import EditableLineEndings

    tracker = EditableLineEndings("a\n\nb", ["\r\n", "\n"])
    tracker.apply_edit(1, 2, "", "a\nb")
    assert tracker.text == "a\nb"
    assert tracker.endings == ["\n"]

    tracker_second = EditableLineEndings("a\n\nb", ["\r\n", "\n"])
    tracker_second.apply_edit(2, 3, "", "a\nb")
    assert tracker_second.endings == ["\r\n"]

    large = ("x" * 99 + "\n") * 20_000  # ~2 MB
    large_tracker = EditableLineEndings(large, ["\n"] * 20_000)
    started = time.perf_counter()
    for _index in range(50):
        pos = len(large_tracker.text)
        large_tracker.apply_edit(pos, pos, "a", large_tracker.text + "a")
    elapsed = time.perf_counter() - started
    assert elapsed < 0.2


def test_editor_selection_replace_navigation_redo_backspace_and_move_bounds(
    tmp_path: Path,
) -> None:
    mixed_blank = tmp_path / "mixed_blank.m"
    mixed_blank.write_bytes(b"a\r\n\nb")

    three_lines = tmp_path / "three_lines.m"
    three_lines.write_text("first\nsecond\nthird", encoding="utf-8")

    scratch = tmp_path / "scratch.m"
    scratch.write_text("hello world", encoding="utf-8")

    def evaluate(code: str, stdout: TextIO, _stderr: TextIO) -> FakeExecutionHandle:
        if code == WORKSPACE_QUERY:
            stdout.write(json.dumps([str(tmp_path), [], [], []]))
        return FakeExecutionHandle()

    backend = FakeSessionBackend(async_handler=evaluate)
    with create_pipe_input() as terminal:
        panels = TerminalPanels(
            cwd=tmp_path,
            history_path=tmp_path / "history",
            terminal_input=terminal,
            terminal_output=ResizableOutput(),
            clipboard=InMemoryClipboard(),
        )

        def drive() -> None:
            try:
                wait_until(lambda: panels._awaiting)

                # 1. Backspace at col 0 of blank line removes the first separator (\r\n), keeping \n.
                terminal.send_text(".open mixed_blank.m\r")
                wait_until(
                    lambda: panels._editor_path == mixed_blank
                    and panels.app.layout.has_focus(panels.editor.buffer)
                )
                panels._schedule(lambda: setattr(panels.editor.buffer, "cursor_position", 2))
                wait_until(lambda: panels.editor.buffer.cursor_position == 2)
                terminal.send_text("\x7f")
                wait_until(lambda: panels.editor.text == "a\nb")
                terminal.send_text("\x13")
                wait_until(lambda: not panels.is_editor_dirty)
                assert mixed_blank.read_bytes() == b"a\nb"

                # 2. Moving selection from penultimate line start to last line start must not raise IndexError.
                terminal.send_text("\x1b")
                wait_until(lambda: panels.app.layout.has_focus(panels.command.buffer))
                terminal.send_text(".open three_lines.m\r")
                wait_until(
                    lambda: panels._editor_path == three_lines
                    and panels.app.layout.has_focus(panels.editor.buffer)
                )
                doc = panels.editor.buffer.document
                penultimate = doc.translate_row_col_to_index(1, 0)
                last_start = doc.translate_row_col_to_index(2, 0)
                panels._schedule(
                    lambda: (
                        setattr(panels.editor.buffer, "cursor_position", penultimate),
                        panels.editor.buffer.start_selection(),
                        setattr(panels.editor.buffer, "cursor_position", last_start),
                    )
                )
                wait_until(lambda: panels.editor.buffer.selection_state is not None)
                terminal.send_text("\x1b\x1b[B")  # Alt+Down
                wait_until(
                    lambda: panels.editor.text == "first\nthird\nsecond"
                    and panels.editor.buffer.selection_state is not None
                )
                terminal.send_text("\x13")  # Save so switching files needs no prompt
                wait_until(lambda: not panels.is_editor_dirty)

                # 3. Navigation after Ctrl+Z preserves Redo; new typing clears Redo.
                terminal.send_text("\x1b")
                wait_until(lambda: panels.app.layout.has_focus(panels.editor.buffer) and panels.editor.buffer.selection_state is None)
                terminal.send_text("\x1b")
                wait_until(lambda: panels.app.layout.has_focus(panels.command.buffer))
                terminal.send_text(".open scratch.m\r")
                wait_until(
                    lambda: panels._editor_path == scratch
                    and panels.app.layout.has_focus(panels.editor.buffer)
                )
                panels._schedule(lambda: panels.editor.buffer.save_to_undo_stack())
                terminal.send_text("!")
                wait_until(lambda: panels.editor.text == "!hello world")
                terminal.send_text("\x1a")  # Ctrl+Z
                wait_until(lambda: panels.editor.text == "hello world")
                terminal.send_text("\x1b[C")  # Right arrow
                wait_until(lambda: panels.editor.buffer.cursor_position == 1)
                terminal.send_text("\x19")  # Ctrl+Y restores undone edit
                wait_until(lambda: panels.editor.text == "!hello world")

                terminal.send_text("\x1a")  # Ctrl+Z again (cursor restored to 1)
                wait_until(lambda: panels.editor.text == "hello world")
                terminal.send_text("\x1b[C")  # Right arrow moves cursor 1 -> 2
                wait_until(lambda: panels.editor.buffer.cursor_position == 2)
                terminal.send_text("Z")  # New edit clears redo stack
                wait_until(lambda: panels.editor.text == "heZllo world")
                terminal.send_text("\x19")  # Ctrl+Y does nothing now
                wait_until(lambda: not panels.editor.buffer._ending_redo_stack)
                assert panels.editor.text == "heZllo world"

                # 4. Shift-select + typing, bracketed paste, and Backspace replace/delete selection.
                panels._schedule(lambda: setattr(panels.editor.buffer, "cursor_position", 0))
                wait_until(lambda: panels.editor.buffer.cursor_position == 0)
                terminal.send_text("\x1b[1;2C" * 3)  # Shift+Right 3x -> "hZe"
                wait_until(lambda: panels.editor.buffer.selection_state is not None)
                terminal.send_text("X")
                wait_until(lambda: panels.editor.text == "Xllo world")
                assert panels.editor.buffer.selection_state is None

                terminal.send_text("\x1b[1;2C" * 3)  # Shift+Right 3x -> "llo"
                wait_until(lambda: panels.editor.buffer.selection_state is not None)
                terminal.send_text("\x1b[200~PASTED\x1b[201~")
                wait_until(lambda: panels.editor.text == "XPASTED world")
                assert panels.editor.buffer.selection_state is None

                terminal.send_text("\x1b[1;2C" * 6)  # Shift+Right 6x -> " world"
                wait_until(lambda: panels.editor.buffer.selection_state is not None)
                terminal.send_text("\x7f")
                wait_until(lambda: panels.editor.text == "XPASTED")
                assert panels.editor.buffer.selection_state is None
            finally:
                panels._schedule(panels._request_exit)

        with ThreadPoolExecutor() as executor:
            driver = executor.submit(drive)
            assert (
                panels.run(
                    lambda: run_repl(
                        backend=backend,
                        installation=MatlabInstallation(tmp_path, "R2026a", "26.1", "test"),
                        cwd=tmp_path,
                        stdout=panels.output_stream,
                        stderr=panels.status_stream,
                        history_path=tmp_path / "history",
                        panels=panels,
                    )
                )
                == 0
            )
            driver.result()


def test_ctrl_v_multiline_paste_arrow_deselect_bounded_lexer_and_handle_errors(
    tmp_path: Path,
) -> None:
    from prompt_toolkit.document import Document
    from prompt_toolkit.lexers import PygmentsLexer
    from pygments.lexers.matlab import MatlabLexer

    from matlab_shell.backend import (
        RealMatlabSession,
        _InspectVariableHandle,
        _WorkspaceSnapshotHandle,
    )
    from matlab_shell.tui import _BoundedEditorLexer

    # 1. _BoundedEditorLexer: small file gets Pygments highlighting; ~2 MB file stays fast (<0.05s).
    bounded = _BoundedEditorLexer(PygmentsLexer(MatlabLexer, sync_from_start=False))
    small_tokens = bounded.lex_document(Document("x = 1; % hi\n", 0))(0)
    assert any(style for style, _ in small_tokens)

    big_text = ("x = x + 1; % " + "a" * 86 + "\n") * 20_000
    big_doc = Document(big_text, 0)
    t0 = time.perf_counter()
    get_big_line = bounded.lex_document(big_doc)
    first_line = get_big_line(0)
    elapsed = time.perf_counter() - t0
    assert elapsed < 0.05
    assert first_line == [("", ("x = x + 1; % " + "a" * 86))]

    # 2. Async handle error stickiness when feval fails after compile succeeds.
    class _DoneCompileFuture:
        def done(self) -> bool:
            return True

        def result(self) -> str:
            return "compiled"

        def cancel(self) -> bool:
            return False

    class _FailingFevalEngine:
        def str2func(self, *_args: object, **_kwargs: object) -> _DoneCompileFuture:
            return _DoneCompileFuture()

        def feval(self, *_args: object, **_kwargs: object) -> object:
            raise RuntimeError("engine submit failed")

    fake_sess = RealMatlabSession(
        _FailingFevalEngine(),
        installation=MatlabInstallation(tmp_path, "R2026a", "26.1", "test"),
        is_shared=False,
    )
    insp = _InspectVariableHandle(fake_sess, "x", stdout=io.StringIO(), stderr=io.StringIO())
    with pytest.raises(MatlabExecutionError, match="engine submit failed"):
        insp.result()
    with pytest.raises(MatlabExecutionError, match="engine submit failed"):
        insp.result()
    assert insp.done() is True

    snap = _WorkspaceSnapshotHandle(fake_sess, "@(names) names")
    with pytest.raises(MatlabExecutionError, match="engine submit failed"):
        snap.result()
    with pytest.raises(MatlabExecutionError, match="engine submit failed"):
        snap.result()
    assert snap.done() is True

    # 3 & 4. Interactive Editor: Ctrl+V across multiline mixed endings + arrow key collapsing selection.
    mixed = tmp_path / "mixed_paste.m"
    mixed.write_bytes(b"ab\r\ncd\nef\rgh")

    plain = tmp_path / "plain_nav.m"
    plain.write_text("abc", encoding="utf-8")

    def evaluate(code: str, stdout: TextIO, _stderr: TextIO) -> FakeExecutionHandle:
        if code == WORKSPACE_QUERY:
            stdout.write(json.dumps([str(tmp_path), [], [], []]))
        return FakeExecutionHandle()

    backend = FakeSessionBackend(async_handler=evaluate)
    clipboard = InMemoryClipboard()
    with create_pipe_input() as terminal:
        panels = TerminalPanels(
            cwd=tmp_path,
            history_path=tmp_path / "history",
            terminal_input=terminal,
            terminal_output=ResizableOutput(),
            clipboard=clipboard,
        )

        def drive() -> None:
            try:
                wait_until(lambda: panels._awaiting)

                # Ctrl+V replacing "ab\r\ncd\n" in ab\r\ncd\nef\rgh preserves remaining \r.
                terminal.send_text(".open mixed_paste.m\r")
                wait_until(
                    lambda: panels._editor_path == mixed
                    and panels.app.layout.has_focus(panels.editor.buffer)
                )
                panels._schedule(
                    lambda: (
                        setattr(panels.editor.buffer, "cursor_position", 0),
                        panels.editor.buffer.start_selection(),
                        setattr(panels.editor.buffer, "cursor_position", 6),
                        clipboard.set_data(ClipboardData("Z")),
                    )
                )
                wait_until(lambda: panels.editor.buffer.selection_state is not None)
                terminal.send_text("\x16")  # Ctrl+V
                wait_until(lambda: panels.editor.text == "Zef\ngh")
                terminal.send_text("\x13")  # Ctrl+S
                wait_until(lambda: not panels.is_editor_dirty)
                assert mixed.read_bytes() == b"Zef\rgh"

                # Plain Right/Left collapses Shift selection rather than extending it.
                terminal.send_text("\x1b")
                wait_until(lambda: panels.app.layout.has_focus(panels.command.buffer))
                terminal.send_text(".open plain_nav.m\r")
                wait_until(
                    lambda: panels._editor_path == plain
                    and panels.app.layout.has_focus(panels.editor.buffer)
                )
                terminal.send_text("\x1b[1;2C")  # Shift+Right -> selects "a"
                wait_until(lambda: panels.editor.buffer.selection_state is not None)
                terminal.send_text("\x1b[C")  # Right -> collapses to end of selection (1)
                wait_until(
                    lambda: panels.editor.buffer.selection_state is None
                    and panels.editor.buffer.cursor_position == 1
                )
                terminal.send_text("X")
                wait_until(lambda: panels.editor.text == "aXbc")

                panels._schedule(lambda: setattr(panels.editor.buffer, "cursor_position", 0))
                wait_until(lambda: panels.editor.buffer.cursor_position == 0)
                terminal.send_text("\x1b[1;2C")  # Shift+Right -> selects "a"
                wait_until(lambda: panels.editor.buffer.selection_state is not None)
                terminal.send_text("\x1b[D")  # Left -> collapses to start of selection (0)
                wait_until(
                    lambda: panels.editor.buffer.selection_state is None
                    and panels.editor.buffer.cursor_position == 0
                )
                terminal.send_text("Y")
                wait_until(lambda: panels.editor.text == "YaXbc")
            finally:
                panels._schedule(panels._request_exit)

        with ThreadPoolExecutor() as executor:
            driver = executor.submit(drive)
            assert (
                panels.run(
                    lambda: run_repl(
                        backend=backend,
                        installation=MatlabInstallation(tmp_path, "R2026a", "26.1", "test"),
                        cwd=tmp_path,
                        stdout=panels.output_stream,
                        stderr=panels.status_stream,
                        history_path=tmp_path / "history",
                        panels=panels,
                    )
                )
                == 0
            )
            driver.result()


def test_block_comment_sync_shift_newline_selection_and_clipboard_origin(
    tmp_path: Path,
) -> None:
    from prompt_toolkit.document import Document
    from prompt_toolkit.lexers import PygmentsLexer
    from pygments.lexers.matlab import MatlabLexer

    from matlab_shell.tui import _BoundedEditorLexer
    from matlab_shell.tui_clipboard import SystemClipboard

    # 1. Small MATLAB file with a 550+ line block comment keeps comment highlighting at line 520.
    block_text = "%{\n" + ("x = 1;\n" * 560) + "%}\n"
    assert len(block_text) < 10 * 1024
    lexer = _BoundedEditorLexer(PygmentsLexer(MatlabLexer, sync_from_start=True))
    mid_tokens = lexer.lex_document(Document(block_text, 0))(520)
    assert mid_tokens
    assert all("comment" in style.lower() for style, text in mid_tokens if text.strip())

    # 2. SystemClipboard.matches_last_set() detects external clipboard sequence advances.
    seq = 10
    sys_clip = SystemClipboard()
    sys_clip._write_os = lambda _text: True  # type: ignore[method-assign]
    sys_clip._windows_sequence = lambda: seq  # type: ignore[method-assign]
    written = ClipboardData("same\n")
    sys_clip.set_data(written)
    assert sys_clip.matches_last_set(written) is True
    seq = 11
    if os.name == "nt":
        assert sys_clip.matches_last_set(ClipboardData("same\n")) is False

    # 3 & 4. Shift+Right across newline, EOF empty-selection prevention, and external clipboard overwrite.
    two_lines = tmp_path / "two_lines.m"
    two_lines.write_text("ab\ncd", encoding="utf-8")

    cr_src = tmp_path / "cr_src.m"
    cr_src.write_bytes(b"same\rnext")

    lf_dst = tmp_path / "lf_dst.m"
    lf_dst.write_bytes(b"keep\nend")

    def evaluate(code: str, stdout: TextIO, _stderr: TextIO) -> FakeExecutionHandle:
        if code == WORKSPACE_QUERY:
            stdout.write(json.dumps([str(tmp_path), [], [], []]))
        return FakeExecutionHandle()

    backend = FakeSessionBackend(async_handler=evaluate)
    clipboard = InMemoryClipboard()
    with create_pipe_input() as terminal:
        panels = TerminalPanels(
            cwd=tmp_path,
            history_path=tmp_path / "history",
            terminal_input=terminal,
            terminal_output=ResizableOutput(),
            clipboard=clipboard,
        )

        def drive() -> None:
            try:
                wait_until(lambda: panels._awaiting)

                # Shift+Right at end of line selects '\n'; typing replaces '\n'; at EOF creates no selection.
                terminal.send_text(".open two_lines.m\r")
                wait_until(
                    lambda: panels._editor_path == two_lines
                    and panels.app.layout.has_focus(panels.editor.buffer)
                )
                panels._schedule(lambda: setattr(panels.editor.buffer, "cursor_position", 2))
                wait_until(lambda: panels.editor.buffer.cursor_position == 2)
                terminal.send_text("\x1b[1;2C")  # Shift+Right at EOL
                wait_until(
                    lambda: panels.editor.buffer.selection_state is not None
                    and panels.editor.buffer.document.selection_range() == (2, 3)
                )
                terminal.send_text("X")
                wait_until(lambda: panels.editor.text == "abXcd")

                panels._schedule(
                    lambda: setattr(panels.editor.buffer, "cursor_position", len(panels.editor.text))
                )
                wait_until(
                    lambda: panels.editor.buffer.cursor_position == len(panels.editor.text)
                )
                terminal.send_text("\x1b[1;2C")  # Shift+Right at EOF must leave no empty selection
                panels._schedule(lambda: panels.app.invalidate())
                terminal.send_text("Z")
                wait_until(lambda: panels.editor.text == "abXcdZ")
                assert panels.editor.buffer.selection_state is None
                terminal.send_text("\x13")
                wait_until(lambda: not panels.is_editor_dirty)

                # Copy CR line, overwrite clipboard with external identical text, paste into LF file -> keeps LF.
                terminal.send_text("\x1b")
                wait_until(lambda: panels.app.layout.has_focus(panels.command.buffer))
                terminal.send_text(".open cr_src.m\r")
                wait_until(
                    lambda: panels._editor_path == cr_src
                    and panels.app.layout.has_focus(panels.editor.buffer)
                )
                terminal.send_text("\x0b")  # Ctrl+K cuts "same\n" with ("\r",) endings
                wait_until(lambda: panels.editor.text == "next")
                terminal.send_text("\x1a")  # Ctrl+Z keeps cr_src clean
                wait_until(lambda: not panels.is_editor_dirty)

                panels._schedule(lambda: clipboard.set_data(ClipboardData("same\n")))
                wait_until(lambda: panels._clipboard_endings is not None and clipboard.get_data() is not panels._clipboard_endings[0])

                terminal.send_text("\x1b")
                wait_until(lambda: panels.app.layout.has_focus(panels.command.buffer))
                terminal.send_text(".open lf_dst.m\r")
                wait_until(
                    lambda: panels._editor_path == lf_dst
                    and panels.app.layout.has_focus(panels.editor.buffer)
                )
                terminal.send_text("\x16")  # Ctrl+V
                wait_until(lambda: panels.editor.text == "same\nkeep\nend")
                terminal.send_text("\x13")
                wait_until(lambda: not panels.is_editor_dirty)
                assert lf_dst.read_bytes() == b"same\nkeep\nend"
            finally:
                panels._schedule(panels._request_exit)

        with ThreadPoolExecutor() as executor:
            driver = executor.submit(drive)
            assert (
                panels.run(
                    lambda: run_repl(
                        backend=backend,
                        installation=MatlabInstallation(tmp_path, "R2026a", "26.1", "test"),
                        cwd=tmp_path,
                        stdout=panels.output_stream,
                        stderr=panels.status_stream,
                        history_path=tmp_path / "history",
                        panels=panels,
                    )
                )
                == 0
            )
            driver.result()
