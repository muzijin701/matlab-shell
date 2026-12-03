"""Two-tier Data Directory resolution and safe file helpers for matlab-shell."""

from __future__ import annotations

import os
import secrets
import stat
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from matlab_shell.errors import MatlabConfigError

APP_DIR_NAME = "matlab-shell"
HOME_DATA_DIR_NAME = ".matlab-shell"
CONFIG_FILENAME = "config.json"
HISTORY_FILENAME = "history.txt"
LOGS_DIR_NAME = "logs"
APP_LOG_FILENAME = "app.log"

REPLACE_ATTEMPTS = 4
REPLACE_RETRY_SECONDS = 0.005

DataSource = Literal["portable", "home"]


@dataclass(frozen=True)
class DataLocation:
    """Resolved Data Directory and the selection tier that produced it."""

    root: Path
    source: DataSource

    @property
    def config_path(self) -> Path:
        """Return the `config.json` path inside this Data Directory."""
        return self.root / CONFIG_FILENAME

    @property
    def history_path(self) -> Path:
        """Return the plain-text Command History path inside this Data Directory."""
        return self.root / HISTORY_FILENAME

    @property
    def logs_dir(self) -> Path:
        """Return the log directory path inside this Data Directory."""
        return self.root / LOGS_DIR_NAME

    @property
    def app_log_path(self) -> Path:
        """Return the primary rotating application log file path."""
        return self.logs_dir / APP_LOG_FILENAME


def is_unsafe_link(path: Path) -> bool:
    """Return True if `path` exists as a symlink or Windows reparse point (junction)."""
    try:
        info = path.lstat()
    except FileNotFoundError:
        return False
    except OSError:
        return True
    if stat.S_ISLNK(info.st_mode):
        return True
    reparse_flag = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)
    if reparse_flag and (getattr(info, "st_file_attributes", 0) & reparse_flag):
        return True
    return False


def open_nofollow(path: Path, flags: int, mode: int = 0o600) -> int:
    """Open a regular file without following symlinks or Windows junctions."""
    no_follow = getattr(os, "O_NOFOLLOW", 0)
    if not no_follow and is_unsafe_link(path):
        raise OSError(f"Refusing symlink or junction path: {path}")
    fd = os.open(path, flags | no_follow, mode)
    try:
        if not no_follow:
            info = path.lstat()
            reparse_flag = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)
            if (
                not stat.S_ISREG(info.st_mode)
                or (reparse_flag and (getattr(info, "st_file_attributes", 0) & reparse_flag))
                or not os.path.samestat(info, os.fstat(fd))
            ):
                raise OSError(f"Refusing unsafe non-regular file: {path}")
        else:
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode):
                raise OSError(f"Refusing non-regular file: {path}")
        return fd
    except BaseException:
        os.close(fd)
        raise


def replace_with_retry(source: Path | str, target: Path) -> None:
    """Atomically replace `target` with `source`, tolerating brief Windows reader locks."""
    for attempt in range(REPLACE_ATTEMPTS):
        try:
            os.replace(source, target)
            return
        except PermissionError:
            if attempt + 1 == REPLACE_ATTEMPTS:
                raise
            time.sleep(REPLACE_RETRY_SECONDS * (attempt + 1))


def _dir_writable(path: Path) -> bool:
    probe = path / f".{APP_DIR_NAME}-write-probe-{os.getpid()}-{secrets.token_hex(4)}"
    try:
        fd = os.open(probe, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        os.close(fd)
        probe.unlink()
        return True
    except OSError:
        try:
            probe.unlink(missing_ok=True)
        except OSError:
            pass
        return False


def _is_site_packages_path(path: Path) -> bool:
    parts = {part.lower() for part in path.parts}
    return "site-packages" in parts or "dist-packages" in parts


def resolve_data_dir(
    *,
    executable: Path | None = None,
    frozen: bool | None = None,
    home: Path | None = None,
    project_root: Path | None = None,
) -> DataLocation:
    """Resolve the single Data Directory: portable `data/` -> `~/.matlab-shell`."""
    is_frozen = bool(getattr(sys, "frozen", False)) if frozen is None else frozen

    portable_base: Path | None = None
    if is_frozen:
        exe = Path(executable) if executable is not None else Path(sys.executable)
        portable_base = exe.resolve().parent
    else:
        if project_root is not None:
            if not _is_site_packages_path(project_root) and (project_root / "pyproject.toml").is_file():
                portable_base = project_root
        else:
            candidate_root = Path(__file__).resolve().parent.parent.parent
            if not _is_site_packages_path(candidate_root) and (candidate_root / "pyproject.toml").is_file():
                portable_base = candidate_root

    if portable_base is not None:
        portable = portable_base / "data"
        try:
            portable.lstat()
            portable_exists = True
        except FileNotFoundError:
            portable_exists = False
        except OSError:
            portable_exists = True

        if portable_exists:
            if not is_unsafe_link(portable) and portable.is_dir() and _dir_writable(portable):
                return DataLocation(root=portable.resolve(), source="portable")
            raise MatlabConfigError(
                f"Portable Data Directory '{portable}' exists but is unsafe or not writable; "
                "refusing to fall back to Installed Mode."
            )

    home_dir: Path | None
    if home is not None:
        home_dir = home
    else:
        try:
            home_dir = Path.home()
        except (RuntimeError, OSError):
            home_dir = None

    if home_dir is not None:
        home_candidate = home_dir / HOME_DATA_DIR_NAME
        try:
            home_candidate.lstat()
            candidate_exists = True
        except FileNotFoundError:
            candidate_exists = False
        except OSError:
            candidate_exists = True

        if candidate_exists:
            if (
                not is_unsafe_link(home_candidate)
                and home_candidate.is_dir()
                and _dir_writable(home_candidate)
            ):
                return DataLocation(root=home_candidate.resolve(), source="home")
        elif not is_unsafe_link(home_dir) and home_dir.is_dir() and _dir_writable(home_dir):
            return DataLocation(root=home_candidate.resolve(), source="home")

    raise MatlabConfigError(
        "Unable to locate a writable Data Directory "
        f"(checked portable 'data/' next to the executable and '~/{HOME_DATA_DIR_NAME}')."
    )
