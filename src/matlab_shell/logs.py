"""File-only rotating diagnostics logger (`<Data Directory>/logs/app.log`)."""

from __future__ import annotations

import logging
import os
import stat
from collections.abc import Mapping
from pathlib import Path
from typing import TextIO

from matlab_shell.config import LOG_LEVELS, LogLevel
from matlab_shell.paths import is_unsafe_link, open_nofollow, replace_with_retry

APP_LOG_LIMIT = 1 << 20  # 1 MiB
LOG_LEVEL_ENV_VAR = "MATLAB_SHELL_LOG_LEVEL"

_LEVEL_MAP: dict[str, int] = {
    "debug": logging.DEBUG,
    "info": logging.INFO,
    "warning": logging.WARNING,
    "error": logging.ERROR,
}


def resolve_log_level(
    config_level: LogLevel,
    *,
    env: Mapping[str, str] | None = None,
) -> tuple[int, str | None]:
    """Resolve effective logging level from config and optional `MATLAB_SHELL_LOG_LEVEL` override."""
    env_map = os.environ if env is None else env
    raw_override = env_map.get(LOG_LEVEL_ENV_VAR)
    if raw_override is not None and raw_override.strip():
        normalized = raw_override.strip().lower()
        if normalized in _LEVEL_MAP:
            return _LEVEL_MAP[normalized], None
        return (
            _LEVEL_MAP[config_level],
            f"Ignoring invalid {LOG_LEVEL_ENV_VAR}={raw_override!r}; "
            f"expected one of {', '.join(LOG_LEVELS)}. Using '{config_level}'.",
        )
    return _LEVEL_MAP[config_level], None


class SafeRotatingFileHandler(logging.Handler):
    """Lazy, symlink-safe append-only file handler rotating at `max_bytes` to `.prev`."""

    def __init__(self, path: Path, *, max_bytes: int = APP_LOG_LIMIT) -> None:
        super().__init__()
        self.path = path
        self.max_bytes = max_bytes
        self._stream: TextIO | None = None
        self._size = 0
        self._closed = False

    def handleError(self, record: logging.LogRecord) -> None:  # noqa: N802
        """Suppress logging I/O tracebacks so stderr never corrupts the TUI."""
        del record

    def _close_stream(self) -> None:
        if self._stream is not None:
            try:
                self._stream.close()
            except OSError:
                pass
            self._stream = None
        self._size = 0

    def _rotate_locked(self) -> None:
        if is_unsafe_link(self.path):
            raise OSError(f"Refusing symlink or junction log file: {self.path}")
        try:
            info = self.path.lstat()
        except FileNotFoundError:
            self._size = 0
            return
        if not stat.S_ISREG(info.st_mode):
            raise OSError(f"Refusing non-regular log file: {self.path}")

        prev = self.path.with_name(f"{self.path.name}.prev")
        if is_unsafe_link(prev):
            raise OSError(f"Refusing symlink or junction log backup: {prev}")
        try:
            prev_info = prev.lstat()
        except FileNotFoundError:
            prev_info = None
        if prev_info is not None and not stat.S_ISREG(prev_info.st_mode):
            raise OSError(f"Refusing non-regular log backup: {prev}")

        replace_with_retry(self.path, prev)
        self._size = 0

    def _open_locked(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if is_unsafe_link(self.path):
            raise OSError(f"Refusing symlink or junction log file: {self.path}")
        try:
            info = self.path.lstat()
        except FileNotFoundError:
            info = None
        if info is not None:
            if not stat.S_ISREG(info.st_mode):
                raise OSError(f"Refusing non-regular log file: {self.path}")
            if self.max_bytes > 0 and info.st_size > self.max_bytes:
                self._rotate_locked()

        fd = open_nofollow(self.path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        try:
            stat_after = os.fstat(fd)
            stream = os.fdopen(fd, "a", encoding="utf-8")
        except BaseException:
            os.close(fd)
            raise
        self._stream = stream
        self._size = stat_after.st_size

    def emit(self, record: logging.LogRecord) -> None:
        with self.lock:
            if self._closed:
                return
            try:
                line = self.format(record) + "\n"
                encoded_len = len(line.encode("utf-8"))
                if self._stream is None:
                    self._open_locked()
                if (
                    self.max_bytes > 0
                    and self._size > 0
                    and self._size + encoded_len > self.max_bytes
                ):
                    self._close_stream()
                    self._rotate_locked()
                    self._open_locked()
                assert self._stream is not None
                self._stream.write(line)
                self._stream.flush()
                self._size += encoded_len
            except Exception:
                self._close_stream()
                self.handleError(record)

    def close(self) -> None:
        with self.lock:
            self._closed = True
            self._close_stream()
        super().close()


def configure_logging(
    log_path: Path,
    *,
    level: int = logging.INFO,
    max_bytes: int = APP_LOG_LIMIT,
) -> SafeRotatingFileHandler:
    """Attach the rotating file logger for `matlab_shell` without writing to stdout/stderr."""
    pkg_logger = logging.getLogger("matlab_shell")
    for existing in list(pkg_logger.handlers):
        if isinstance(existing, SafeRotatingFileHandler):
            pkg_logger.removeHandler(existing)
            existing.close()

    handler = SafeRotatingFileHandler(log_path, max_bytes=max_bytes)
    handler.setLevel(level)
    handler.setFormatter(
        logging.Formatter(
            fmt="%(asctime)s %(levelname)s %(name)s: %(message)s",
            datefmt="%Y-%m-%dT%H:%M:%S",
        )
    )
    pkg_logger.setLevel(level)
    pkg_logger.propagate = False
    pkg_logger.addHandler(handler)
    return handler


def close_logging(handler: SafeRotatingFileHandler | None) -> None:
    """Detach and close the active rotating file log handler."""
    if handler is None:
        return
    pkg_logger = logging.getLogger("matlab_shell")
    if handler in pkg_logger.handlers:
        pkg_logger.removeHandler(handler)
    handler.close()
