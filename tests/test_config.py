"""Tests for versioned `config.json` v2, v1->v2 in-place upgrade, read-only CLI queries, and flags."""

from __future__ import annotations

import io
import json
import os
import stat
import sys
from pathlib import Path
from typing import Any

import pytest

from matlab_shell.cli import run_cli
from matlab_shell.config import AppConfig, ConfigStore, parse_config_bytes
from matlab_shell.errors import MatlabConfigError
from matlab_shell.paths import DataLocation
from tests.fakes import FakeSessionBackend
from tests.test_discovery import make_fake_matlab_root


def _make_location(tmp_path: Path, name: str = "data") -> DataLocation:
    root = tmp_path / name
    root.mkdir(parents=True, exist_ok=True)
    return DataLocation(root=root)


def test_load_or_create_generates_default_v2_config_json(tmp_path: Path) -> None:
    loc = _make_location(tmp_path)
    store = ConfigStore(loc)
    cfg = store.load_or_create()

    assert cfg == AppConfig()
    assert cfg.version == 2
    assert cfg.effective_matlab_root is None
    assert loc.config_path.is_file()
    raw = json.loads(loc.config_path.read_text(encoding="utf-8"))
    assert raw == {
        "version": 2,
        "matlab": {"root": "", "no_figure": False},
        "ui": {"appearance": "system", "editing_mode": "emacs"},
        "logging": {"level": "info"},
    }
    if sys.platform != "win32":
        assert stat.S_IMODE(loc.config_path.lstat().st_mode) == 0o600


def test_v1_config_upgrades_in_place_to_v2_without_backup_file(tmp_path: Path) -> None:
    loc = _make_location(tmp_path)
    loc.config_path.write_text(
        json.dumps(
            {
                "version": 1,
                "matlab": {"root": "C:/MATLAB/R2026a", "no_figure": True},
                "ui": {"theme": "dark", "editing_mode": "vi"},
                "logging": {"level": "debug"},
            }
        ),
        encoding="utf-8",
    )

    store = ConfigStore(loc)
    cfg = store.load_or_create()
    assert cfg.version == 2
    assert cfg.ui.appearance == "dark"
    assert cfg.ui.editing_mode == "vi"
    assert cfg.matlab.root == "C:/MATLAB/R2026a"
    assert cfg.matlab.no_figure is True
    assert cfg.logging.level == "debug"

    # Rewritten in place as v2 with NO backup or temp files left behind.
    on_disk = json.loads(loc.config_path.read_text(encoding="utf-8"))
    assert on_disk == {
        "version": 2,
        "matlab": {"root": "C:/MATLAB/R2026a", "no_figure": True},
        "ui": {"appearance": "dark", "editing_mode": "vi"},
        "logging": {"level": "debug"},
    }
    assert [p.name for p in loc.root.iterdir()] == ["config.json"]


def test_v2_config_is_read_without_rewriting_on_startup(tmp_path: Path) -> None:
    loc = _make_location(tmp_path)
    # Compact formatting intentionally differs from canonical indentation to prove no rewrite.
    raw_bytes = b'{"version":2,"ui":{"appearance":"light"}}\n'
    loc.config_path.write_bytes(raw_bytes)
    mtime_before = loc.config_path.stat().st_mtime_ns

    cfg = ConfigStore(loc).load_or_create()
    assert cfg.version == 2
    assert cfg.ui.appearance == "light"
    assert cfg.ui.editing_mode == "emacs"
    assert loc.config_path.read_bytes() == raw_bytes
    assert loc.config_path.stat().st_mtime_ns == mtime_before


def test_higher_unknown_schema_version_fails_closed_without_modifying_file(tmp_path: Path) -> None:
    loc = _make_location(tmp_path)
    future_raw = b'{"version": 3, "future_feature": true, "ui": {"appearance": "dark"}}\n'
    loc.config_path.write_bytes(future_raw)

    with pytest.raises(MatlabConfigError, match="newer release") as exc_info:
        ConfigStore(loc).load_or_create()
    assert str(loc.config_path) in str(exc_info.value)
    assert loc.config_path.read_bytes() == future_raw


def test_update_appearance_atomically_preserves_other_settings(tmp_path: Path) -> None:
    loc = _make_location(tmp_path)
    loc.config_path.write_text(
        json.dumps(
            {
                "version": 2,
                "matlab": {"root": "C:/MATLAB/R2026a", "no_figure": True},
                "ui": {"appearance": "system", "editing_mode": "vi"},
                "logging": {"level": "debug"},
            }
        ),
        encoding="utf-8",
    )
    store = ConfigStore(loc)
    updated = store.update_appearance("dark")
    assert updated.ui.appearance == "dark"
    assert updated.ui.editing_mode == "vi"
    assert updated.matlab.root == "C:/MATLAB/R2026a"
    assert updated.matlab.no_figure is True
    assert updated.logging.level == "debug"

    reloaded = store.load_or_create()
    assert reloaded == updated


@pytest.mark.parametrize(
    "bad_raw",
    [
        b"{not json",
        b"[]",
        b"{}",
        b'{"version": 2, "version": 2}',
        b'{"version": 0}',
        b'{"version": 3}',
        b'{"version": true}',
        b'{"version": 1, "unknown": 1}',
        b'{"version": 1, "ui": {"appearance": "dark"}}',
        b'{"version": 1, "ui": {"theme": "purple"}}',
        b'{"version": 2, "unknown": 1}',
        b'{"version": 2, "matlab": {"extra": 1}}',
        b'{"version": 2, "matlab": {"root": "line1\\nline2"}}',
        b'{"version": 2, "matlab": {"no_figure": "yes"}}',
        b'{"version": 2, "ui": {"editing_mode": "nano"}}',
        b'{"version": 2, "ui": {"theme": "dark"}}',
        b'{"version": 2, "ui": {"appearance": "purple"}}',
        b'{"version": 2, "logging": {"level": "trace"}}',
    ],
)
def test_malformed_or_invalid_config_errors_without_overwriting(
    tmp_path: Path,
    bad_raw: bytes,
) -> None:
    loc = _make_location(tmp_path)
    loc.config_path.write_bytes(bad_raw)

    with pytest.raises(MatlabConfigError, match="config.json"):
        parse_config_bytes(bad_raw, source_path=loc.config_path)

    err = io.StringIO()
    code = run_cli(
        [],
        backend=FakeSessionBackend(),
        env={},
        cwd=tmp_path,
        stdout=io.StringIO(),
        stderr=err,
        data_location=loc,
        is_tty=lambda: True,
        tui_runner=lambda **_kwargs: 0,
    )
    assert code == 1
    assert str(loc.config_path) in err.getvalue()
    assert loc.config_path.read_bytes() == bad_raw
    assert [p.name for p in loc.root.iterdir()] == ["config.json"]


def test_json_syntax_error_reports_line_column_and_recovery_hint(tmp_path: Path) -> None:
    cfg_path = tmp_path / "config.json"
    bad_raw = b'{\n  "version": 2,\n  "ui": {\n}\n'
    with pytest.raises(MatlabConfigError) as exc_info:
        parse_config_bytes(bad_raw, source_path=cfg_path)
    msg = str(exc_info.value)
    assert str(cfg_path) in msg
    assert "line" in msg and "column" in msg
    assert "rename it as a backup" in msg


def test_config_applies_and_respects_precedence_for_tui_launch(tmp_path: Path) -> None:
    r_cfg = make_fake_matlab_root(tmp_path, "cfg_R2025a", release="R2025a")
    r_env = make_fake_matlab_root(tmp_path, "env_R2025b", release="R2025b")
    r_cli = make_fake_matlab_root(tmp_path, "cli_R2026a", release="R2026a")
    r_path = make_fake_matlab_root(tmp_path, "path_R2026a", release="R2026a", with_exe=True)

    loc = _make_location(tmp_path)
    loc.config_path.write_text(
        json.dumps(
            {
                "version": 2,
                "matlab": {"root": r_cfg.as_posix(), "no_figure": True},
                "ui": {"appearance": "dark", "editing_mode": "vi"},
                "logging": {"level": "info"},
            }
        ),
        encoding="utf-8",
    )

    captured: list[dict[str, Any]] = []

    def fake_tui(**kwargs: Any) -> int:
        captured.append(kwargs)
        return 0

    # 1. config.json beats PATH and applies matlab.no_figure & ui settings
    code1 = run_cli(
        [],
        backend=FakeSessionBackend(),
        env={},
        cwd=tmp_path,
        stdout=io.StringIO(),
        stderr=io.StringIO(),
        which=lambda _cmd: str(r_path / "bin" / "matlab"),
        data_location=loc,
        is_tty=lambda: True,
        tui_runner=fake_tui,
    )
    assert code1 == 0
    assert captured[-1]["installation"].root == r_cfg
    assert captured[-1]["no_figure"] is True
    assert captured[-1]["config"].ui.editing_mode == "vi"
    assert captured[-1]["config"].ui.appearance == "dark"

    # 2. Environment beats config.json
    code2 = run_cli(
        [],
        backend=FakeSessionBackend(),
        env={"MATLAB_SHELL_ROOT": str(r_env)},
        cwd=tmp_path,
        stdout=io.StringIO(),
        stderr=io.StringIO(),
        data_location=loc,
        is_tty=lambda: True,
        tui_runner=fake_tui,
    )
    assert code2 == 0
    assert captured[-1]["installation"].root == r_env

    # 3. --matlab-root and --figure override env and config.json without mutating config.json
    code3 = run_cli(
        ["--matlab-root", str(r_cli), "--figure", "--attach", "MySession", "--cd"],
        backend=FakeSessionBackend(),
        env={"MATLAB_SHELL_ROOT": str(r_env)},
        cwd=tmp_path,
        stdout=io.StringIO(),
        stderr=io.StringIO(),
        data_location=loc,
        is_tty=lambda: True,
        tui_runner=fake_tui,
    )
    assert code3 == 0
    assert captured[-1]["installation"].root == r_cli
    assert captured[-1]["no_figure"] is False
    assert captured[-1]["attach_name"] == "MySession"
    assert captured[-1]["sync_cwd_on_attach"] is True
    assert ConfigStore(loc).load_or_create().matlab.no_figure is True


def test_cli_data_dir_relative_override_and_windows_outside_home_warning(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake_matlab = make_fake_matlab_root(tmp_path, "R2026a", release="R2026a")
    home_dir = tmp_path / "home"
    home_dir.mkdir()
    work_dir = tmp_path / "work"
    work_dir.mkdir()
    monkeypatch.setattr("matlab_shell.paths.sys.platform", "win32")

    captured: list[dict[str, Any]] = []
    err = io.StringIO()
    code = run_cli(
        ["--data-dir", "./isolated-data"],
        backend=FakeSessionBackend(),
        env={"MATLAB_SHELL_ROOT": str(fake_matlab)},
        cwd=work_dir,
        home=home_dir,
        stdout=io.StringIO(),
        stderr=err,
        is_tty=lambda: True,
        tui_runner=lambda **kwargs: (captured.append(kwargs), 0)[1],
    )
    assert code == 0
    expected_root = (work_dir / "isolated-data").resolve()
    assert captured[-1]["data_location"].root == expected_root
    assert (expected_root / "config.json").is_file()
    assert not (home_dir / ".matlab-shell").exists()
    assert "outside your user home directory" in err.getvalue()
    assert len(captured[-1]["startup_warnings"]) == 1


@pytest.mark.parametrize("bad_argv", [["demo.m"], ["-c", "disp(1)"], ["-i"], ["--tui"]])
def test_removed_cli_and_oneshot_flags_fail_with_argparse_error(
    tmp_path: Path,
    bad_argv: list[str],
) -> None:
    loc = _make_location(tmp_path, "unused_data")
    with pytest.raises(SystemExit) as exc_info:
        run_cli(
            bad_argv,
            backend=FakeSessionBackend(),
            cwd=tmp_path,
            data_location=loc,
            is_tty=lambda: True,
        )
    assert exc_info.value.code == 2
    assert not loc.config_path.exists()
    assert not loc.logs_dir.exists()


@pytest.mark.parametrize("flag", ["--version", "-v", "--help", "-h"])
def test_version_and_help_work_without_tty_and_touch_nothing(
    tmp_path: Path,
    flag: str,
    capsys: pytest.CaptureFixture[str],
) -> None:
    home_dir = tmp_path / "home"
    home_dir.mkdir()
    with pytest.raises(SystemExit) as exc_info:
        run_cli([flag], home=home_dir, is_tty=lambda: False)
    assert exc_info.value.code == 0
    assert capsys.readouterr().out.strip() != ""
    assert not (home_dir / ".matlab-shell").exists()


def test_paths_query_is_readonly_before_first_run_with_malformed_or_v1_config_and_no_tty(
    tmp_path: Path,
) -> None:
    home_dir = tmp_path / "home"
    home_dir.mkdir()
    prog_dir = tmp_path / "prog"
    prog_dir.mkdir()

    # 1. Before first run, without TTY: succeeds and creates nothing.
    out1 = io.StringIO()
    err1 = io.StringIO()
    code1 = run_cli(
        ["--paths"],
        cwd=tmp_path,
        home=home_dir,
        program_dir=prog_dir,
        stdout=out1,
        stderr=err1,
        is_tty=lambda: False,
    )
    assert code1 == 0
    assert err1.getvalue() == ""
    expected_default = (home_dir / ".matlab-shell").resolve()
    assert f"Program Directory: {prog_dir}" in out1.getvalue()
    assert f"Data Directory:    {expected_default}" in out1.getvalue()
    assert f"Config:            {expected_default / 'config.json'}" in out1.getvalue()
    assert f"Log:               {expected_default / 'logs' / 'app.log'}" in out1.getvalue()
    assert not expected_default.exists()

    # 2. Combined with --data-dir and malformed config.json: still succeeds without touching file.
    bad_dir = tmp_path / "malformed_profile"
    bad_dir.mkdir()
    bad_cfg = bad_dir / "config.json"
    bad_cfg.write_bytes(b"{corrupt json")
    if sys.platform != "win32":
        os.chmod(bad_cfg, 0o644)

    out2 = io.StringIO()
    code2 = run_cli(
        ["--data-dir", "./malformed_profile", "--paths"],
        cwd=tmp_path,
        home=home_dir,
        program_dir=prog_dir,
        stdout=out2,
        stderr=io.StringIO(),
        is_tty=lambda: False,
    )
    assert code2 == 0
    assert str(bad_dir.resolve()) in out2.getvalue()
    assert bad_cfg.read_bytes() == b"{corrupt json"
    assert not (bad_dir / "logs").exists()
    if sys.platform != "win32":
        assert stat.S_IMODE(bad_cfg.lstat().st_mode) == 0o644

    # 3. With legacy v1 config.json: --paths does NOT upgrade it.
    v1_dir = tmp_path / "v1_profile"
    v1_dir.mkdir()
    v1_raw = b'{"version": 1, "ui": {"theme": "dark"}}\n'
    (v1_dir / "config.json").write_bytes(v1_raw)
    code3 = run_cli(
        ["--data-dir", str(v1_dir), "--paths"],
        cwd=tmp_path,
        home=home_dir,
        program_dir=prog_dir,
        stdout=io.StringIO(),
        stderr=io.StringIO(),
        is_tty=lambda: False,
    )
    assert code3 == 0
    assert (v1_dir / "config.json").read_bytes() == v1_raw
