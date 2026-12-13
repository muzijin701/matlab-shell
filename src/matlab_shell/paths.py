"""Single user Data Directory resolution, permissions, and safe file helpers for matlab-shell."""

from __future__ import annotations

import os
import secrets
import stat
import sys
import time
from dataclasses import dataclass
from pathlib import Path

from matlab_shell.errors import MatlabConfigError

APP_DIR_NAME = "matlab-shell"
HOME_DATA_DIR_NAME = ".matlab-shell"
CONFIG_FILENAME = "config.json"
HISTORY_FILENAME = "history.txt"
LOGS_DIR_NAME = "logs"
APP_LOG_FILENAME = "app.log"

REPLACE_ATTEMPTS = 6
REPLACE_RETRY_SECONDS = 0.005


@dataclass(frozen=True)
class DataLocation:
    """Resolved single Data Directory for configuration, history, and logs."""

    root: Path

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


def ensure_private_dir(path: Path) -> None:
    """Create `path` if missing and enforce `0o700` on POSIX without following links."""
    if is_unsafe_link(path):
        raise OSError(f"Refusing symlink or junction directory: {path}")
    try:
        info = path.lstat()
    except FileNotFoundError:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.mkdir(mode=0o700, exist_ok=True)
        info = path.lstat()
    if is_unsafe_link(path) or not stat.S_ISDIR(info.st_mode):
        raise OSError(f"Refusing unsafe or non-directory path: {path}")
    if os.name != "nt":
        if stat.S_IMODE(info.st_mode) != 0o700:
            os.chmod(path, 0o700)


def _tighten_private_dir(path: Path) -> None:
    if os.name == "nt":
        return
    try:
        info = path.lstat()
    except FileNotFoundError:
        return
    if stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode):
        return
    if stat.S_IMODE(info.st_mode) & 0o077:
        os.chmod(path, 0o700)


def tighten_private_file(path: Path) -> None:
    """Tighten an existing sensitive regular file to `0o600` on POSIX without following symlinks."""
    if os.name == "nt":
        return
    try:
        info = path.lstat()
    except FileNotFoundError:
        return
    if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode):
        return
    if stat.S_IMODE(info.st_mode) & 0o177:
        if hasattr(os, "fchmod"):
            fd = open_nofollow(path, os.O_RDONLY)
            try:
                os.fchmod(fd, 0o600)
            finally:
                os.close(fd)
        else:
            os.chmod(path, 0o600)


def tighten_data_dir_permissions(location: DataLocation) -> list[str]:
    """Tighten existing app-owned sensitive directories and files on POSIX during normal startup."""
    if os.name == "nt":
        return []
    warnings: list[str] = []
    for directory in (location.root, location.logs_dir):
        try:
            _tighten_private_dir(directory)
        except OSError as exc:
            warnings.append(f"Could not tighten permissions on directory '{directory}': {exc}")

    sensitive_files = (
        location.config_path,
        location.history_path,
        location.app_log_path,
        location.app_log_path.with_name(f"{location.app_log_path.name}.prev"),
    )
    for file_path in sensitive_files:
        try:
            tighten_private_file(file_path)
        except OSError as exc:
            warnings.append(f"Could not tighten permissions on file '{file_path}': {exc}")
    return warnings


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


def resolve_program_dir(
    *,
    executable: Path | None = None,
    frozen: bool | None = None,
    project_root: Path | None = None,
) -> Path:
    """Resolve the read-only Program Directory containing the executables or package."""
    is_frozen = bool(getattr(sys, "frozen", False)) if frozen is None else frozen
    if is_frozen:
        exe = Path(executable) if executable is not None else Path(sys.executable)
        return exe.resolve().parent
    if project_root is not None:
        return Path(project_root).resolve()
    candidate_root = Path(__file__).resolve().parent.parent.parent
    if (candidate_root / "pyproject.toml").is_file():
        return candidate_root
    return Path(__file__).resolve().parent


def _resolve_home_dir(home: Path | None) -> Path:
    if home is not None:
        return home
    try:
        return Path.home()
    except (RuntimeError, OSError) as exc:
        raise MatlabConfigError(
            f"Unable to determine user home directory for default Data Directory (~/{HOME_DATA_DIR_NAME}): {exc}"
        ) from exc


def _expand_user_path(raw_text: str, *, home: Path | None) -> Path:
    if raw_text == "~":
        return _resolve_home_dir(home)
    if raw_text.startswith("~/") or (os.sep == "\\" and raw_text.startswith("~\\")):
        return _resolve_home_dir(home) / raw_text[2:]
    return Path(raw_text)


def resolve_data_dir(
    *,
    data_dir: str | Path | None = None,
    cwd: Path | None = None,
    home: Path | None = None,
    check_writable: bool = True,
) -> DataLocation:
    """Resolve the single user Data Directory (`~/.matlab-shell` or `--data-dir <path>`).

    Relative `--data-dir` paths resolve against `cwd`. Symlinks and Windows reparse points
    are rejected without falling back to `~/.matlab-shell`. When `check_writable=False`
    (read-only queries such as `--paths`), no directories or probe files are created.
    """
    if data_dir is not None:
        raw_text = str(data_dir).strip()
        if not raw_text:
            raise MatlabConfigError("Invalid --data-dir value: path must not be empty.")
        expanded = _expand_user_path(raw_text, home=home)
        if expanded.is_absolute():
            candidate = Path(os.path.normpath(str(expanded)))
        else:
            base_cwd = Path.cwd() if cwd is None else cwd
            candidate = Path(os.path.normpath(str(base_cwd / expanded)))
    else:
        home_dir = _resolve_home_dir(home)
        candidate = Path(os.path.normpath(str(home_dir / HOME_DATA_DIR_NAME)))

    try:
        info = candidate.lstat()
    except FileNotFoundError:
        info = None
    except NotADirectoryError:
        raise MatlabConfigError(
            f"Parent path for Data Directory '{candidate}' is not a directory."
        ) from None
    except OSError as exc:
        raise MatlabConfigError(f"Unable to inspect Data Directory '{candidate}': {exc}") from exc

    if info is not None:
        if is_unsafe_link(candidate):
            raise MatlabConfigError(
                f"Data Directory '{candidate}' must be a regular directory, not a symlink or reparse point."
            )
        if not stat.S_ISDIR(info.st_mode):
            raise MatlabConfigError(
                f"Data Directory '{candidate}' exists but is not a directory."
            )
        if check_writable and not _dir_writable(candidate):
            raise MatlabConfigError(f"Data Directory '{candidate}' is not writable.")
        return DataLocation(root=candidate.resolve())

    ancestor = candidate.parent
    while True:
        try:
            ancestor_info = ancestor.lstat()
            break
        except FileNotFoundError:
            if ancestor == ancestor.parent:
                raise MatlabConfigError(
                    f"Parent directory does not exist for Data Directory '{candidate}'."
                ) from None
            ancestor = ancestor.parent
        except NotADirectoryError:
            raise MatlabConfigError(
                f"Parent path for Data Directory '{candidate}' is not a directory."
            ) from None
        except OSError as exc:
            raise MatlabConfigError(
                f"Unable to inspect parent directory '{ancestor}' for Data Directory '{candidate}': {exc}"
            ) from exc

    if is_unsafe_link(ancestor):
        raise MatlabConfigError(
            f"Parent directory '{ancestor}' for Data Directory '{candidate}' must not be a symlink or reparse point."
        )
    if not stat.S_ISDIR(ancestor_info.st_mode):
        raise MatlabConfigError(
            f"Parent path '{ancestor}' for Data Directory '{candidate}' is not a directory."
        )
    if check_writable and not _dir_writable(ancestor):
        raise MatlabConfigError(
            f"Parent directory '{ancestor}' is not writable; cannot create Data Directory '{candidate}'."
        )

    relative_tail = candidate.relative_to(ancestor)
    return DataLocation(root=ancestor.resolve() / relative_tail)


def is_outside_home(path: Path, *, home: Path | None = None) -> bool:
    """Return True when `path` lies outside the current user's home directory."""
    try:
        home_dir = _resolve_home_dir(home).resolve()
    except MatlabConfigError:
        return False
    resolved_path = path.resolve()
    norm_path = Path(os.path.normcase(str(resolved_path)))
    norm_home = Path(os.path.normcase(str(home_dir)))
    try:
        norm_path.relative_to(norm_home)
        return False
    except ValueError:
        return True


def windows_data_dir_warning(
    location: DataLocation,
    *,
    home: Path | None = None,
    platform: str | None = None,
) -> str | None:
    """Return a startup permission reminder on Windows when Data Directory is outside home."""
    active_platform = sys.platform if platform is None else platform
    if active_platform != "win32":
        return None
    if not is_outside_home(location.root, home=home):
        return None
    return (
        f"Warning: Data Directory '{location.root}' is outside your user home directory. "
        "Please verify Windows folder permissions so other local accounts cannot access your "
        "configuration, command history, or logs."
    )
