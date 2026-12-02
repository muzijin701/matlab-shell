"""SessionBackend seam and dynamic local MATLAB engine loader."""

from __future__ import annotations

import importlib
import io
import logging
import os
import platform
import re
import sys
import time
from pathlib import Path
from typing import Any, Protocol, TextIO

from matlab_shell.discovery import MatlabInstallation, get_platform_arch
from matlab_shell.errors import MatlabExecutionError, MatlabLoadError
from matlab_shell.session_state import (
    ENGINE_INSPECT_FN,
    ENGINE_SNAPSHOT_FN,
    SessionState,
    parse_workspace_snapshot_json,
)

logger = logging.getLogger(__name__)
_DLL_DIRECTORY_HANDLES: list[Any] = []
_MATLAB_IDENTIFIER = re.compile(r"^[A-Za-z][A-Za-z0-9_]*$")


class ExecutionHandle(Protocol):
    """Handle for an asynchronous MATLAB evaluation."""

    def done(self) -> bool: ...

    def cancel(self) -> bool: ...

    def result(self) -> Any: ...


class MatlabSession(Protocol):
    """Active MATLAB Session interface."""

    @property
    def installation(self) -> MatlabInstallation: ...

    @property
    def is_shared(self) -> bool: ...

    @property
    def session_name(self) -> str | None: ...

    def cd(self, path: str) -> str: ...

    def pwd(self) -> str: ...

    def eval(self, code: str, *, stdout: TextIO, stderr: TextIO) -> None: ...

    def eval_async(self, code: str, *, stdout: TextIO, stderr: TextIO) -> ExecutionHandle: ...

    def snapshot_async(self) -> ExecutionHandle:
        """Asynchronously capture SessionState without mutating Workspace or invoking overloaded methods."""
        ...

    def inspect_variable_async(self, name: str, *, stdout: TextIO, stderr: TextIO) -> ExecutionHandle:
        """Asynchronously display a Workspace variable in Engine scope without mutating `ans`."""
        ...

    def close(self) -> None: ...


class SessionBackend(Protocol):
    """Primary testing seam encapsulating MATLAB Engine operations."""

    def start_managed(
        self,
        installation: MatlabInstallation,
        *,
        no_figure: bool = False,
    ) -> MatlabSession: ...

    def find_shared(self, installation: MatlabInstallation) -> tuple[str, ...]: ...

    def attach_shared(
        self,
        installation: MatlabInstallation,
        name: str | None = None,
    ) -> MatlabSession: ...


class _FlushingStream(io.StringIO):
    """io.StringIO subclass that forwards MATLAB writes immediately to a TextIO target."""

    def __init__(self, target: TextIO) -> None:
        super().__init__()
        self._target = target

    def write(self, data: str) -> int:
        written = self._target.write(data)
        self._target.flush()
        return written

    def flush(self) -> None:
        self._target.flush()

    def drain_buffered(self) -> None:
        """Flush any text written directly into the base StringIO C buffer."""
        buffered = super().getvalue()
        if buffered:
            self._target.write(buffered)
            self._target.flush()
            self.seek(0)
            self.truncate(0)


class _FutureExecutionHandle:
    """Adapter around matlab.engine FutureResult."""

    def __init__(
        self,
        future: Any,
        out_stream: _FlushingStream,
        err_stream: _FlushingStream,
    ) -> None:
        self._future = future
        self._out_stream = out_stream
        self._err_stream = err_stream

    def done(self) -> bool:
        try:
            return bool(self._future.done())
        except Exception as exc:
            raise MatlabExecutionError(str(exc)) from exc

    def cancel(self) -> bool:
        try:
            return bool(self._future.cancel())
        except Exception as exc:
            raise MatlabExecutionError(str(exc)) from exc

    def result(self) -> Any:
        try:
            return self._future.result()
        except Exception as exc:
            raise MatlabExecutionError(str(exc)) from exc
        finally:
            self._out_stream.drain_buffered()
            self._err_stream.drain_buffered()


def _prepend_sys_path(path: Path) -> None:
    path_str = str(path)
    if path.is_dir() and path_str not in sys.path:
        sys.path.insert(0, path_str)


def _register_windows_dll_dirs(dirs: list[Path]) -> None:
    if platform.system() != "Windows":
        return
    current_path = os.environ.get("PATH", "")
    path_parts = current_path.split(os.pathsep) if current_path else []
    for directory in dirs:
        if not directory.is_dir():
            continue
        dir_str = str(directory)
        if dir_str not in path_parts:
            path_parts.insert(0, dir_str)
        if hasattr(os, "add_dll_directory"):
            _DLL_DIRECTORY_HANDLES.append(os.add_dll_directory(dir_str))
    os.environ["PATH"] = os.pathsep.join(path_parts)


def load_matlab_engine_module(installation: MatlabInstallation) -> Any:
    """Dynamically load `matlab.engine` from a local MATLAB installation."""
    root = installation.root
    arch = get_platform_arch()
    dist_dir = root / "extern" / "engines" / "python" / "dist"
    engine_arch_dir = dist_dir / "matlab" / "engine" / arch
    extern_bin_dir = root / "extern" / "bin" / arch
    bin_dir = root / "bin" / arch

    _prepend_sys_path(dist_dir)
    _prepend_sys_path(engine_arch_dir)
    _prepend_sys_path(extern_bin_dir)
    _register_windows_dll_dirs([bin_dir, extern_bin_dir])

    started = time.monotonic()
    try:
        module = importlib.import_module("matlab.engine")
        logger.info("Loaded matlab.engine from %s in %.3fs", root, time.monotonic() - started)
        return module
    except Exception as exc:
        py_ver = f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"
        logger.exception("Failed to load matlab.engine from %s (Python %s)", root, py_ver)
        raise MatlabLoadError(
            f"Failed to load MATLAB Python engine from {root} (Python {py_ver}): {exc}"
        ) from exc


class _WorkspaceSnapshotHandle:
    """Async handle executing `str2func` -> `who` -> `feval` immune to base var shadowing."""

    def __init__(self, session: RealMatlabSession, fn_expr: str) -> None:
        self._session = session
        self._fn_expr = fn_expr
        self._error: MatlabExecutionError | None = None
        self._result = ""
        self._finished = False
        try:
            if session._snapshot_fn is None:
                self._phase = "compile"
                self._future = session._eng.str2func(fn_expr, nargout=1, background=True)
            else:
                self._phase = "who"
                self._future = session._eng.feval("who", nargout=1, background=True)
        except Exception as exc:
            raise MatlabExecutionError(str(exc)) from exc

    def _advance(self) -> bool:
        if self._phase == "compile":
            self._session._snapshot_fn = self._future.result()
            next_future = self._session._eng.feval("who", nargout=1, background=True)
            self._future = next_future
            self._phase = "who"
            return False
        if self._phase == "who":
            names = list(self._future.result() or [])
            next_future = self._session._eng.feval(
                self._session._snapshot_fn,
                names,
                nargout=1,
                background=True,
            )
            self._future = next_future
            self._phase = "eval"
            return False
        self._result = str(self._future.result())
        self._finished = True
        return True

    def done(self) -> bool:
        if self._finished:
            return True
        try:
            if not self._future.done():
                return False
            return self._advance()
        except Exception as exc:
            self._error = MatlabExecutionError(str(exc))
            self._finished = True
            return True

    def cancel(self) -> bool:
        if self._finished:
            return False
        try:
            cancelled = bool(self._future.cancel())
            if cancelled:
                self._finished = True
            return cancelled
        except Exception as exc:
            raise MatlabExecutionError(str(exc)) from exc

    def result(self) -> SessionState:
        if self._error is not None:
            raise self._error
        if self._finished:
            return parse_workspace_snapshot_json(self._result)
        try:
            while not self._advance():
                pass
            return parse_workspace_snapshot_json(self._result)
        except MatlabExecutionError as exc:
            self._error = exc
            self._finished = True
            raise
        except Exception as exc:
            self._error = MatlabExecutionError(str(exc))
            self._finished = True
            raise self._error from exc


class _InspectVariableHandle:
    """Async handle compiling/invoking `ENGINE_INSPECT_FN` in Engine scope."""

    def __init__(
        self,
        session: RealMatlabSession,
        name: str,
        *,
        stdout: TextIO,
        stderr: TextIO,
    ) -> None:
        self._session = session
        self._name = name
        self._out_stream = _FlushingStream(stdout)
        self._err_stream = _FlushingStream(stderr)
        self._error: MatlabExecutionError | None = None
        self._finished = False
        try:
            if session._inspect_fn is None:
                self._phase = "compile"
                self._future = session._eng.str2func(ENGINE_INSPECT_FN, nargout=1, background=True)
            else:
                self._phase = "inspect"
                self._future = session._eng.feval(
                    session._inspect_fn,
                    name,
                    nargout=0,
                    background=True,
                    stdout=self._out_stream,
                    stderr=self._err_stream,
                )
        except Exception as exc:
            raise MatlabExecutionError(str(exc)) from exc

    def _advance(self) -> bool:
        if self._phase == "compile":
            self._session._inspect_fn = self._future.result()
            next_future = self._session._eng.feval(
                self._session._inspect_fn,
                self._name,
                nargout=0,
                background=True,
                stdout=self._out_stream,
                stderr=self._err_stream,
            )
            self._future = next_future
            self._phase = "inspect"
            return False
        self._future.result()
        self._finished = True
        return True

    def done(self) -> bool:
        if self._finished:
            return True
        try:
            if not self._future.done():
                return False
            return self._advance()
        except Exception as exc:
            self._error = MatlabExecutionError(str(exc))
            self._finished = True
            return True

    def cancel(self) -> bool:
        if self._finished:
            return False
        try:
            cancelled = bool(self._future.cancel())
            if cancelled:
                self._finished = True
            return cancelled
        except Exception as exc:
            raise MatlabExecutionError(str(exc)) from exc

    def result(self) -> None:
        try:
            if self._error is not None:
                raise self._error
            if self._finished:
                return None
            while not self._advance():
                pass
            return None
        except MatlabExecutionError as exc:
            self._error = exc
            self._finished = True
            raise
        except Exception as exc:
            self._error = MatlabExecutionError(str(exc))
            self._finished = True
            raise self._error from exc
        finally:
            self._out_stream.drain_buffered()
            self._err_stream.drain_buffered()


class RealMatlabSession:
    """Live MATLAB Session backed by a `matlab.engine.MatlabEngine` instance."""

    def __init__(
        self,
        engine: Any,
        *,
        installation: MatlabInstallation,
        is_shared: bool,
        session_name: str | None = None,
    ) -> None:
        self._eng = engine
        self._installation = installation
        self._is_shared = is_shared
        self._session_name = session_name
        self._closed = False
        self._snapshot_fn: Any = None
        self._inspect_fn: Any = None

    @property
    def installation(self) -> MatlabInstallation:
        return self._installation

    @property
    def is_shared(self) -> bool:
        return self._is_shared

    @property
    def session_name(self) -> str | None:
        return self._session_name

    def cd(self, path: str) -> str:
        try:
            return str(self._eng.cd(str(path), nargout=1))
        except Exception as exc:
            raise MatlabExecutionError(str(exc)) from exc

    def pwd(self) -> str:
        try:
            return str(self._eng.pwd(nargout=1))
        except Exception as exc:
            raise MatlabExecutionError(str(exc)) from exc

    def who(self) -> list[str]:
        """List base Workspace variable names without relying on base scope lookup."""
        try:
            return [str(name) for name in (self._eng.feval("who", nargout=1) or [])]
        except Exception as exc:
            raise MatlabExecutionError(str(exc)) from exc

    def snapshot_async(self) -> ExecutionHandle:
        """Asynchronously capture CWD and Workspace SessionState via Engine scope handles."""
        return _WorkspaceSnapshotHandle(self, ENGINE_SNAPSHOT_FN)

    def inspect_variable_async(self, name: str, *, stdout: TextIO, stderr: TextIO) -> ExecutionHandle:
        """Asynchronously display a base Workspace variable via Engine scope closure capture."""
        if not _MATLAB_IDENTIFIER.match(name):
            raise MatlabExecutionError(f"Invalid variable name: {name}")
        return _InspectVariableHandle(self, name, stdout=stdout, stderr=stderr)

    def eval(self, code: str, *, stdout: TextIO, stderr: TextIO) -> None:
        out_w = _FlushingStream(stdout)
        err_w = _FlushingStream(stderr)
        try:
            self._eng.eval(code, nargout=0, stdout=out_w, stderr=err_w)
        except Exception as exc:
            raise MatlabExecutionError(str(exc)) from exc
        finally:
            out_w.drain_buffered()
            err_w.drain_buffered()

    def eval_async(self, code: str, *, stdout: TextIO, stderr: TextIO) -> ExecutionHandle:
        out_w = _FlushingStream(stdout)
        err_w = _FlushingStream(stderr)
        try:
            future = self._eng.eval(code, nargout=0, background=True, stdout=out_w, stderr=err_w)
            return _FutureExecutionHandle(future, out_w, err_w)
        except Exception as exc:
            raise MatlabExecutionError(str(exc)) from exc

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        logger.info("Closing %s session", "shared" if self._is_shared else "managed")
        try:
            if self._is_shared:
                self._eng.exit()
            else:
                self._eng.quit()
        except Exception as exc:
            logger.warning("Failed to close MATLAB session cleanly: %s", exc)


class RealSessionBackend:
    """Production SessionBackend using dynamically loaded `matlab.engine`."""

    def start_managed(
        self,
        installation: MatlabInstallation,
        *,
        no_figure: bool = False,
    ) -> MatlabSession:
        engine_mod = load_matlab_engine_module(installation)
        option = "-nodesktop -noFigureWindows" if no_figure else "-nodesktop"
        started = time.monotonic()
        try:
            eng = engine_mod.start_matlab(option)
        except Exception as exc:
            logger.exception("Failed to start managed MATLAB session from %s", installation.root)
            raise MatlabLoadError(f"Failed to start MATLAB session from {installation.root}: {exc}") from exc
        logger.info("Started managed MATLAB session in %.3fs (no_figure=%s)", time.monotonic() - started, no_figure)
        return RealMatlabSession(
            eng,
            installation=installation,
            is_shared=False,
            session_name=None,
        )

    def find_shared(self, installation: MatlabInstallation) -> tuple[str, ...]:
        engine_mod = load_matlab_engine_module(installation)
        sessions = tuple(engine_mod.find_matlab())
        logger.debug("Found %d shared MATLAB session(s)", len(sessions))
        return sessions

    def attach_shared(
        self,
        installation: MatlabInstallation,
        name: str | None = None,
    ) -> MatlabSession:
        engine_mod = load_matlab_engine_module(installation)
        started = time.monotonic()
        try:
            eng = engine_mod.connect_matlab() if name is None else engine_mod.connect_matlab(name)
        except Exception as exc:
            logger.exception("Failed to attach to shared MATLAB session")
            raise MatlabLoadError(f"Failed to attach to shared MATLAB session: {exc}") from exc
        logger.info("Attached to shared MATLAB session (%s) in %.3fs", name or "default", time.monotonic() - started)
        return RealMatlabSession(
            eng,
            installation=installation,
            is_shared=True,
            session_name=name,
        )
