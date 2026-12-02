"""Opt-in smoke tests against a real local MATLAB R2023b+ installation."""

from __future__ import annotations

import io
from pathlib import Path

import pytest

from matlab_shell.backend import RealSessionBackend
from matlab_shell.discovery import discover_matlab
from matlab_shell.errors import UNSUPPORTED_INPUT_MESSAGE, UNSUPPORTED_KEYBOARD_MESSAGE
from matlab_shell.meta import fetch_workspace_var_names
from matlab_shell.paths import DataLocation
from matlab_shell.repl import run_repl
from matlab_shell.session_state import StateRequest, WorkspaceVariable
from tests.fakes import FakePanels


@pytest.mark.matlab
def test_real_matlab_interactive_repl_flow(tmp_path: Path) -> None:
    installation = discover_matlab()
    assert installation.root.is_dir()

    subdir = tmp_path / "sub_smoke"
    subdir.mkdir()
    cleared: list[bool] = []
    panels = FakePanels(
        [
            "x = 20;",
            "disp(x + 22)",
            "s = 0;\nfor k = 1:4\n  s = s + k;\nend\ndisp(s)",
            "disp(size(methods(1)))",
            "!echo shell_ok",
            "clc",
            f"cd '{subdir}'",
            ".vars",
            ".info",
            "keyboard",
            "y = input('n: ')",
            ".exit",
        ],
        clear_screen=lambda: cleared.append(True),
    )
    loc = DataLocation(root=tmp_path / "data", source="portable")

    code = run_repl(
        backend=RealSessionBackend(),
        installation=installation,
        cwd=tmp_path,
        panels=panels,
        no_figure=True,
        data_location=loc,
    )

    assert code == 0
    out_text = panels.output_stream.getvalue()
    assert "42" in out_text
    assert "10" in out_text
    assert "shell_ok" in out_text
    assert "Managed Session" in out_text
    assert "double" in out_text
    assert cleared == [True]
    assert f"Session CWD:   {subdir}" in out_text
    assert f"Data Dir:      {loc.root} (portable)" in out_text
    err_text = panels.status_stream.getvalue()
    assert UNSUPPORTED_KEYBOARD_MESSAGE in err_text
    assert UNSUPPORTED_INPUT_MESSAGE in err_text
    assert "matlab.internal.engine.input" not in err_text


@pytest.mark.matlab
def test_real_matlab_workspace_snapshot(tmp_path: Path) -> None:
    session = RealSessionBackend().start_managed(discover_matlab(), no_figure=True)
    try:
        session.cd(str(tmp_path))
        assert StateRequest(session).result().variables == ()

        # Single numeric variable exercises 1x1 struct & 1-element numbers cell jsonencode
        session.eval("x = 1;", stdout=io.StringIO(), stderr=io.StringIO())
        single_num = StateRequest(session).result()
        assert single_num.variables == (WorkspaceVariable("x", "double", (1, 1), "1"),)

        # Single string, char, and missing values
        session.eval("clear x; s = \"hello\";", stdout=io.StringIO(), stderr=io.StringIO())
        single_str = StateRequest(session).result()
        assert single_str.variables == (WorkspaceVariable("s", "string", (1, 1), "'hello'"),)

        session.eval("c = 'world'; m = string(missing);", stdout=io.StringIO(), stderr=io.StringIO())
        text_vars = StateRequest(session).result()
        assert text_vars.variables == (
            WorkspaceVariable("c", "char", (1, 5), "'world'"),
            WorkspaceVariable("m", "string", (1, 1), "<missing>"),
            WorkspaceVariable("s", "string", (1, 1), "'hello'"),
        )

        session.eval(
            "clear c m s; x = 1; large = magic(6); z = complex([NaN Inf], -2);",
            stdout=io.StringIO(),
            stderr=io.StringIO(),
        )
        first = StateRequest(session).result()
        assert first.cwd == tmp_path
        assert first.variables == (
            WorkspaceVariable("large", "double", (6, 6)),
            WorkspaceVariable("x", "double", (1, 1), "1"),
            WorkspaceVariable("z", "double", (1, 2), "[NaN-2i Inf-2i]"),
        )
        session.eval("x = 2;", stdout=io.StringIO(), stderr=io.StringIO())
        assert StateRequest(session).result().variables[1].preview == "2"
        session.eval(
            "builtin = 1; who = 2; whos = 3; feval = 4; cellfun = 5; jsonencode = 6; "
            "evalin = 7; prod = 2; any = 3; strcmp = 4; pwd = 8; mat2str = 9; class = 10; size = 11;",
            stdout=io.StringIO(),
            stderr=io.StringIO(),
        )
        shadowed = StateRequest(session).result()
        assert shadowed.cwd == tmp_path
        assert any(v.name == "builtin" and v.preview == "1" for v in shadowed.variables)
        assert any(v.name == "prod" and v.preview == "2" for v in shadowed.variables)
        var_names = fetch_workspace_var_names(session)
        assert {"builtin", "who", "whos", "prod"}.issubset(set(var_names))

        # User object with overloaded size() that errors must not break snapshot
        (tmp_path / "BadSizeObj.m").write_text(
            "classdef BadSizeObj\n"
            "  methods\n"
            "    function varargout = size(obj, varargin)\n"
            "      error('BadSizeObj:boom', 'overloaded size called');\n"
            "    end\n"
            "  end\n"
            "end\n",
            encoding="utf-8",
        )
        session.eval("obj = BadSizeObj();", stdout=io.StringIO(), stderr=io.StringIO())
        with_obj = StateRequest(session).result()
        assert WorkspaceVariable("obj", "BadSizeObj", (1, 1), "") in with_obj.variables

        # Variable cleared between `who` and snapshot evaluation is skipped gracefully
        session.eval("vanished = 99;", stdout=io.StringIO(), stderr=io.StringIO())
        handle = session.snapshot_async()
        while handle._phase != "who" or not handle._future.done():  # type: ignore[attr-defined]
            pass
        session.eval("clear vanished;", stdout=io.StringIO(), stderr=io.StringIO())
        after_clear = handle.result()
        assert all(v.name != "vanished" for v in after_clear.variables)
        assert any(v.name == "obj" for v in after_clear.variables)

        # Function-named variable (`rand`) cleared mid-snapshot must NOT call `rand()`
        session.eval("rand = 99; rng(42);", stdout=io.StringIO(), stderr=io.StringIO())
        rng_before = list(session._eng.eval("rng().State", nargout=1)[0])
        rand_handle = session.snapshot_async()
        while rand_handle._phase != "who" or not rand_handle._future.done():  # type: ignore[attr-defined]
            pass
        session.eval("clear rand;", stdout=io.StringIO(), stderr=io.StringIO())
        after_rand_clear = rand_handle.result()
        rng_after = list(session._eng.eval("rng().State", nargout=1)[0])
        assert all(v.name != "rand" for v in after_rand_clear.variables)
        assert rng_after == rng_before

        # Engine-scope inspect_variable_async works with shadowed `builtin`/`disp`, preserves `ans`,
        # and does not invoke functions when inspecting a vanished function-named variable.
        session.eval("ans = 777; disp = 12;", stdout=io.StringIO(), stderr=io.StringIO())
        insp_out, insp_err = io.StringIO(), io.StringIO()
        insp_handle = session.inspect_variable_async("builtin", stdout=insp_out, stderr=insp_err)
        while not insp_handle.done():
            pass
        insp_handle.result()
        assert "1" in insp_out.getvalue()
        assert insp_err.getvalue() == ""
        assert session._eng.eval("ans", nargout=1) == 777.0

        vanished_out, vanished_err = io.StringIO(), io.StringIO()
        rng_before_inspect = list(session._eng.eval("rng().State", nargout=1)[0])
        vanished_handle = session.inspect_variable_async("rand", stdout=vanished_out, stderr=vanished_err)
        while not vanished_handle.done():
            pass
        vanished_handle.result()
        rng_after_inspect = list(session._eng.eval("rng().State", nargout=1)[0])
        assert vanished_out.getvalue() == ""
        assert "rand" in vanished_err.getvalue()
        assert rng_after_inspect == rng_before_inspect
    finally:
        session.close()
