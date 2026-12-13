"""Versioned JSON configuration store (`config.json`) for matlab-shell."""

from __future__ import annotations

import json
import os
import secrets
import stat
import threading
import time
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Literal

from matlab_shell.errors import MatlabConfigError
from matlab_shell.paths import (
    CONFIG_FILENAME,
    REPLACE_ATTEMPTS,
    REPLACE_RETRY_SECONDS,
    DataLocation,
    ensure_private_dir,
    is_unsafe_link,
    open_nofollow,
    replace_with_retry,
)
from matlab_shell.tui_theme import APPEARANCE_MODES, AppearanceMode

CONFIG_VERSION: Literal[2] = 2
LEGACY_CONFIG_VERSION = 1
EditingMode = Literal["emacs", "vi"]
LogLevel = Literal["debug", "info", "warning", "error"]
EDITING_MODES: tuple[EditingMode, ...] = ("emacs", "vi")
LOG_LEVELS: tuple[LogLevel, ...] = ("debug", "info", "warning", "error")

_TOP_LEVEL_KEYS = frozenset({"version", "matlab", "ui", "logging"})
_MATLAB_KEYS = frozenset({"root", "no_figure"})
_UI_V1_KEYS = frozenset({"theme", "editing_mode"})
_UI_V2_KEYS = frozenset({"appearance", "editing_mode"})
_LOGGING_KEYS = frozenset({"level"})

_RECOVERY_HINT = (
    "Fix the file and retry, or rename it as a backup and restart to generate a default configuration."
)


@dataclass(frozen=True)
class MatlabConfig:
    """MATLAB discovery and session launch defaults."""

    root: str = ""
    no_figure: bool = False


@dataclass(frozen=True)
class UiConfig:
    """Terminal UI appearance mode and Command Input key-mode defaults."""

    appearance: AppearanceMode = "system"
    editing_mode: EditingMode = "emacs"


@dataclass(frozen=True)
class LoggingConfig:
    """File logging configuration."""

    level: LogLevel = "info"


@dataclass(frozen=True)
class AppConfig:
    """Resolved versioned user configuration stored in `config.json`."""

    version: Literal[2] = CONFIG_VERSION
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
                "appearance": self.ui.appearance,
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
            f"Invalid configuration section '{name}' in {source_path}: expected JSON object. "
            f"{_RECOVERY_HINT}"
        )
    unknown = sorted(set(section.keys()) - allowed_keys)
    if unknown:
        raise MatlabConfigError(
            f"Unknown configuration key(s) under '{name}' in {source_path}: {', '.join(unknown)}. "
            f"Allowed keys: {', '.join(sorted(allowed_keys))}. {_RECOVERY_HINT}"
        )
    return section


def _parse_matlab_section(parsed: dict[str, Any], source_path: Path) -> MatlabConfig:
    matlab_sec = _expect_section(parsed, "matlab", _MATLAB_KEYS, source_path)
    root_raw = matlab_sec.get("root", "")
    if not isinstance(root_raw, str) or "\r" in root_raw or "\n" in root_raw:
        raise MatlabConfigError(
            f"Invalid 'matlab.root' in {source_path}: expected a single-line string. "
            f"{_RECOVERY_HINT}"
        )
    matlab_root = root_raw.strip()

    no_figure_raw = matlab_sec.get("no_figure", False)
    if not isinstance(no_figure_raw, bool):
        raise MatlabConfigError(
            f"Invalid 'matlab.no_figure' in {source_path}: expected a boolean. {_RECOVERY_HINT}"
        )
    return MatlabConfig(root=matlab_root, no_figure=no_figure_raw)


def _parse_logging_section(parsed: dict[str, Any], source_path: Path) -> LoggingConfig:
    logging_sec = _expect_section(parsed, "logging", _LOGGING_KEYS, source_path)
    level_raw = logging_sec.get("level", "info")
    if not isinstance(level_raw, str) or level_raw not in LOG_LEVELS:
        raise MatlabConfigError(
            f"Invalid 'logging.level' in {source_path}: expected one of {', '.join(LOG_LEVELS)}, "
            f"got {level_raw!r}. {_RECOVERY_HINT}"
        )
    level: LogLevel = level_raw  # type: ignore[assignment]
    return LoggingConfig(level=level)


def _parse_editing_mode(ui_sec: dict[str, Any], source_path: Path) -> EditingMode:
    editing_raw = ui_sec.get("editing_mode", "emacs")
    if not isinstance(editing_raw, str) or editing_raw not in EDITING_MODES:
        raise MatlabConfigError(
            f"Invalid 'ui.editing_mode' in {source_path}: expected 'emacs' or 'vi', "
            f"got {editing_raw!r}. {_RECOVERY_HINT}"
        )
    return editing_raw  # type: ignore[return-value]


def _validate_top_level_keys(parsed: dict[str, Any], source_path: Path) -> None:
    unknown_top = sorted(set(parsed.keys()) - _TOP_LEVEL_KEYS)
    if unknown_top:
        raise MatlabConfigError(
            f"Unknown configuration key(s) in {source_path}: {', '.join(unknown_top)}. "
            f"Allowed keys: {', '.join(sorted(_TOP_LEVEL_KEYS))}. {_RECOVERY_HINT}"
        )


def _parse_v2_dict(parsed: dict[str, Any], source_path: Path) -> AppConfig:
    _validate_top_level_keys(parsed, source_path)
    matlab_cfg = _parse_matlab_section(parsed, source_path)
    ui_sec = _expect_section(parsed, "ui", _UI_V2_KEYS, source_path)
    appearance_raw = ui_sec.get("appearance", "system")
    if not isinstance(appearance_raw, str) or appearance_raw not in APPEARANCE_MODES:
        raise MatlabConfigError(
            f"Invalid 'ui.appearance' in {source_path}: expected 'system', 'light', or 'dark', "
            f"got {appearance_raw!r}. {_RECOVERY_HINT}"
        )
    appearance: AppearanceMode = appearance_raw  # type: ignore[assignment]
    editing_mode = _parse_editing_mode(ui_sec, source_path)
    logging_cfg = _parse_logging_section(parsed, source_path)
    return AppConfig(
        version=CONFIG_VERSION,
        matlab=matlab_cfg,
        ui=UiConfig(appearance=appearance, editing_mode=editing_mode),
        logging=logging_cfg,
    )


def _upgrade_v1_dict(parsed: dict[str, Any], source_path: Path) -> AppConfig:
    _validate_top_level_keys(parsed, source_path)
    matlab_cfg = _parse_matlab_section(parsed, source_path)
    ui_sec = _expect_section(parsed, "ui", _UI_V1_KEYS, source_path)
    theme_raw = ui_sec.get("theme", "system")
    if not isinstance(theme_raw, str) or theme_raw not in APPEARANCE_MODES:
        raise MatlabConfigError(
            f"Invalid legacy 'ui.theme' in {source_path}: expected 'system', 'light', or 'dark', "
            f"got {theme_raw!r}. {_RECOVERY_HINT}"
        )
    editing_mode = _parse_editing_mode(ui_sec, source_path)
    logging_cfg = _parse_logging_section(parsed, source_path)

    upgraded_dict: dict[str, Any] = {
        "version": CONFIG_VERSION,
        "matlab": {
            "root": matlab_cfg.root,
            "no_figure": matlab_cfg.no_figure,
        },
        "ui": {
            "appearance": theme_raw,
            "editing_mode": editing_mode,
        },
        "logging": {
            "level": logging_cfg.level,
        },
    }
    return _parse_v2_dict(upgraded_dict, source_path)


def parse_config_bytes_with_status(raw: bytes, *, source_path: Path) -> tuple[AppConfig, bool]:
    """Strictly parse `config.json` bytes, returning `(config, upgraded_from_v1)`."""
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise MatlabConfigError(
            f"Invalid UTF-8 in configuration file {source_path}: {exc}. {_RECOVERY_HINT}"
        ) from exc

    try:
        parsed = json.loads(text, object_pairs_hook=_reject_duplicate_keys)
    except MatlabConfigError as exc:
        raise MatlabConfigError(
            f"Invalid configuration file {source_path}: {exc} {_RECOVERY_HINT}"
        ) from exc
    except json.JSONDecodeError as exc:
        raise MatlabConfigError(
            f"Invalid JSON in configuration file {source_path} "
            f"(line {exc.lineno}, column {exc.colno}): {exc.msg}. {_RECOVERY_HINT}"
        ) from exc

    if not isinstance(parsed, dict):
        raise MatlabConfigError(
            f"Invalid configuration file {source_path}: expected JSON object at root. "
            f"{_RECOVERY_HINT}"
        )

    if "version" not in parsed:
        raise MatlabConfigError(
            f"Missing required 'version' key in {source_path}: expected integer {CONFIG_VERSION}. "
            f"{_RECOVERY_HINT}"
        )

    version_raw = parsed["version"]
    if isinstance(version_raw, bool) or not isinstance(version_raw, int):
        raise MatlabConfigError(
            f"Invalid 'version' in {source_path}: expected integer {CONFIG_VERSION}, "
            f"got {version_raw!r}. {_RECOVERY_HINT}"
        )

    if version_raw > CONFIG_VERSION:
        raise MatlabConfigError(
            f"Configuration file {source_path} uses schema version {version_raw}, "
            f"which requires a newer release of matlab-shell (this release supports up to version {CONFIG_VERSION}). "
            "The existing file was left untouched."
        )

    if version_raw == LEGACY_CONFIG_VERSION:
        return _upgrade_v1_dict(parsed, source_path), True

    if version_raw == CONFIG_VERSION:
        return _parse_v2_dict(parsed, source_path), False

    raise MatlabConfigError(
        f"Unsupported 'version' in {source_path}: expected {LEGACY_CONFIG_VERSION} or {CONFIG_VERSION}, "
        f"got {version_raw!r}. {_RECOVERY_HINT}"
    )


def parse_config_bytes(raw: bytes, *, source_path: Path) -> AppConfig:
    """Strictly parse and validate raw UTF-8 `config.json` bytes (upgrading v1 in memory)."""
    config, _ = parse_config_bytes_with_status(raw, source_path=source_path)
    return config


class ConfigStore:
    """Thread-safe atomic manager for `config.json` inside a Data Directory."""

    def __init__(self, location: DataLocation) -> None:
        self.location = location
        self.path = location.config_path
        self._lock = threading.Lock()

    def _read_raw_locked(self) -> bytes:
        for attempt in range(REPLACE_ATTEMPTS):
            if is_unsafe_link(self.path):
                raise MatlabConfigError(
                    f"Refusing unsafe symlink or junction configuration file: {self.path}"
                )
            try:
                fd = open_nofollow(self.path, os.O_RDONLY)
            except FileNotFoundError:
                raise
            except PermissionError as exc:
                if attempt + 1 < REPLACE_ATTEMPTS:
                    time.sleep(REPLACE_RETRY_SECONDS * (attempt + 1))
                    continue
                raise MatlabConfigError(
                    f"Failed to read configuration file {self.path}: {exc}"
                ) from exc
            except OSError as exc:
                raise MatlabConfigError(
                    f"Failed to read configuration file {self.path}: {exc}"
                ) from exc
            with os.fdopen(fd, "rb") as source:
                return source.read()
        raise MatlabConfigError(f"Failed to read configuration file {self.path}.")

    def _read_with_status_locked(self) -> tuple[AppConfig, bool]:
        raw = self._read_raw_locked()
        return parse_config_bytes_with_status(raw, source_path=self.path)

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
            raise MatlabConfigError(
                f"Failed to inspect configuration file {self.path}: {exc}"
            ) from exc
        if existing_info is not None and not stat.S_ISREG(existing_info.st_mode):
            raise MatlabConfigError(f"Refusing non-regular configuration file: {self.path}")

        try:
            ensure_private_dir(self.location.root)
        except OSError as exc:
            raise MatlabConfigError(
                f"Failed to prepare Data Directory '{self.location.root}': {exc}"
            ) from exc

        payload = (json.dumps(config.to_dict(), indent=2, ensure_ascii=False) + "\n").encode("utf-8")
        temp_path = self.path.with_name(
            f".{CONFIG_FILENAME}.{os.getpid()}.{secrets.token_hex(6)}.tmp"
        )
        try:
            fd = open_nofollow(temp_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except OSError as exc:
            raise MatlabConfigError(
                f"Failed to write configuration file {self.path}: {exc}"
            ) from exc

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
        """Load `config.json`, upgrade v1 in place to v2, or atomically create defaults if missing."""
        with self._lock:
            try:
                config, upgraded = self._read_with_status_locked()
            except FileNotFoundError:
                default = AppConfig()
                self._write_locked(default)
                return default
            if upgraded:
                self._write_locked(config)
            return config

    def update_appearance(self, mode: AppearanceMode) -> AppConfig:
        """Atomically update `ui.appearance` while preserving all other settings."""
        if mode not in APPEARANCE_MODES:
            raise MatlabConfigError(f"Unsupported appearance mode: {mode!r}")
        with self._lock:
            try:
                current, _ = self._read_with_status_locked()
            except FileNotFoundError:
                current = AppConfig()
            updated = replace(current, ui=replace(current.ui, appearance=mode))
            self._write_locked(updated)
            return updated
