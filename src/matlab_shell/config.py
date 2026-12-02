"""Versioned JSON configuration store (`config.json`) for matlab-shell."""

from __future__ import annotations

import json
import os
import secrets
import stat
import threading
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Literal

from matlab_shell.errors import MatlabConfigError
from matlab_shell.paths import (
    CONFIG_FILENAME,
    DataLocation,
    is_unsafe_link,
    open_nofollow,
    replace_with_retry,
)
from matlab_shell.tui_theme import THEME_MODES, ThemeMode

CONFIG_VERSION: Literal[1] = 1
EditingMode = Literal["emacs", "vi"]
LogLevel = Literal["debug", "info", "warning", "error"]
EDITING_MODES: tuple[EditingMode, ...] = ("emacs", "vi")
LOG_LEVELS: tuple[LogLevel, ...] = ("debug", "info", "warning", "error")

_TOP_LEVEL_KEYS = frozenset({"version", "matlab", "ui", "logging"})
_MATLAB_KEYS = frozenset({"root", "no_figure"})
_UI_KEYS = frozenset({"theme", "editing_mode"})
_LOGGING_KEYS = frozenset({"level"})


@dataclass(frozen=True)
class MatlabConfig:
    """MATLAB discovery and session launch defaults."""

    root: str = ""
    no_figure: bool = False


@dataclass(frozen=True)
class UiConfig:
    """Terminal UI appearance and Command Input key-mode defaults."""

    theme: ThemeMode = "system"
    editing_mode: EditingMode = "emacs"


@dataclass(frozen=True)
class LoggingConfig:
    """File logging configuration."""

    level: LogLevel = "info"


@dataclass(frozen=True)
class AppConfig:
    """Resolved versioned user configuration stored in `config.json`."""

    version: Literal[1] = CONFIG_VERSION
    matlab: MatlabConfig = field(default_factory=MatlabConfig)
    ui: UiConfig = field(default_factory=UiConfig)
    logging: LoggingConfig = field(default_factory=LoggingConfig)

    @property
    def effective_matlab_root(self) -> str | None:
        """Return configured MATLAB root path or None when unset."""
        cleaned = self.matlab.root.strip()
        return cleaned if cleaned else None

    def to_dict(self) -> dict[str, Any]:
        """Serialize configuration to the canonical `config.json` dictionary."""
        return {
            "version": self.version,
            "matlab": {
                "root": self.matlab.root,
                "no_figure": self.matlab.no_figure,
            },
            "ui": {
                "theme": self.ui.theme,
                "editing_mode": self.ui.editing_mode,
            },
            "logging": {
                "level": self.logging.level,
            },
        }


def _reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise MatlabConfigError(f"Duplicate configuration key {key!r}.")
        result[key] = value
    return result


def _expect_section(
    root: dict[str, Any],
    name: str,
    allowed_keys: frozenset[str],
    source_path: Path,
) -> dict[str, Any]:
    section = root.get(name)
    if section is None:
        return {}
    if not isinstance(section, dict):
        raise MatlabConfigError(
            f"Invalid configuration section '{name}' in {source_path}: expected JSON object."
        )
    unknown = sorted(set(section.keys()) - allowed_keys)
    if unknown:
        raise MatlabConfigError(
            f"Unknown configuration key(s) under '{name}' in {source_path}: {', '.join(unknown)}. "
            f"Allowed keys: {', '.join(sorted(allowed_keys))}."
        )
    return section


def parse_config_bytes(raw: bytes, *, source_path: Path) -> AppConfig:
    """Strictly parse and validate raw UTF-8 `config.json` bytes."""
    try:
        parsed = json.loads(raw.decode("utf-8"), object_pairs_hook=_reject_duplicate_keys)
    except MatlabConfigError as exc:
        raise MatlabConfigError(f"Invalid configuration file {source_path}: {exc}") from exc
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise MatlabConfigError(f"Invalid configuration file {source_path}: {exc}") from exc

    if not isinstance(parsed, dict):
        raise MatlabConfigError(
            f"Invalid configuration file {source_path}: expected JSON object at root."
        )

    unknown_top = sorted(set(parsed.keys()) - _TOP_LEVEL_KEYS)
    if unknown_top:
        raise MatlabConfigError(
            f"Unknown configuration key(s) in {source_path}: {', '.join(unknown_top)}. "
            f"Allowed keys: {', '.join(sorted(_TOP_LEVEL_KEYS))}."
        )

    version_raw = parsed.get("version")
    if isinstance(version_raw, bool) or version_raw != CONFIG_VERSION:
        raise MatlabConfigError(
            f"Unsupported 'version' in {source_path}: expected {CONFIG_VERSION}, got {version_raw!r}."
        )

    matlab_sec = _expect_section(parsed, "matlab", _MATLAB_KEYS, source_path)
    root_raw = matlab_sec.get("root", "")
    if not isinstance(root_raw, str) or "\r" in root_raw or "\n" in root_raw:
        raise MatlabConfigError(
            f"Invalid 'matlab.root' in {source_path}: expected a single-line string."
        )
    matlab_root = root_raw.strip()

    no_figure_raw = matlab_sec.get("no_figure", False)
    if not isinstance(no_figure_raw, bool):
        raise MatlabConfigError(
            f"Invalid 'matlab.no_figure' in {source_path}: expected a boolean."
        )

    ui_sec = _expect_section(parsed, "ui", _UI_KEYS, source_path)
    theme_raw = ui_sec.get("theme", "system")
    if not isinstance(theme_raw, str) or theme_raw not in THEME_MODES:
        raise MatlabConfigError(
            f"Invalid 'ui.theme' in {source_path}: expected 'system', 'light', or 'dark', got {theme_raw!r}."
        )
    theme: ThemeMode = theme_raw  # type: ignore[assignment]

    editing_raw = ui_sec.get("editing_mode", "emacs")
    if not isinstance(editing_raw, str) or editing_raw not in EDITING_MODES:
        raise MatlabConfigError(
            f"Invalid 'ui.editing_mode' in {source_path}: expected 'emacs' or 'vi', got {editing_raw!r}."
        )
    editing_mode: EditingMode = editing_raw  # type: ignore[assignment]

    logging_sec = _expect_section(parsed, "logging", _LOGGING_KEYS, source_path)
    level_raw = logging_sec.get("level", "info")
    if not isinstance(level_raw, str) or level_raw not in LOG_LEVELS:
        raise MatlabConfigError(
            f"Invalid 'logging.level' in {source_path}: expected one of {', '.join(LOG_LEVELS)}, got {level_raw!r}."
        )
    level: LogLevel = level_raw  # type: ignore[assignment]

    return AppConfig(
        version=CONFIG_VERSION,
        matlab=MatlabConfig(root=matlab_root, no_figure=no_figure_raw),
        ui=UiConfig(theme=theme, editing_mode=editing_mode),
        logging=LoggingConfig(level=level),
    )


class ConfigStore:
    """Thread-safe atomic manager for `config.json` inside a Data Directory."""

    def __init__(self, location: DataLocation) -> None:
        self.location = location
        self.path = location.config_path
        self._lock = threading.Lock()

    def _read_locked(self) -> AppConfig:
        if is_unsafe_link(self.path):
            raise MatlabConfigError(
                f"Refusing unsafe symlink or junction configuration file: {self.path}"
            )
        try:
            fd = open_nofollow(self.path, os.O_RDONLY)
        except FileNotFoundError:
            raise
        except OSError as exc:
            raise MatlabConfigError(f"Failed to read configuration file {self.path}: {exc}") from exc
        with os.fdopen(fd, "rb") as source:
            raw = source.read()
        return parse_config_bytes(raw, source_path=self.path)

    def _write_locked(self, config: AppConfig) -> None:
        if is_unsafe_link(self.path):
            raise MatlabConfigError(
                f"Refusing to write unsafe symlink or junction configuration file: {self.path}"
            )
        try:
            existing_info = self.path.lstat()
        except FileNotFoundError:
            existing_info = None
        except OSError as exc:
            raise MatlabConfigError(f"Failed to inspect configuration file {self.path}: {exc}") from exc
        if existing_info is not None and not stat.S_ISREG(existing_info.st_mode):
            raise MatlabConfigError(f"Refusing non-regular configuration file: {self.path}")

        self.location.root.mkdir(parents=True, exist_ok=True)
        payload = (json.dumps(config.to_dict(), indent=2, ensure_ascii=False) + "\n").encode("utf-8")
        temp_path = self.path.with_name(
            f".{CONFIG_FILENAME}.{os.getpid()}.{secrets.token_hex(6)}.tmp"
        )
        try:
            fd = open_nofollow(temp_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except OSError as exc:
            raise MatlabConfigError(f"Failed to write configuration file {self.path}: {exc}") from exc

        try:
            with os.fdopen(fd, "wb") as handle:
                handle.write(payload)
                handle.flush()
                os.fsync(handle.fileno())
            if is_unsafe_link(self.path):
                raise MatlabConfigError(
                    f"Refusing to replace unsafe symlink or junction configuration file: {self.path}"
                )
            replace_with_retry(temp_path, self.path)
        except BaseException:
            try:
                temp_path.unlink(missing_ok=True)
            except OSError:
                pass
            raise

    def load_or_create(self) -> AppConfig:
        """Load `config.json`, or atomically create defaults if missing."""
        with self._lock:
            try:
                return self._read_locked()
            except FileNotFoundError:
                default = AppConfig()
                self._write_locked(default)
                return default

    def update_theme(self, mode: ThemeMode) -> AppConfig:
        """Atomically update `ui.theme` while preserving all other settings."""
        if mode not in THEME_MODES:
            raise MatlabConfigError(f"Unsupported theme mode: {mode!r}")
        with self._lock:
            try:
                current = self._read_locked()
            except FileNotFoundError:
                current = AppConfig()
            updated = replace(current, ui=replace(current.ui, theme=mode))
            self._write_locked(updated)
            return updated
