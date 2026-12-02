"""Tests for versioned `config.json` loading, validation, precedence, and CLI flags."""

from __future__ import annotations

import io
import json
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
    return DataLocation(root=root, source="portable")


def test_load_or_create_generates_default_config_json(tmp_path: Path) -> None:
    loc = _make_location(tmp_path)
    store = ConfigStore(loc)
    cfg = store.load_or_create()

    assert cfg == AppConfig()
    assert cfg.effective_matlab_root is None
    assert loc.config_path.is_file()
    raw = json.loads(loc.config_path.read_text(encoding="utf-8"))
    assert raw == {
        "version": 1,
        "matlab": {"root": "", "no_figure": False},
        "ui": {"theme": "system", "editing_mode": "emacs"},
        "logging": {"level": "info"},
    }


def test_update_theme_atomically_preserves_other_settings(tmp_path: Path) -> None:
    loc = _make_location(tmp_path)
    loc.config_path.write_text(
        json.dumps(
            {
                "version": 1,
                "matlab": {"root": "C:/MATLAB/R2026a", "no_figure": True},
                "ui": {"theme": "system", "editing_mode": "vi"},
                "logging": {"level": "debug"},
            }
        ),
        encoding="utf-8",
    )
    store = ConfigStore(loc)
    updated = store.update_theme("dark")
    assert updated.ui.theme == "dark"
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
        b'{"version": 1, "version": 1}',
        b'{"version": 2}',
        b'{"version": true}',
        b'{"version": 1, "unknown": 1}',
        b'{"version": 1, "matlab": {"extra": 1}}',
        b'{"version": 1, "matlab": {"root": "line1\\nline2"}}',
        b'{"version": 1, "matlab": {"no_figure": "yes"}}',
        b'{"version": 1, "ui": {"editing_mode": "nano"}}',
        b'{"version": 1, "ui": {"theme": "purple"}}',
        b'{"version": 1, "logging": {"level": "trace"}}',
    ],
)
def test_malformed_config_errors_without_overwriting(tmp_path: Path, bad_raw: bytes) -> None:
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


def test_config_applies_and_respects_precedence_for_tui_launch(tmp_path: Path) -> None:
    r_cfg = make_fake_matlab_root(tmp_path, "cfg_R2025a", release="R2025a")
    r_env = make_fake_matlab_root(tmp_path, "env_R2025b", release="R2025b")
    r_cli = make_fake_matlab_root(tmp_path, "cli_R2026a", release="R2026a")
    r_path = make_fake_matlab_root(tmp_path, "path_R2026a", release="R2026a", with_exe=True)

    loc = _make_location(tmp_path)
    loc.config_path.write_text(
        json.dumps(
            {
                "version": 1,
                "matlab": {"root": r_cfg.as_posix(), "no_figure": True},
                "ui": {"theme": "dark", "editing_mode": "vi"},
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
    assert captured[-1]["config"].ui.theme == "dark"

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


@pytest.mark.parametrize("flag", ["--version", "--help"])
def test_version_and_help_exit_cleanly_without_touching_data_dir(
    tmp_path: Path,
    flag: str,
) -> None:
    loc = DataLocation(root=tmp_path / "never_created", source="portable")
    with pytest.raises(SystemExit) as exc_info:
        run_cli([flag], data_location=loc)
    assert exc_info.value.code == 0
    assert not loc.root.exists()
