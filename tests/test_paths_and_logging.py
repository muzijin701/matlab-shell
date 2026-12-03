"""Tests for two-tier Data Directory resolution and safe rotating file logging."""

from __future__ import annotations

import logging
import os
import sys
from pathlib import Path

import pytest

from matlab_shell.errors import MatlabConfigError
from matlab_shell.logs import (
    SafeRotatingFileHandler,
    close_logging,
    configure_logging,
    resolve_log_level,
)
from matlab_shell.paths import DataLocation, resolve_data_dir


def test_resolve_data_dir_frozen_prefers_portable_data_over_home(tmp_path: Path) -> None:
    program_dir = tmp_path / "portable_app"
    program_dir.mkdir()
    exe = program_dir / "msh.exe"
    exe.write_text("", encoding="utf-8")
    portable_data = program_dir / "data"
    portable_data.mkdir()

    home_dir = tmp_path / "home"
    home_dir.mkdir()
    (home_dir / ".matlab-shell").mkdir()

    loc = resolve_data_dir(executable=exe, frozen=True, home=home_dir)
    assert loc == DataLocation(root=portable_data.resolve(), source="portable")
    assert loc.config_path == portable_data.resolve() / "config.json"
    assert loc.history_path == portable_data.resolve() / "history.txt"
    assert loc.app_log_path == portable_data.resolve() / "logs" / "app.log"


def test_resolve_data_dir_falls_back_to_home_when_portable_missing(tmp_path: Path) -> None:
    program_dir = tmp_path / "installed_app"
    program_dir.mkdir()
    exe = program_dir / "msh.exe"
    exe.write_text("", encoding="utf-8")

    home_dir = tmp_path / "home"
    home_dir.mkdir()

    loc = resolve_data_dir(executable=exe, frozen=True, home=home_dir)
    assert loc == DataLocation(root=(home_dir / ".matlab-shell").resolve(), source="home")


def test_resolve_data_dir_source_checkout_vs_site_packages(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "pyproject.toml").write_text("[project]\nname='matlab-shell'\n", encoding="utf-8")
    (repo / "data").mkdir()
    home_dir = tmp_path / "home"
    home_dir.mkdir()

    loc = resolve_data_dir(frozen=False, project_root=repo, home=home_dir)
    assert loc.source == "portable"
    assert loc.root == (repo / "data").resolve()

    site_pkg = tmp_path / "venv" / "Lib" / "site-packages" / "matlab_shell"
    site_pkg.mkdir(parents=True)
    (site_pkg / "data").mkdir()
    loc_site = resolve_data_dir(frozen=False, project_root=site_pkg, home=home_dir)
    assert loc_site.source == "home"
    assert loc_site.root == (home_dir / ".matlab-shell").resolve()


def test_resolve_data_dir_rejects_portable_symlink_without_falling_back(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    program_dir = tmp_path / "app"
    program_dir.mkdir()
    exe = program_dir / "msh"
    exe.write_text("", encoding="utf-8")
    real_target = tmp_path / "real_target"
    real_target.mkdir()
    home_dir = tmp_path / "home"
    home_dir.mkdir()

    portable_link = program_dir / "data"
    try:
        os.symlink(real_target, portable_link, target_is_directory=True)
    except (OSError, NotImplementedError):
        portable_link.mkdir()
        monkeypatch.setattr("matlab_shell.paths.is_unsafe_link", lambda p: p == portable_link)

    (home_dir / ".matlab-shell").mkdir()
    with pytest.raises(MatlabConfigError, match="refusing to fall back"):
        resolve_data_dir(executable=exe, frozen=True, home=home_dir)


def test_resolve_data_dir_rejects_regular_file_named_data(
    tmp_path: Path,
) -> None:
    program_dir = tmp_path / "app"
    program_dir.mkdir()
    exe = program_dir / "msh"
    exe.write_text("", encoding="utf-8")
    (program_dir / "data").write_text("not a directory", encoding="utf-8")
    home_dir = tmp_path / "home"
    home_dir.mkdir()
    (home_dir / ".matlab-shell").mkdir()

    with pytest.raises(MatlabConfigError, match="refusing to fall back"):
        resolve_data_dir(executable=exe, frozen=True, home=home_dir)


def test_resolve_data_dir_rejects_unwritable_portable_dir_without_falling_back(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    program_dir = tmp_path / "app"
    program_dir.mkdir()
    exe = program_dir / "msh"
    exe.write_text("", encoding="utf-8")
    (program_dir / "data").mkdir()
    home_dir = tmp_path / "home"
    home_dir.mkdir()
    (home_dir / ".matlab-shell").mkdir()
    monkeypatch.setattr("matlab_shell.paths._dir_writable", lambda _path: False)

    with pytest.raises(MatlabConfigError, match="refusing to fall back"):
        resolve_data_dir(executable=exe, frozen=True, home=home_dir)


def test_resolve_data_dir_fails_when_both_tiers_unwritable(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    program_dir = tmp_path / "app"
    program_dir.mkdir()
    exe = program_dir / "msh"
    exe.write_text("", encoding="utf-8")
    home_dir = tmp_path / "missing_home"

    monkeypatch.setattr("matlab_shell.paths._dir_writable", lambda _p: False)
    with pytest.raises(MatlabConfigError, match="Unable to locate a writable Data Directory"):
        resolve_data_dir(executable=exe, frozen=True, home=home_dir)


def test_logging_lazy_creation_rotation_and_no_terminal_output(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    log_path = tmp_path / "logs" / "app.log"
    handler = configure_logging(log_path, level=logging.INFO, max_bytes=180)
    try:
        assert not log_path.exists()
        pkg_logger = logging.getLogger("matlab_shell.test_logger")
        pkg_logger.debug("ignored debug message")
        assert not log_path.exists()

        for idx in range(10):
            pkg_logger.info("event-%02d: %s", idx, "x" * 40)

        captured = capsys.readouterr()
        assert captured.out == ""
        assert captured.err == ""
        assert log_path.is_file()
        prev_path = log_path.with_name("app.log.prev")
        assert prev_path.is_file()
        assert "event-09" in log_path.read_text(encoding="utf-8")
        assert log_path.stat().st_size <= 180
    finally:
        close_logging(handler)


def test_resolve_log_level_env_override_and_invalid_fallback() -> None:
    lvl, warn = resolve_log_level("info", env={"MATLAB_SHELL_LOG_LEVEL": "DEBUG"})
    assert lvl == logging.DEBUG
    assert warn is None

    lvl_bad, warn_bad = resolve_log_level("warning", env={"MATLAB_SHELL_LOG_LEVEL": "verbose"})
    assert lvl_bad == logging.WARNING
    assert warn_bad is not None
    assert "MATLAB_SHELL_LOG_LEVEL" in warn_bad


def test_safe_rotating_handler_rejects_symlink_without_crashing(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    log_dir = tmp_path / "logs"
    log_dir.mkdir()
    log_path = log_dir / "app.log"
    secret = tmp_path / "secret.txt"
    secret.write_text("keep", encoding="utf-8")

    try:
        os.symlink(secret, log_path)
    except (OSError, NotImplementedError):
        log_path.write_text("", encoding="utf-8")
        monkeypatch.setattr("matlab_shell.logs.is_unsafe_link", lambda p: p == log_path)

    handler = SafeRotatingFileHandler(log_path, max_bytes=1024)
    try:
        record = logging.LogRecord(
            name="matlab_shell.test",
            level=logging.INFO,
            pathname=__file__,
            lineno=1,
            msg="hello",
            args=(),
            exc_info=None,
        )
        handler.emit(record)
        assert secret.read_text(encoding="utf-8") == "keep"
    finally:
        handler.close()


@pytest.mark.skipif(sys.platform == "win32", reason="chmod directory read-only check is POSIX-specific")
def test_resolve_data_dir_rejects_readonly_portable_dir_on_posix(tmp_path: Path) -> None:
    program_dir = tmp_path / "ro_app"
    program_dir.mkdir()
    exe = program_dir / "msh"
    exe.write_text("", encoding="utf-8")
    portable = program_dir / "data"
    portable.mkdir()
    portable.chmod(0o555)
    home_dir = tmp_path / "home"
    home_dir.mkdir()
    (home_dir / ".matlab-shell").mkdir()
    try:
        with pytest.raises(MatlabConfigError, match="refusing to fall back"):
            resolve_data_dir(executable=exe, frozen=True, home=home_dir)
    finally:
        portable.chmod(0o755)
