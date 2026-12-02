"""Tests for Shared Session attachment and Meta-Commands."""

from __future__ import annotations

from pathlib import Path
from typing import TextIO

from matlab_shell.discovery import MatlabInstallation
from matlab_shell.errors import MatlabShellError
from matlab_shell.meta import CLEAR_SCREEN_SEQUENCE, SHARE_ENGINE_HINT
from matlab_shell.paths import DataLocation
from matlab_shell.repl import run_repl
from tests.fakes import FakePanels, FakeSessionBackend
from tests.test_discovery import make_fake_matlab_root


def _installation(tmp_path: Path) -> MatlabInstallation:
    root = make_fake_matlab_root(tmp_path, "R2026a", release="R2026a")
    return MatlabInstallation(root=root, release="R2026a", version="26.1", source="env")


def test_attach_with_no_shared_sessions_errors_cleanly_without_starting_managed(
    tmp_path: Path,
) -> None:
    inst = _installation(tmp_path)
    backend = FakeSessionBackend(shared_sessions=())
    panels = FakePanels([])

    try:
        run_repl(
            backend=backend,
            installation=inst,
            cwd=tmp_path,
            panels=panels,
            attach_name="",
        )
        raise AssertionError("Expected MatlabShellError when no Shared Sessions exist")
    except MatlabShellError as exc:
        assert SHARE_ENGINE_HINT in str(exc)

    assert backend.start_calls == []
    assert backend.sessions == []


def test_attach_shared_session_preserves_cwd_unless_cd_passed_and_detaches(
    tmp_path: Path,
) -> None:
    inst = _installation(tmp_path)
    backend = FakeSessionBackend(shared_sessions=("MATLAB_1234",))
    panels = FakePanels(["exit"])

    # Default --attach leaves CWD untouched
    code = run_repl(
        backend=backend,
        installation=inst,
        cwd=tmp_path,
        panels=panels,
        attach_name="",
    )
    assert code == 0
    assert backend.sessions[0].is_shared is True
    assert backend.sessions[0].session_name == "MATLAB_1234"
    assert backend.sessions[0].cwd_history == []
    assert backend.sessions[0].closed is True
    assert "Detached from Shared Session (MATLAB_1234)." in panels.status_stream.getvalue()

    # With --cd, CWD is synced
    backend2 = FakeSessionBackend(shared_sessions=("MATLAB_1234", "MySession"))
    panels2 = FakePanels([".exit"])
    code2 = run_repl(
        backend=backend2,
        installation=inst,
        cwd=tmp_path,
        panels=panels2,
        attach_name="MySession",
        sync_cwd_on_attach=True,
    )
    assert code2 == 0
    assert backend2.sessions[0].session_name == "MySession"
    assert backend2.sessions[0].cwd_history == [str(tmp_path)]

    # Interactive selection when multiple shared sessions exist
    backend3 = FakeSessionBackend(shared_sessions=("S1", "S2"))
    panels3 = FakePanels(["2", ".exit"])
    code3 = run_repl(
        backend=backend3,
        installation=inst,
        cwd=tmp_path,
        panels=panels3,
        attach_name="",
    )
    assert code3 == 0
    assert backend3.sessions[0].session_name == "S2"


def test_meta_commands_and_decimal_number_distinction(tmp_path: Path) -> None:
    inst = _installation(tmp_path)
    has_vars = False

    def handler(code: str, stdout: TextIO, _stderr: TextIO) -> None:
        nonlocal has_vars
        if code == "x = 1;":
            has_vars = True
        elif code == "whos":
            if has_vars:
                stdout.write(
                    "  Name      Size            Bytes  Class     Attributes\n"
                    "  x         1x1                 8  double\n"
                )
        elif code == ".5 + 1":
            stdout.write("    1.5000\n")

    backend = FakeSessionBackend(
        default_handler=handler,
        shared_sessions=("ExternalMATLAB",),
    )
    cleared: list[bool] = []
    loc = DataLocation(root=tmp_path / "data", source="home")
    panels = FakePanels(
        [
            ".help",
            ".vars",       # initially empty
            "x = 1;",
            ".vars",       # populated
            ".info",
            ".sessions",
            "clc",
            ".clear",      # removed meta-command
            ".unknown",
            ".5 + 1",      # numeric expression, NOT a Meta-Command
            ".attach ExternalMATLAB",
            ".info",       # now shows Shared Session
            ".exit",
        ],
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
    out_text = panels.output_stream.getvalue()
    err_text = panels.status_stream.getvalue()

    assert "Meta-Commands:" in out_text
    assert panels.help_written is True
    assert "(Workspace is empty)" in out_text
    assert "double" in out_text
    assert "Managed Session" in out_text
    assert f"Data Dir:      {loc.root} (home)" in out_text
    assert "Available Shared Sessions:" in out_text
    assert "ExternalMATLAB" in out_text
    assert "1.5000" in out_text
    assert "Shared Session (ExternalMATLAB)" in out_text
    assert cleared == [True]
    assert "Unknown meta-command '.clear'" in err_text
    assert "Unknown meta-command '.unknown'" in err_text
    assert ".unknown" not in backend.sessions[0].eval_history
    assert "clc" not in backend.sessions[0].eval_history
    assert backend.sessions[0].closed is True
    assert backend.sessions[1].is_shared is True
    assert backend.sessions[1].closed is True


def test_shared_session_clc_syncs_desktop_cwd_and_interactive_attach(tmp_path: Path) -> None:
    inst = _installation(tmp_path)
    remote_dir = tmp_path / "external_matlab_dir"
    remote_dir.mkdir()

    # 1. --attach without --cd initializes Session CWD from session.pwd(), and clc clears local + forwards to Desktop
    backend = FakeSessionBackend(
        shared_sessions=("DesktopMATLAB",),
        shared_initial_cwd=str(remote_dir),
    )
    panels = FakePanels(["clc", ".info", ".exit"])
    code = run_repl(
        backend=backend,
        installation=inst,
        cwd=tmp_path,
        panels=panels,
        attach_name="",
    )
    assert code == 0
    assert panels.output_stream.getvalue().count(CLEAR_SCREEN_SEQUENCE) == 1
    assert f"Session CWD:   {remote_dir}" in panels.output_stream.getvalue()
    assert "clc" in backend.sessions[0].eval_history

    # 2. In-REPL `.attach` with multiple Shared Sessions prompts and handles cancel cleanly
    backend_multi = FakeSessionBackend(
        shared_sessions=("S1", "S2"),
        shared_initial_cwd=str(remote_dir),
    )
    panels2 = FakePanels(
        [
            ".attach",
            KeyboardInterrupt(),  # cancel selection -> keep Managed Session
            ".info",
            ".attach",
            "2",                  # select S2
            ".info",
            ".exit",
        ]
    )
    code2 = run_repl(
        backend=backend_multi,
        installation=inst,
        cwd=tmp_path,
        panels=panels2,
    )
    assert code2 == 0
    assert "Shared Session selection cancelled." in panels2.status_stream.getvalue()
    assert "Managed Session" in panels2.output_stream.getvalue()
    assert "Shared Session (S2)" in panels2.output_stream.getvalue()
    assert backend_multi.sessions[0].closed is True
    assert backend_multi.sessions[1].is_shared is True
    assert backend_multi.sessions[1].session_name == "S2"
    assert backend_multi.sessions[1].cwd_history == []
    assert backend_multi.sessions[1].closed is True
