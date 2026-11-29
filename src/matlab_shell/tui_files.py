"""Local directory navigation and plain-text file I/O for the terminal panels."""

from __future__ import annotations

import codecs
import locale
import os
import re
import shutil
import stat
import tempfile
from collections import deque
from collections.abc import Sequence
from dataclasses import dataclass, replace
from difflib import SequenceMatcher
from functools import cached_property
from pathlib import Path

MAX_EDITOR_FILE_BYTES = 2 * 1024 * 1024
_LINE_ENDING = re.compile(r"\r\n|\r|\n")
_BINARY_CONTROL = re.compile(r"[\x00-\x08\x0e-\x1f\x7f]")


@dataclass(frozen=True)
class FileEntry:
    path: Path
    depth: int
    directory: bool
    parent: bool = False


@dataclass(frozen=True)
class TextDocumentData:
    """Loaded plain-text file content along with its detected encoding and line ending."""

    path: Path
    text: str
    encoding: str
    bom: bytes
    line_endings: tuple[str, ...]

    @cached_property
    def newline_label(self) -> str:
        if len(set(self.line_endings)) > 1:
            return "Mixed"
        ending = self.line_endings[0] if self.line_endings else os.linesep
        return {"\r\n": "CRLF", "\r": "CR", "\n": "LF"}[ending]


class FileTree:
    def __init__(self, cwd: Path) -> None:
        self.cwd = cwd
        self.expanded: set[Path] = set()
        self.entries: list[FileEntry] = []
        self.selected = 0
        self.error: str | None = None
        self.refresh(cwd)

    def refresh(self, cwd: Path) -> None:
        previous = self.current
        if cwd != self.cwd:
            self.cwd = cwd
            self.expanded.clear()
            previous = None

        entries: list[FileEntry] = []
        if cwd.parent != cwd:
            entries.append(FileEntry(cwd.parent, 0, directory=True, parent=True))
        self.error = None

        def add_children(directory: Path, depth: int) -> None:
            try:
                with os.scandir(directory) as children:
                    siblings = [FileEntry(Path(child.path), depth, child.is_dir()) for child in children]
            except OSError as exc:
                self.error = str(exc)
                return
            for entry in sorted(siblings, key=lambda item: (not item.directory, item.path.name.casefold())):
                entries.append(entry)
                if entry.path in self.expanded and entry.directory:
                    add_children(entry.path, depth + 1)

        add_children(cwd, 0)
        self.entries = entries
        self.selected = entries.index(previous) if previous in entries else 0

    @property
    def current(self) -> FileEntry | None:
        return self.entries[self.selected] if self.entries else None

    def select(self, entry: FileEntry) -> bool:
        if entry not in self.entries:
            return False
        self.selected = self.entries.index(entry)
        return True

    def toggle(self, entry: FileEntry) -> None:
        if entry.directory and not entry.parent and self.select(entry):
            if entry.path in self.expanded:
                self.expanded = {
                    path for path in self.expanded if path != entry.path and entry.path not in path.parents
                }
            else:
                self.expanded.add(entry.path)
            self.refresh(self.cwd)


def read_text_file(
    path: Path,
    *,
    max_bytes: int = MAX_EDITOR_FILE_BYTES,
) -> TextDocumentData:
    """Read an existing plain-text file, rejecting missing, binary, or oversized files."""
    if not path.exists():
        raise FileNotFoundError(f"File not found: {path}")
    if not path.is_file():
        raise ValueError(f"Expected a file, got directory or special path: {path}")

    with path.open("rb") as file:
        data = file.read(max_bytes + 1)
    if len(data) > max_bytes:
        limit_mb = max_bytes // (1024 * 1024)
        raise ValueError(f"File is too large (limit is {limit_mb} MB): {path}")

    bom = b""
    encoding = "utf-8"
    for marker, codec in (
        (codecs.BOM_UTF8, "utf-8"),
        (codecs.BOM_UTF16_LE, "utf-16-le"),
        (codecs.BOM_UTF16_BE, "utf-16-be"),
    ):
        if data.startswith(marker):
            bom, encoding = marker, codec
            break
    if not bom and b"\x00" in data:
        even, odd = data[::2].count(0), data[1::2].count(0)
        # A consistent zero-byte lane is characteristic of UTF-16 source text.
        if len(data) % 2 or max(even, odd) < max(1, len(data) // 8, 3 * min(even, odd) + 1):
            raise ValueError(f"Binary file cannot be opened in Editor: {path}")
        encoding = "utf-16-le" if odd > even else "utf-16-be"
    try:
        decoded = data[len(bom):].decode(encoding)
    except UnicodeDecodeError as exc:
        if bom or encoding != "utf-8":
            raise ValueError(f"File is not valid {encoding} text: {path}") from exc
        encoding = locale.getpreferredencoding(False)
        try:
            decoded = data.decode(encoding)
        except UnicodeDecodeError as locale_error:
            raise ValueError(f"File is not valid text (unsupported encoding): {path}") from locale_error
    if _BINARY_CONTROL.search(decoded):
        raise ValueError(f"Binary file cannot be opened in Editor: {path}")

    return TextDocumentData(
        path, _LINE_ENDING.sub("\n", decoded), encoding, bom, tuple(_LINE_ENDING.findall(decoded))
    )


def _updated_line_endings(doc: TextDocumentData, lines: list[str]) -> tuple[str, ...]:
    styles = set(doc.line_endings)
    if len(styles) <= 1:
        return (next(iter(styles), os.linesep),) * (len(lines) - 1)

    old_lines = doc.text.split("\n")
    endings = [""] * (len(lines) - 1)
    # Preserve the edges even when the file repeats a line many times.
    prefix = 0
    shared_length = min(len(old_lines), len(lines))
    while prefix < shared_length and old_lines[prefix] == lines[prefix]:
        prefix += 1
    kept = min(prefix, len(doc.line_endings), len(endings))
    endings[:kept] = doc.line_endings[:kept]
    old_stop, new_stop = len(old_lines), len(lines)
    while min(old_stop, new_stop) > prefix and old_lines[old_stop - 1] == lines[new_stop - 1]:
        old_stop -= 1
        new_stop -= 1
    if old_stop < len(old_lines):
        endings[new_stop:] = doc.line_endings[old_stop:]
    deleted_endings: dict[str, deque[str]] = {}
    inserted_indices: list[int] = []
    for operation, old_start, old_end, new_start, new_end in SequenceMatcher(
        None, old_lines[prefix:old_stop], lines[prefix:new_stop], autojunk=False
    ).get_opcodes():
        if operation in {"equal", "replace"}:
            common = min(old_end - old_start, new_end - new_start)
            count = min(
                common,
                len(doc.line_endings) - prefix - old_start,
                len(endings) - prefix - new_start,
            )
            if count > 0:
                new_index, old_index = prefix + new_start, prefix + old_start
                endings[new_index:new_index + count] = doc.line_endings[old_index:old_index + count]
            if operation == "replace":
                for offset in range(common, old_end - old_start):
                    old_index = prefix + old_start + offset
                    if old_index < len(doc.line_endings):
                        deleted_endings.setdefault(old_lines[old_index], deque()).append(
                            doc.line_endings[old_index]
                        )
                for offset in range(common, new_end - new_start):
                    new_index = prefix + new_start + offset
                    if new_index < len(endings):
                        inserted_indices.append(new_index)
        elif operation == "delete":
            for old_index in range(prefix + old_start, prefix + old_end):
                if old_index < len(doc.line_endings):
                    deleted_endings.setdefault(old_lines[old_index], deque()).append(
                        doc.line_endings[old_index]
                    )
        elif operation == "insert":
            for new_index in range(prefix + new_start, prefix + new_end):
                if new_index < len(endings):
                    inserted_indices.append(new_index)

    for new_index in inserted_indices:
        candidates = deleted_endings.get(lines[new_index])
        if candidates:
            endings[new_index] = candidates.popleft()

    # For runs of inserted lines, use the closest retained separator.
    start = 0
    while start < len(endings):
        if endings[start]:
            start += 1
            continue
        end = start + 1
        while end < len(endings) and not endings[end]:
            end += 1
        before = endings[start - 1] if start else ""
        after = endings[end] if end < len(endings) else ""
        for index in range(start, end):
            use_before = before and (not after or index - start + 1 <= end - index)
            endings[index] = before if use_before else after or doc.line_endings[0]
        start = end
    return tuple(endings)


def _resolve_cr_blank_lf_collisions(lines: Sequence[str], endings: list[str]) -> list[str]:
    """Avoid serializing CR + blank line + LF as CRLF, which would drop the blank line on reopen."""
    for index in range(1, len(endings)):
        if lines[index] == "" and endings[index - 1] == "\r" and endings[index] == "\n":
            endings[index] = "\r"
    return endings


class EditableLineEndings:
    """Track per-newline line endings alongside normalized editor text."""

    def __init__(
        self,
        text: str = "",
        endings: Sequence[str] = (),
        default_ending: str | None = None,
    ) -> None:
        self.text = ""
        self.endings: list[str] = []
        self.default_ending = os.linesep
        self.reset(text, endings, default_ending)

    def reset(
        self,
        text: str = "",
        endings: Sequence[str] = (),
        default_ending: str | None = None,
    ) -> None:
        self.text = text
        newline_count = text.count("\n")
        self.default_ending = default_ending or (endings[0] if endings else os.linesep)
        if len(endings) == newline_count:
            self.endings = list(endings)
        else:
            self.endings = [self.default_ending] * newline_count

    def _neighbor_ending(self, index: int, *, after_skip: int = 0) -> str:
        if index > 0:
            return self.endings[index - 1]
        after_index = index + after_skip
        if after_index < len(self.endings):
            return self.endings[after_index]
        return self.default_ending

    def apply_edit(
        self,
        start: int,
        end: int,
        inserted_text: str,
        new_text: str,
        inserted_endings: Sequence[str] | None = None,
    ) -> None:
        """Update tracked endings for an exact replacement of `self.text[start:end]`."""
        removed_nl = self.text.count("\n", start, end)
        added_nl = inserted_text.count("\n")
        if removed_nl == 0 and added_nl == 0:
            self.text = new_text
            return
        nl_before = self.text.count("\n", 0, start)
        if inserted_endings is not None and len(inserted_endings) == added_nl:
            added = list(inserted_endings)
        elif added_nl == 0:
            added = []
        else:
            fill = self._neighbor_ending(nl_before, after_skip=removed_nl)
            added = [fill] * added_nl
        self.endings[nl_before : nl_before + removed_nl] = added
        self.text = new_text

    def sync_text_change(self, new_text: str) -> None:
        """Update tracked endings for arbitrary text insertions/deletions."""
        if new_text == self.text:
            return
        old = self.text
        limit = min(len(old), len(new_text))
        prefix = 0
        while prefix < limit and old[prefix] == new_text[prefix]:
            prefix += 1
        max_suffix = limit - prefix
        suffix = 0
        while suffix < max_suffix and old[len(old) - 1 - suffix] == new_text[len(new_text) - 1 - suffix]:
            suffix += 1

        nl_before = old[:prefix].count("\n")
        nl_after = old[len(old) - suffix :].count("\n") if suffix else 0
        old_mid_nl = old[prefix : len(old) - suffix].count("\n")
        new_mid_nl = new_text[prefix : len(new_text) - suffix].count("\n")
        suffix_endings = self.endings[len(self.endings) - nl_after :] if nl_after else []

        if new_mid_nl <= old_mid_nl:
            mid_endings = self.endings[nl_before : nl_before + new_mid_nl]
        else:
            kept_mid = self.endings[nl_before : nl_before + old_mid_nl]
            fill = (
                kept_mid[-1]
                if kept_mid
                else self._neighbor_ending(nl_before, after_skip=old_mid_nl)
            )
            mid_endings = [*kept_mid, *([fill] * (new_mid_nl - old_mid_nl))]

        self.endings = self.endings[:nl_before] + mid_endings + suffix_endings
        self.text = new_text

    def move_lines(self, start_row: int, end_row: int, direction: int, new_text: str) -> None:
        """Permute line endings in sync with a block line move."""
        per_line: list[str | None] = [*self.endings, None]
        moved = per_line[start_row : end_row + 1]
        if direction < 0:
            per_line[start_row - 1 : end_row + 1] = [*moved, per_line[start_row - 1]]
        else:
            per_line[start_row : end_row + 2] = [per_line[end_row + 1], *moved]
        if per_line and per_line[-1] is not None:
            none_index = per_line.index(None)
            per_line[none_index] = per_line[-1]
            per_line[-1] = None
        self.endings = [item for item in per_line[:-1] if item is not None]
        self.text = new_text

    def cut_lines(self, start_row: int, end_row: int, new_text: str) -> tuple[str, ...]:
        """Remove cut lines' endings and return the captured endings for clipboard paste."""
        per_line: list[str | None] = [*self.endings, None]
        fallback = self.endings[start_row - 1] if start_row > 0 else self.default_ending
        captured = tuple(
            per_line[index] if per_line[index] is not None else fallback
            for index in range(start_row, end_row + 1)
        )
        remaining = per_line[:start_row] + per_line[end_row + 1 :]
        if remaining:
            remaining[-1] = None
        self.endings = [item for item in remaining[:-1] if item is not None]
        self.text = new_text
        return captured

    def duplicate_line(self, row: int, new_text: str) -> None:
        """Insert a copy of `row`'s ending when duplicating a line."""
        ending = (
            self.endings[row]
            if row < len(self.endings)
            else (self.endings[row - 1] if row > 0 else self.default_ending)
        )
        self.endings.insert(row, ending)
        self.text = new_text

    def extract_range_endings(self, start: int, end: int) -> tuple[str, ...]:
        """Return exact endings for newlines strictly inside `text[start:end]`."""
        nl_before = self.text.count("\n", 0, start)
        nl_count = self.text.count("\n", start, end)
        return tuple(self.endings[nl_before : nl_before + nl_count])

    def paste(
        self,
        new_text: str,
        start: int,
        old_end: int,
        pasted_text: str,
        pasted_endings: tuple[str, ...] | None,
    ) -> None:
        """Apply pasted text endings (or local neighbor fallback) at `[start:old_end]`."""
        self.apply_edit(
            start,
            old_end,
            pasted_text,
            new_text,
            inserted_endings=pasted_endings,
        )


def write_text_file(
    doc: TextDocumentData,
    text: str,
    *,
    line_endings: Sequence[str] | None = None,
) -> TextDocumentData:
    """Save a document and return the format metadata for the next edit."""
    normalized = _LINE_ENDING.sub("\n", text)
    lines = normalized.split("\n")
    if line_endings is not None and len(line_endings) == len(lines) - 1:
        raw_endings = list(line_endings)
    else:
        raw_endings = list(_updated_line_endings(doc, lines))
    endings = tuple(_resolve_cr_blank_lf_collisions(lines, raw_endings))
    if normalized == doc.text and endings == doc.line_endings:
        return doc
    content = "".join(line + ending for line, ending in zip(lines[:-1], endings, strict=True))
    data = doc.bom + (content + lines[-1]).encode(doc.encoding)
    path = doc.path.resolve()
    # A writable directory alone must not allow overwriting a read-only file.
    with path.open("rb+"):
        pass
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as file:
        temp_path = Path(file.name)
        try:
            file.write(data)
            file.close()
            shutil.copymode(path, temp_path)
            os.replace(temp_path, path)
        finally:
            file.close()
            try:
                temp_path.unlink(missing_ok=True)
            except PermissionError:
                if os.name != "nt":
                    raise
                temp_path.chmod(stat.S_IREAD | stat.S_IWRITE)
                temp_path.unlink()
    return replace(doc, text=normalized, line_endings=endings)
