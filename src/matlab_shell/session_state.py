"""Read a Session's working directory and Workspace from a single MATLAB call."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from matlab_shell.errors import MatlabExecutionError

if TYPE_CHECKING:
    from matlab_shell.backend import MatlabSession

# The anonymous functions keep helper variables out of the base Workspace. Only
# small, built-in values are read, and numeric previews are formatted in MATLAB
# so complex numbers and NaN survive JSON encoding.
WORKSPACE_QUERY = r"""
builtin('fprintf', '%s\n', builtin('jsonencode', builtin('feval', @(items) {builtin('feval', 'pwd'), items, ...
    builtin('arrayfun', @(item) {item.name, builtin('feval', builtin('str2func', 'mat2str'), builtin('evalin', 'base', item.name), 17)}, ...
        items(builtin('arrayfun', @(item) ~item.sparse && builtin('numel', item.size) == 2 && builtin('prod', item.size) <= 6 && ...
            builtin('any', builtin('strcmp', item.class, {'double','single','logical','int8','int16','int32','int64', ...
                'uint8','uint16','uint32','uint64'})), items)), 'UniformOutput', false), ...
    builtin('arrayfun', @(item) {item.name, builtin('evalin', 'base', item.name)}, ...
        items(builtin('arrayfun', @(item) builtin('numel', item.size) == 2 && item.size(1) == 1 && ...
            ((builtin('strcmp', item.class, 'char') && item.size(2) <= 48) || ...
             (builtin('strcmp', item.class, 'string') && item.size(2) == 1 && item.bytes <= 256)), items)), ...
        'UniformOutput', false)}, builtin('whos'))));
""".strip()

# Evaluated in Engine scope via str2func + feval(who) using closure capture so vanished
# function-named variables never evaluate functions, and whos('v') + ErrorHandler
# ignore base shadowing (e.g. builtin=1) and user-overloaded size/class methods.
ENGINE_SNAPSHOT_FN = (
    "@(names) feval(@(w) feval(@(present) jsonencode({"
    "pwd, "
    "cellfun(@(n) feval(@(v) feval(@(info) struct('name', n, 'class', info.class, 'size', info.size, 'sparse', info.sparse, 'bytes', info.bytes), whos('v')), w.(n)), "
    "present, 'UniformOutput', false, 'ErrorHandler', @(err, varargin) []), "
    "cellfun(@(n) {n, mat2str(w.(n), 17)}, "
    "present(cellfun(@(n) feval(@(v) feval(@(info) ~info.sparse && numel(info.size) == 2 && prod(info.size) <= 6 && "
    "any(strcmp(info.class, {'double','single','logical','int8','int16','int32','int64','uint8','uint16','uint32','uint64'})), whos('v')), w.(n)), "
    "present, 'ErrorHandler', @(err, varargin) false)), "
    "'UniformOutput', false, 'ErrorHandler', @(err, varargin) []), "
    "cellfun(@(n) {n, w.(n)}, "
    "present(cellfun(@(n) feval(@(v) feval(@(info) numel(info.size) == 2 && info.size(1) == 1 && "
    "((strcmp(info.class, 'char') && info.size(2) <= 48) || (strcmp(info.class, 'string') && info.size(2) == 1 && info.bytes <= 256)), whos('v')), w.(n)), "
    "present, 'ErrorHandler', @(err, varargin) false)), "
    "'UniformOutput', false, 'ErrorHandler', @(err, varargin) [])"
    "}), names(cellfun(@(n) isfield(w, n), names))), "
    "feval(@(info) info.workspace{1}, functions(evalin('base', ['@() {' strjoin(names, ',') '}']))))"
)

# Evaluated in Engine scope with nargout=0 so inspecting a variable avoids base shadowing
# (e.g. builtin=1 or disp=2), leaves `ans` untouched, and never invokes functions if vanished.
ENGINE_INSPECT_FN = (
    "@(n) feval(@(w) feval(@(fn) fn(), "
    "feval(@(c, ok) c{2 - ok}, "
    "{@() disp(w.(n)), @() fprintf(2, 'Variable ''%s'' is not in the Workspace.\\n', n)}, "
    "isfield(w, n))), "
    "feval(@(info) info.workspace{1}, functions(evalin('base', ['@() ' n]))))"
)


@dataclass(frozen=True)
class WorkspaceVariable:
    name: str
    kind: str
    shape: tuple[int, ...]
    preview: str = ""


@dataclass(frozen=True)
class SessionState:
    cwd: Path
    variables: tuple[WorkspaceVariable, ...] = ()


def _preview_pairs(raw: object) -> list[tuple[str, object]]:
    if not isinstance(raw, list) or not raw:
        return []
    if len(raw) == 2 and isinstance(raw[0], str):
        return [(raw[0], raw[1])]
    pairs: list[tuple[str, object]] = []
    for entry in raw:
        if isinstance(entry, list) and len(entry) == 2 and isinstance(entry[0], str):
            pairs.append((entry[0], entry[1]))
    return pairs


def parse_workspace_snapshot_json(raw_json: str) -> SessionState:
    """Decode MATLAB workspace snapshot JSON, skipping vanished vars and degraded previews."""
    try:
        cwd, items, numbers, strings = json.loads(raw_json)
        if not isinstance(cwd, str) or not cwd:
            raise ValueError("Missing MATLAB working directory")
        if isinstance(items, dict):
            items = [items]
        if not isinstance(items, list):
            raise ValueError("Invalid workspace items")
        previews: dict[str, str] = {
            name: str(value) for name, value in _preview_pairs(numbers)
        }
        previews.update(
            (name, repr(value) if value is not None else "<missing>")
            for name, value in _preview_pairs(strings)
        )
        return SessionState(
            Path(cwd),
            tuple(
                WorkspaceVariable(
                    item["name"], item["class"], tuple(item["size"]),
                    previews.get(item["name"], ""),
                )
                for item in items
                if isinstance(item, dict)
            ),
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise MatlabExecutionError("Invalid MATLAB Workspace snapshot") from exc


class StateRequest:
    """A single outstanding Workspace snapshot read via MatlabSession.snapshot_async."""

    def __init__(self, session: MatlabSession) -> None:
        self.handle = session.snapshot_async()

    def result(self) -> SessionState:
        state = self.handle.result()
        if not isinstance(state, SessionState):
            raise MatlabExecutionError("Invalid MATLAB Workspace snapshot")
        return state
