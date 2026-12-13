"""Tests for single user Data Directory resolution, permissions, history, and rotating logs."""

from __future__ import annotations

import logging
import os
import stat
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
from matlab_shell.paths import (
    DataLocation,
    ensure_private_dir,
    resolve_data_dir,
    resolve_program_dir,
    tighten_data_dir_permissions,
    windows_data_dir_warning,
)
from matlab_shell.tui import SafeFileHistory


def test_resolve_data_dir_defaults_to_home_and_ignores_program_data_folder(tmp_path: Path) -> None:
    home_dir = tmp_path / "home"
    home_dir.mkdir()
    program_dir = tmp_path / "app"
    program_dir.mkdir()
    (program_dir / "data").mkdir()

    loc = resolve_data_dir(home=home_dir, cwd=program_dir)
    expected = (home_dir / ".matlab-shell").resolve()
    assert loc == DataLocation(root=expected)
    assert loc.config_path == expected / "config.json"
    assert loc.history_path == expected / "history.txt"
    assert loc.app_log_path == expected / "logs" / "app.log"
    assert not expected.exists()


def test_resolve_data_dir_accepts_relative_and_absolute_override(tmp_path: Path) -> None:
    work_dir = tmp_path / "work"
    work_dir.mkdir()
    home_dir = tmp_path / "home"
    home_dir.mkdir()

    rel_loc = resolve_data_dir(data_dir="./custom/profile", cwd=work_dir, home=home_dir)
    assert rel_loc.root == (work_dir / "custom" / "profile").resolve()
    assert not rel_loc.root.exists()

    abs_target = tmp_path / "explicit_abs"
    abs_target.mkdir()
    abs_loc = resolve_data_dir(data_dir=abs_target, cwd=work_dir, home=home_dir)
    assert abs_loc.root == abs_target.resolve()

    tilde_loc = resolve_data_dir(data_dir="~/alt-msh", cwd=work_dir, home=home_dir)
    assert tilde_loc.root == (home_dir / "alt-msh").resolve()


def test_resolve_data_dir_rejects_empty_symlink_file_and_unwritable_without_fallback(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    home_dir = tmp_path / "home"
    home_dir.mkdir()
    (home_dir / ".matlab-shell").mkdir()

    with pytest.raises(MatlabConfigError, match="must not be empty"):
        resolve_data_dir(data_dir="   ", cwd=tmp_path, home=home_dir)

    file_target = tmp_path / "plain.txt"
    file_target.write_text("not a dir", encoding="utf-8")
    with pytest.raises(MatlabConfigError, match="not a directory"):
        resolve_data_dir(data_dir=file_target, cwd=tmp_path, home=home_dir)

    with pytest.raises(MatlabConfigError, match="not a directory"):
        resolve_data_dir(data_dir=file_target / "sub", cwd=tmp_path, home=home_dir)

    real_target = tmp_path / "real_target"
    real_target.mkdir()
    link_dir = tmp_path / "link_data"
    try:
        os.symlink(real_target, link_dir, target_is_directory=True)
    except (OSError, NotImplementedError):
        link_dir.mkdir()
        monkeypatch.setattr("matlab_shell.paths.is_unsafe_link", lambda p: p == link_dir)

    with pytest.raises(MatlabConfigError, match="symlink or reparse point"):
        resolve_data_dir(data_dir=link_dir, cwd=tmp_path, home=home_dir)

    with pytest.raises(MatlabConfigError, match="symlink or reparse point"):
        resolve_data_dir(data_dir=link_dir / "nested", cwd=tmp_path, home=home_dir)

    unwritable = tmp_path / "readonly"
    unwritable.mkdir()
    monkeypatch.setattr("matlab_shell.paths._dir_writable", lambda _p: False)
    with pytest.raises(MatlabConfigError, match="not writable"):
        resolve_data_dir(data_dir=unwritable, cwd=tmp_path, home=home_dir)

    with pytest.raises(MatlabConfigError, match="not writable"):
        resolve_data_dir(data_dir=unwritable / "new_child", cwd=tmp_path, home=home_dir)


def test_resolve_data_dir_readonly_query_skips_write_probe(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    target = tmp_path / "ro_target"
    target.mkdir()

    def fail_if_probed(_path: Path) -> bool:
        raise AssertionError("_dir_writable must not be called for read-only queries")

    monkeypatch.setattr("matlab_shell.paths._dir_writable", fail_if_probed)
    loc = resolve_data_dir(data_dir=target / "not_created", cwd=tmp_path, check_writable=False)
    assert loc.root == (target / "not_created").resolve()
    assert not loc.root.exists()


def test_resolve_program_dir_frozen_and_source(tmp_path: Path) -> None:
    exe = tmp_path / "bin" / "msh.exe"
    exe.parent.mkdir()
    exe.write_text("", encoding="utf-8")
    assert resolve_program_dir(executable=exe, frozen=True) == exe.parent.resolve()
    assert resolve_program_dir(frozen=False, project_root=tmp_path) == tmp_path.resolve()


def test_windows_data_dir_warning_only_outside_home(tmp_path: Path) -> None:
    home_dir = tmp_path / "Users" / "alice"
    home_dir.mkdir(parents=True)
    inside = DataLocation(root=home_dir / ".matlab-shell")
    outside = DataLocation(root=tmp_path / "shared" / "msh-data")

    assert windows_data_dir_warning(inside, home=home_dir, platform="win32") is None
    warning = windows_data_dir_warning(outside, home=home_dir, platform="win32")
    assert warning is not None
    assert str(outside.root) in warning
    assert "home directory" in warning.lower()
    assert windows_data_dir_warning(outside, home=home_dir, platform="linux") is None


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX mode bits are Unix-specific")
def test_posix_permissions_creation_and_tightening_without_following_symlinks(
    tmp_path: Path,
) -> None:
    data_root = tmp_path / "msh_data"
    data_root.mkdir(mode=0o755)
    os.chmod(data_root, 0o755)
    logs_dir = data_root / "logs"
    logs_dir.mkdir(mode=0o755)
    os.chmod(logs_dir, 0o755)

    loc = DataLocation(root=data_root)
    loc.config_path.write_text('{"version": 2}\n', encoding="utf-8")
    os.chmod(loc.config_path, 0o644)
    loc.history_path.write_text("# hist\n+x = 1\n", encoding="utf-8")
    os.chmod(loc.history_path, 0o644)

    external = tmp_path / "external_secret.txt"
    external.write_text("do not chmod", encoding="utf-8")
    os.chmod(external, 0o644)
    os.symlink(external, loc.app_log_path)

    warnings = tighten_data_dir_permissions(loc)
    assert warnings == []
    assert stat.S_IMODE(loc.root.lstat().st_mode) == 0o700
    assert stat.S_IMODE(loc.logs_dir.lstat().st_mode) == 0o700
    assert stat.S_IMODE(loc.config_path.lstat().st_mode) == 0o600
    assert stat.S_IMODE(loc.history_path.lstat().st_mode) == 0o600
    assert stat.S_IMODE(external.lstat().st_mode) == 0o644

    new_private = tmp_path / "created_private"
    ensure_private_dir(new_private)
    assert stat.S_IMODE(new_private.lstat().st_mode) == 0o700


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


def test_logging_tolerates_concurrent_rotation_contention(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    log_path = tmp_path / "logs" / "app.log"
    h1 = SafeRotatingFileHandler(log_path, max_bytes=120)
    h2 = SafeRotatingFileHandler(log_path, max_bytes=120)
    fmt = logging.Formatter("%(levelname)s: %(message)s")
    h1.setFormatter(fmt)
    h2.setFormatter(fmt)

    try:
        for idx in range(12):
            rec = logging.LogRecord(
                name="matlab_shell.concurrent",
                level=logging.INFO,
                pathname=__file__,
                lineno=1,
                msg=f"entry-{idx:02d}-" + ("z" * 45),
                args=(),
                exc_info=None,
            )
            (h1 if idx % 2 == 0 else h2).emit(rec)
        assert log_path.is_file()
        assert log_path.with_name("app.log.prev").is_file()

        # Simulate Windows PermissionError during rotation: emit continues appending safely.
        def blocked_replace(_src: Path | str, _dst: Path) -> None:
            raise PermissionError("held by another instance")

        monkeypatch.setattr("matlab_shell.logs.replace_with_retry", blocked_replace)
        rec_after = logging.LogRecord(
            name="matlab_shell.concurrent",
            level=logging.INFO,
            pathname=__file__,
            lineno=1,
            msg="still-logged-under-contention-" + ("q" * 90),
            args=(),
            exc_info=None,
        )
        h1.emit(rec_after)
        assert "still-logged-under-contention" in log_path.read_text(encoding="utf-8")
    finally:
        h1.close()
        h2.close()


def test_safe_file_history_roundtrip_and_symlink_protection(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    hist_path = tmp_path / "data" / "history.txt"
    hist = SafeFileHistory(hist_path)
    hist.store_string("x = 1;")
    hist.store_string("for k = 1:3\n  disp(k)\nend")

    loaded = list(hist.load_history_strings())
    assert loaded == ["for k = 1:3\n  disp(k)\nend", "x = 1;"]
    if sys.platform != "win32":
        assert stat.S_IMODE(hist_path.lstat().st_mode) == 0o600
        assert stat.S_IMODE(hist_path.parent.lstat().st_mode) == 0o700

    # Refuses writing through a symlink without crashing.
    target = tmp_path / "secret.txt"
    target.write_text("keep", encoding="utf-8")
    link_hist = tmp_path / "link_history.txt"
    try:
        os.symlink(target, link_hist)
    except (OSError, NotImplementedError):
        link_hist.write_text("", encoding="utf-8")
        monkeypatch.setattr("matlab_shell.tui.is_unsafe_link", lambda p: p == link_hist)

    unsafe_hist = SafeFileHistory(link_hist)
    unsafe_hist.store_string("should not overwrite")
    assert target.read_text(encoding="utf-8") == "keep"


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
def test_resolve_data_dir_rejects_readonly_dir_on_posix(tmp_path: Path) -> None:
    ro_dir = tmp_path / "ro_data"
    ro_dir.mkdir()
    ro_dir.chmod(0o555)
    home_dir = tmp_path / "home"
    home_dir.mkdir()
    (home_dir / ".matlab-shell").mkdir()
    try:
        with pytest.raises(MatlabConfigError, match="not writable"):
            resolve_data_dir(data_dir=ro_dir, cwd=tmp_path, home=home_dir)
    finally:
        ro_dir.chmod(0o755)
