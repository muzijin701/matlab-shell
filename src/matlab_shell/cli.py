"""Command-line launch entrypoint for the TUI-only matlab-shell / msh application."""

from __future__ import annotations

import argparse
import logging
import os
import sys
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any, TextIO

from matlab_shell import __version__
from matlab_shell.backend import RealSessionBackend, SessionBackend
from matlab_shell.config import AppConfig, ConfigStore
from matlab_shell.discovery import discover_matlab
from matlab_shell.errors import MatlabShellError
from matlab_shell.logs import (
    SafeRotatingFileHandler,
    close_logging,
    configure_logging,
    resolve_log_level,
)
from matlab_shell.paths import DataLocation, resolve_data_dir

logger = logging.getLogger(__name__)


def build_parser() -> argparse.ArgumentParser:
    """Construct the TUI launch argument parser."""
    parser = argparse.ArgumentParser(
        prog="matlab-shell",
        description="Interactive terminal MATLAB workspace (TUI)",
    )
    parser.add_argument(
        "--attach",
        nargs="?",
        const="",
        default=None,
        metavar="NAME",
        help="Attach to an existing Shared Session (optionally by name)",
    )
    parser.add_argument(
        "--cd",
        action="store_true",
        dest="sync_cd",
        help="Sync MATLAB working directory to terminal CWD when attaching to a Shared Session",
    )
    parser.add_argument(
        "--matlab-root",
        dest="matlab_root",
        help="Explicit path to local MATLAB installation root",
    )
    parser.add_argument(
        "--figure",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="Enable (--figure) or disable (--no-figure) native MATLAB Figure windows",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    return parser


def _default_run_tui(
    *,
    backend: SessionBackend,
    installation: Any,
    cwd: Path,
    data_location: DataLocation,
    config_store: ConfigStore,
    config: AppConfig,
    no_figure: bool,
    attach_name: str | None,
    sync_cwd_on_attach: bool,
) -> int:
    from matlab_shell.tui import run_tui

    return run_tui(
        backend=backend,
        installation=installation,
        cwd=cwd,
        data_location=data_location,
        config_store=config_store,
        config=config,
        no_figure=no_figure,
        attach_name=attach_name,
        sync_cwd_on_attach=sync_cwd_on_attach,
    )


def run_cli(
    argv: Sequence[str] | None = None,
    *,
    backend: SessionBackend | None = None,
    env: Mapping[str, str] | None = None,
    cwd: Path | None = None,
    stdout: TextIO | None = None,
    stderr: TextIO | None = None,
    which: Callable[[str], str | None] | None = None,
    default_candidates: Sequence[Path] | None = None,
    registry_candidates: Sequence[Path] | None = None,
    data_location: DataLocation | None = None,
    is_tty: Callable[[], bool] | None = None,
    tui_runner: Callable[..., int] | None = None,
) -> int:
    """Parse launch options, initialize Data Directory/config/logging, and start the TUI."""
    out = sys.stdout if stdout is None else stdout
    err = sys.stderr if stderr is None else stderr
    working_dir = Path.cwd() if cwd is None else cwd
    env_map = os.environ if env is None else env

    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)

    tty_check = (lambda: sys.stdin.isatty() and out.isatty()) if is_tty is None else is_tty
    if not tty_check():
        err.write(
            "Error: matlab-shell requires an interactive terminal (TTY). "
            "For non-interactive scripts or pipelines, use MATLAB's built-in `matlab -batch`.\n"
        )
        err.flush()
        return 1

    log_handler: SafeRotatingFileHandler | None = None
    location: DataLocation | None = None
    try:
        location = resolve_data_dir() if data_location is None else data_location
        config_store = ConfigStore(location)
        config = config_store.load_or_create()

        log_level, level_warning = resolve_log_level(config.logging.level, env=env_map)
        log_handler = configure_logging(location.app_log_path, level=log_level)
        logger.info(
            "Starting matlab-shell %s (data_dir=%s, source=%s, level=%s)",
            __version__,
            location.root,
            location.source,
            logging.getLevelName(log_level).lower(),
        )
        if level_warning is not None:
            logger.warning("%s", level_warning)

        installation = discover_matlab(
            cli_root=args.matlab_root,
            env=env_map,
            config_root=config.effective_matlab_root,
            which=which,
            default_candidates=default_candidates,
            registry_candidates=registry_candidates,
        )
        effective_no_figure = config.matlab.no_figure if args.figure is None else (not args.figure)
        active_backend = RealSessionBackend() if backend is None else backend
        runner = _default_run_tui if tui_runner is None else tui_runner

        exit_code = runner(
            backend=active_backend,
            installation=installation,
            cwd=working_dir,
            data_location=location,
            config_store=config_store,
            config=config,
            no_figure=effective_no_figure,
            attach_name=args.attach,
            sync_cwd_on_attach=args.sync_cd,
        )
        logger.info("matlab-shell exiting with code %d", exit_code)
        return exit_code
    except MatlabShellError as exc:
        if log_handler is not None:
            logger.error("Startup/session error: %s", exc)
        err.write(f"Error: {exc}\n")
        err.flush()
        return 1
    except Exception as exc:
        if log_handler is not None:
            logger.exception("Unhandled error in matlab-shell")
            err.write(f"Error: {exc} (see log: {location.app_log_path if location else 'logs/app.log'})\n")
        else:
            err.write(f"Error: {exc}\n")
        err.flush()
        return 1
    finally:
        close_logging(log_handler)


def main() -> None:
    """Console script entry point for `matlab-shell` and `msh`."""
    sys.exit(run_cli())
