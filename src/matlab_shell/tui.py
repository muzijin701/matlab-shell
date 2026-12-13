"""Single-terminal interactive panel layout and built-in CUA Editor Pane."""

from __future__ import annotations

import asyncio
import datetime
import io
import logging
import os
import re
import time
from collections import deque
from collections.abc import Callable, Iterable, Sequence
from concurrent.futures import Future
from dataclasses import dataclass
from pathlib import Path
from queue import Empty, Queue, SimpleQueue
from threading import Event, Thread
from types import NotImplementedType
from typing import Any

from prompt_toolkit.application import Application
from prompt_toolkit.buffer import Buffer, EditReadOnlyBuffer, PasteMode
from prompt_toolkit.clipboard import Clipboard, ClipboardData
from prompt_toolkit.completion import Completer
from prompt_toolkit.data_structures import Point
from prompt_toolkit.document import Document
from prompt_toolkit.enums import EditingMode
from prompt_toolkit.filters import Condition, has_focus, has_selection, is_read_only
from prompt_toolkit.formatted_text import AnyFormattedText, StyleAndTextTuples, split_lines
from prompt_toolkit.history import FileHistory
from prompt_toolkit.input import Input
from prompt_toolkit.key_binding import ConditionalKeyBindings, KeyBindings, merge_key_bindings
from prompt_toolkit.key_binding.bindings.mouse import load_mouse_bindings
from prompt_toolkit.key_binding.key_processor import KeyPressEvent
from prompt_toolkit.keys import Keys
from prompt_toolkit.layout import (
    AnyContainer,
    AnyDimension,
    ConditionalContainer,
    Dimension,
    DynamicContainer,
    FormattedTextControl,
    HSplit,
    Layout,
    VSplit,
    Window,
)
from prompt_toolkit.layout.controls import BufferControl
from prompt_toolkit.layout.margins import NumberedMargin, ScrollbarMargin
from prompt_toolkit.layout.menus import CompletionsMenu
from prompt_toolkit.layout.containers import Float, FloatContainer
from prompt_toolkit.lexers import Lexer, PygmentsLexer, SimpleLexer
from prompt_toolkit.mouse_events import MouseButton, MouseEvent, MouseEventType
from prompt_toolkit.output import Output
from prompt_toolkit.search import SearchDirection, start_search
from prompt_toolkit.selection import SelectionType
from prompt_toolkit.styles import DynamicStyle
from prompt_toolkit.utils import get_cwidth
from prompt_toolkit.widgets import SearchToolbar, TextArea
from prompt_toolkit.formatted_text import to_formatted_text
from pygments.lexers.matlab import MatlabLexer

from matlab_shell.backend import MatlabSession, SessionBackend
from matlab_shell.config import AppConfig, ConfigStore
from matlab_shell.config import EditingMode as ConfigEditingMode
from matlab_shell.discovery import MatlabInstallation
from matlab_shell.errors import MatlabShellError
from matlab_shell.paths import (
    REPLACE_ATTEMPTS,
    REPLACE_RETRY_SECONDS,
    DataLocation,
    ensure_private_dir,
    is_unsafe_link,
    open_nofollow,
)
from matlab_shell.repl import build_repl_key_bindings, run_repl
from matlab_shell.session_state import SessionState, StateRequest, WorkspaceVariable
from matlab_shell.tui_clipboard import SystemClipboard
from matlab_shell.tui_files import (
    EditableLineEndings,
    FileEntry,
    FileTree,
    TextDocumentData,
    read_text_file,
    write_text_file,
)
from matlab_shell.tui_theme import (
    AppearanceMode,
    appearance_mode_label,
    build_tui_style,
    next_appearance_mode,
    resolve_color_depth,
    resolve_is_dark,
    system_dark,
)

logger = logging.getLogger(__name__)

_POLL_WAIT = 0.05
_OUTPUT_LIMIT = 200_000
_OUTPUT_BATCH = 512
_NARROW_COLUMNS = 96
_MIN_COMMAND_HEIGHT = 8
_MAX_COMMAND_HEIGHT = 16
_CONTROL_CHAR = re.compile(r"[\x00-\x1f\x7f-\x9f\ud800-\udfff]")
_MULTILINE_CONTROL_CHAR = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f\ud800-\udfff]")
_CANCEL_PROMPT = object()
_COMMENT_PREFIXES: dict[str, str] = {
    ".m": "% ",
    ".py": "# ",
    ".sh": "# ",
    ".bash": "# ",
    ".zsh": "# ",
    ".toml": "# ",
    ".yml": "# ",
    ".yaml": "# ",
    ".r": "# ",
    ".ps1": "# ",
    ".c": "// ",
    ".h": "// ",
    ".cpp": "// ",
    ".hpp": "// ",
    ".cc": "// ",
    ".js": "// ",
    ".jsx": "// ",
    ".ts": "// ",
    ".tsx": "// ",
    ".java": "// ",
    ".rs": "// ",
    ".go": "// ",
    ".cs": "// ",
}


def _terminal_text(text: str, *, multiline: bool = False) -> str:
    controls = _MULTILINE_CONTROL_CHAR if multiline else _CONTROL_CHAR
    return controls.sub(lambda match: repr(match[0])[1:-1], text)


def _abbreviate_path(path: Path, max_len: int = 38) -> str:
    raw = str(path)
    if len(raw) <= max_len:
        return raw
    parts = path.parts
    if len(parts) >= 3:
        candidate = f"{parts[0]}…{parts[-2]}{Path(parts[-1]).anchor or '/'}{parts[-1]}"
        if len(candidate) <= max_len:
            return candidate
    return "…" + raw[-(max_len - 1) :]


def _fit_cells(text: str, width: int) -> str:
    if get_cwidth(text) <= width:
        return text
    cells = 1  # Leave space for the ellipsis.
    for index, char in enumerate(text):
        cells += get_cwidth(char)
        if cells > width:
            return text[:index] + "…" if width > 0 else ""
    return text


@dataclass(frozen=True)
class _InspectVariableRequest:
    name: str


class _PanelOutput(io.TextIOBase):
    def __init__(self, append: Callable[[str], None]) -> None:
        self._append = append

    def write(self, text: str) -> int:
        if text:
            self._append(text)
        return len(text)


class _ClickFocusControl(FormattedTextControl):
    """Empty filler control that moves focus to a target buffer when clicked."""

    def __init__(self, on_click: Callable[[], None]) -> None:
        super().__init__(lambda: "")
        self._on_click = on_click

    def mouse_handler(self, mouse_event: MouseEvent) -> NotImplementedType | None:
        if mouse_event.event_type == MouseEventType.MOUSE_UP and mouse_event.button in (
            MouseButton.LEFT,
            MouseButton.NONE,
        ):
            self._on_click()
            return None
        return NotImplemented


class _TranscriptLexer(Lexer):
    """Keep styles alongside the bounded transcript without lexing MATLAB output as code."""

    def __init__(self) -> None:
        self.fragments: deque[tuple[str, str]] = deque()
        self.length = 0
        self.revision = 0

    def append(self, fragments: StyleAndTextTuples, *, clear: bool) -> tuple[str, int]:
        if clear:
            self.fragments.clear()
            self.length = 0
        for style, text, *_ in fragments:
            if text:
                self.fragments.append((style, text))
                self.length += len(text)
        trimmed = max(0, self.length - _OUTPUT_LIMIT)
        remaining = trimmed
        while remaining:
            style, text = self.fragments.popleft()
            if len(text) > remaining:
                self.fragments.appendleft((style, text[remaining:]))
            remaining = max(0, remaining - len(text))
        self.length -= trimmed
        self.revision += 1
        return "".join(text for _, text in self.fragments).removesuffix("\n"), trimmed

    def lex_document(self, document: Document) -> Callable[[int], StyleAndTextTuples]:
        lines = list(split_lines(list(self.fragments)))
        return lambda index: lines[index] if index < len(lines) else []

    def invalidation_hash(self) -> int:
        return self.revision


class _TranscriptControl(BufferControl):
    def __init__(
        self,
        buffer: Buffer,
        lexer: Lexer,
        scroll: Callable[[int], None],
        on_click: Callable[[], None],
    ) -> None:
        super().__init__(buffer, focusable=False, lexer=lexer)
        self._scroll = scroll
        self._on_click = on_click

    def mouse_handler(self, event: MouseEvent) -> NotImplementedType | None:
        if event.event_type in (MouseEventType.SCROLL_UP, MouseEventType.SCROLL_DOWN):
            self._scroll(-3 if event.event_type == MouseEventType.SCROLL_UP else 3)
            return None
        if event.event_type == MouseEventType.MOUSE_UP and event.button in (
            MouseButton.LEFT,
            MouseButton.NONE,
        ):
            self._on_click()
            return None
        return NotImplemented


class _SidebarControl(FormattedTextControl):
    """Anchor pointer scrolling independently of the selected row."""

    def __init__(self, text: Callable[[], StyleAndTextTuples]) -> None:
        self.scroll_row = 0
        super().__init__(
            text,
            focusable=True,
            show_cursor=False,
            get_cursor_position=lambda: Point(x=0, y=self.scroll_row),
        )
        self.window = Window(self, wrap_lines=False, right_margins=[ScrollbarMargin()])

    def mouse_handler(self, event: MouseEvent) -> NotImplementedType | None:
        if event.event_type in (MouseEventType.SCROLL_UP, MouseEventType.SCROLL_DOWN):
            info = self.window.render_info
            if info is not None:
                step = -3 if event.event_type == MouseEventType.SCROLL_UP else 3
                maximum = max(0, info.content_height - info.window_height)
                self.scroll_row = max(0, min(maximum, self.window.vertical_scroll + step))
                self.window.vertical_scroll = self.scroll_row
            return None
        return super().mouse_handler(event)


class _EditorBuffer(Buffer):
    """Buffer tracking per-newline line endings across edits, moves, cuts, and undo/redo."""

    def __init__(self, *, read_only: Condition) -> None:
        self.line_endings = EditableLineEndings()
        self._ending_undo_stack: list[tuple[str, int, tuple[str, ...]]] = []
        self._ending_redo_stack: list[tuple[str, int, tuple[str, ...]]] = []
        self._suppress_ending_sync = False
        self._in_history_replay = False
        super().__init__(multiline=True, read_only=read_only)
        self.on_text_changed += self._on_editor_text_changed

    def _clear_redo_if_editing(self) -> None:
        if not self._in_history_replay:
            self._ending_redo_stack = []

    def _on_editor_text_changed(self, _buf: Buffer) -> None:
        self._clear_redo_if_editing()
        if not self._suppress_ending_sync:
            self.line_endings.sync_text_change(self.text)

    def reset(
        self, document: Document | None = None, append_to_history: bool = False
    ) -> None:
        super().reset(document=document, append_to_history=append_to_history)
        if not getattr(self, "_suppress_ending_sync", False) and hasattr(self, "line_endings"):
            self.line_endings.reset(self.text)
        if hasattr(self, "_ending_undo_stack"):
            self._ending_undo_stack = []
            self._ending_redo_stack = []

    def load_document(self, doc: TextDocumentData) -> None:
        self._suppress_ending_sync = True
        try:
            self.reset(Document(doc.text, 0))
            self.line_endings.reset(doc.text, doc.line_endings)
        finally:
            self._suppress_ending_sync = False

    def save_to_undo_stack(self, clear_redo_stack: bool = True) -> None:
        del clear_redo_stack
        current_endings = tuple(self.line_endings.endings)
        if (
            self._ending_undo_stack
            and self._ending_undo_stack[-1][0] == self.text
            and self._ending_undo_stack[-1][2] == current_endings
        ):
            self._ending_undo_stack[-1] = (
                self.text,
                self.cursor_position,
                current_endings,
            )
        else:
            self._ending_undo_stack.append(
                (self.text, self.cursor_position, current_endings)
            )

    def delete_selection(self) -> str:
        if self.read_only():
            raise EditReadOnlyBuffer()
        if self.selection_state is None:
            return ""
        if self.selection_state.type != SelectionType.CHARACTERS:
            return self.cut_selection().text
        sel_start, sel_end = self.document.selection_range()
        old_text = self.text
        deleted = old_text[sel_start:sel_end]
        prev = self._suppress_ending_sync
        self._suppress_ending_sync = True
        try:
            self.selection_state = None
            self.document = Document(old_text[:sel_start] + old_text[sel_end:], sel_start)
            if not prev and self.text is not old_text:
                self.line_endings.apply_edit(sel_start, sel_end, "", self.text)
        finally:
            self._suppress_ending_sync = prev
        return deleted

    def paste_text(
        self,
        text: str,
        *,
        line_endings: Sequence[str] | None = None,
    ) -> None:
        """Atomically insert or replace the active selection with `text` and its endings."""
        if self.read_only():
            raise EditReadOnlyBuffer()
        if self.selection_state is not None:
            if self.selection_state.type == SelectionType.CHARACTERS:
                start, old_end = self.document.selection_range()
                old_text = self.text
                old_endings = tuple(self.line_endings.endings)
                new_text = old_text[:start] + text + old_text[old_end:]
                prev = self._suppress_ending_sync
                self._suppress_ending_sync = True
                try:
                    self.selection_state = None
                    self.document = Document(new_text, start + len(text))
                    if not prev:
                        self.line_endings.apply_edit(
                            start, old_end, text, self.text, inserted_endings=line_endings
                        )
                        if self.text == old_text and tuple(self.line_endings.endings) != old_endings:
                            self._clear_redo_if_editing()
                finally:
                    self._suppress_ending_sync = prev
            else:
                super().cut_selection()
                super().insert_text(text)
            return
        pos = self.cursor_position
        old_text = self.text
        new_text = old_text[:pos] + text + old_text[pos:]
        prev = self._suppress_ending_sync
        self._suppress_ending_sync = True
        try:
            self.document = Document(new_text, pos + len(text))
            if not prev and self.text is not old_text:
                self.line_endings.apply_edit(
                    pos, pos, text, self.text, inserted_endings=line_endings
                )
        finally:
            self._suppress_ending_sync = prev

    def insert_text(
        self,
        data: str,
        overwrite: bool = False,
        move_cursor: bool = True,
        fire_event: bool = True,
    ) -> None:
        if self._suppress_ending_sync:
            super().insert_text(
                data, overwrite=overwrite, move_cursor=move_cursor, fire_event=fire_event
            )
            return
        if (
            self.selection_state is not None
            and self.selection_state.type == SelectionType.CHARACTERS
        ):
            if self.read_only():
                raise EditReadOnlyBuffer()
            sel_start, sel_end = self.document.selection_range()
            old_text = self.text
            new_text = old_text[:sel_start] + data + old_text[sel_end:]
            new_cpos = sel_start + len(data) if move_cursor else sel_start
            self._suppress_ending_sync = True
            try:
                self.selection_state = None
                self.document = Document(new_text, new_cpos)
                if self.text is not old_text:
                    self.line_endings.apply_edit(sel_start, sel_end, data, self.text)
            finally:
                self._suppress_ending_sync = False
            if fire_event:
                self.on_text_insert.fire()
            return
        ocpos = self.cursor_position
        old_text = self.text
        if overwrite:
            overwritten = old_text[ocpos : ocpos + len(data)]
            if "\n" in overwritten:
                overwritten = overwritten[: overwritten.find("\n")]
            old_end = ocpos + len(overwritten)
        else:
            old_end = ocpos
        self._suppress_ending_sync = True
        try:
            super().insert_text(
                data, overwrite=overwrite, move_cursor=move_cursor, fire_event=fire_event
            )
            if self.text is not old_text:
                self.line_endings.apply_edit(ocpos, old_end, data, self.text)
        finally:
            self._suppress_ending_sync = False

    def delete(self, count: int = 1) -> str:
        if self._suppress_ending_sync:
            return super().delete(count=count)
        start = self.cursor_position
        old_text = self.text
        self._suppress_ending_sync = True
        try:
            deleted = super().delete(count=count)
            if deleted and self.text is not old_text:
                self.line_endings.apply_edit(start, start + len(deleted), "", self.text)
            return deleted
        finally:
            self._suppress_ending_sync = False

    def delete_before_cursor(self, count: int = 1) -> str:
        if self._suppress_ending_sync:
            return super().delete_before_cursor(count=count)
        end = self.cursor_position
        old_text = self.text
        self._suppress_ending_sync = True
        try:
            deleted = super().delete_before_cursor(count=count)
            if deleted and self.text is not old_text:
                self.line_endings.apply_edit(end - len(deleted), end, "", self.text)
            return deleted
        finally:
            self._suppress_ending_sync = False

    def copy_selection(self, _cut: bool = False) -> ClipboardData:
        if not _cut or self._suppress_ending_sync or self.selection_state is None:
            return super().copy_selection(_cut=_cut)
        sel_type = self.selection_state.type
        sel_start, sel_end = self.document.selection_range()
        old_text = self.text
        self._suppress_ending_sync = True
        try:
            data = super().copy_selection(_cut=True)
            if self.text is not old_text:
                if sel_type == SelectionType.CHARACTERS:
                    self.line_endings.apply_edit(sel_start, sel_end, "", self.text)
                else:
                    self.line_endings.sync_text_change(self.text)
            return data
        finally:
            self._suppress_ending_sync = False

    def paste_clipboard_data(
        self,
        data: ClipboardData,
        paste_mode: PasteMode = PasteMode.EMACS,
        count: int = 1,
    ) -> None:
        if (
            self._suppress_ending_sync
            or data.type != SelectionType.CHARACTERS
            or paste_mode != PasteMode.EMACS
        ):
            super().paste_clipboard_data(data, paste_mode=paste_mode, count=count)
            return
        pos = self.cursor_position
        old_text = self.text
        inserted = data.text * count
        self._suppress_ending_sync = True
        try:
            super().paste_clipboard_data(data, paste_mode=paste_mode, count=count)
            if self.text is not old_text:
                self.line_endings.apply_edit(pos, pos, inserted, self.text)
        finally:
            self._suppress_ending_sync = False

    def transform_region(
        self, from_: int, to: int, transform_callback: Callable[[str], str]
    ) -> None:
        if self._suppress_ending_sync:
            super().transform_region(from_, to, transform_callback)
            return
        old_text = self.text
        self._suppress_ending_sync = True
        try:
            super().transform_region(from_, to, transform_callback)
            if self.text is not old_text:
                transformed = self.text[from_ : from_ + len(self.text) - (len(old_text) - (to - from_))]
                self.line_endings.apply_edit(from_, to, transformed, self.text)
        finally:
            self._suppress_ending_sync = False

    def transform_current_line(self, transform_callback: Callable[[str], str]) -> None:
        if self._suppress_ending_sync:
            super().transform_current_line(transform_callback)
            return
        doc = self.document
        start = doc.cursor_position + doc.get_start_of_line_position()
        end = doc.cursor_position + doc.get_end_of_line_position()
        old_text = self.text
        self._suppress_ending_sync = True
        try:
            super().transform_current_line(transform_callback)
            if self.text is not old_text:
                transformed = self.text[start : len(self.text) - (len(old_text) - end)]
                self.line_endings.apply_edit(start, end, transformed, self.text)
        finally:
            self._suppress_ending_sync = False

    def swap_characters_before_cursor(self) -> None:
        if self._suppress_ending_sync or self.cursor_position < 2:
            super().swap_characters_before_cursor()
            return
        pos = self.cursor_position
        old_text = self.text
        swapped_endings = tuple(reversed(self.line_endings.extract_range_endings(pos - 2, pos)))
        swapped_text = old_text[pos - 1] + old_text[pos - 2]
        self._suppress_ending_sync = True
        try:
            super().swap_characters_before_cursor()
            if self.text is not old_text:
                self.line_endings.apply_edit(
                    pos - 2, pos, swapped_text, self.text, inserted_endings=swapped_endings
                )
        finally:
            self._suppress_ending_sync = False

    def undo(self) -> None:
        current_endings = tuple(self.line_endings.endings)
        while self._ending_undo_stack:
            text, pos, endings = self._ending_undo_stack.pop()
            if text != self.text or endings != current_endings:
                self._ending_redo_stack.append(
                    (self.text, self.cursor_position, current_endings)
                )
                self._suppress_ending_sync = True
                self._in_history_replay = True
                try:
                    self.document = Document(text, cursor_position=pos)
                    self.line_endings.reset(text, endings, self.line_endings.default_ending)
                finally:
                    self._in_history_replay = False
                    self._suppress_ending_sync = False
                break

    def redo(self) -> None:
        if self._ending_redo_stack:
            self.save_to_undo_stack()
            text, pos, endings = self._ending_redo_stack.pop()
            self._suppress_ending_sync = True
            self._in_history_replay = True
            try:
                self.document = Document(text, cursor_position=pos)
                self.line_endings.reset(text, endings, self.line_endings.default_ending)
            finally:
                self._in_history_replay = False
                self._suppress_ending_sync = False


_LARGE_HIGHLIGHT_CHARS = 128 * 1024


class _BoundedEditorLexer(Lexer):
    """Use syntax highlighting for normal files and plain text for large files."""

    def __init__(self, inner: Lexer, *, max_chars: int = _LARGE_HIGHLIGHT_CHARS) -> None:
        self._inner = inner
        self._max_chars = max_chars
        self._plain = SimpleLexer()

    def lex_document(self, document: Document) -> Callable[[int], StyleAndTextTuples]:
        if len(document.text) > self._max_chars:
            return self._plain.lex_document(document)
        return self._inner.lex_document(document)


class _EditorArea:
    """Multiline Editor widget backed by `_EditorBuffer` with line numbers and scrollbars."""

    def __init__(
        self,
        *,
        read_only: Condition,
        search_field: SearchToolbar,
        style: str = "",
    ) -> None:
        self.buffer = _EditorBuffer(read_only=read_only)
        self.control = BufferControl(
            buffer=self.buffer,
            lexer=SimpleLexer(),
            search_buffer_control=search_field.control,
            preview_search=True,
            focusable=True,
            focus_on_click=True,
        )
        self.window = Window(
            content=self.control,
            wrap_lines=False,
            left_margins=[NumberedMargin()],
            right_margins=[ScrollbarMargin(display_arrows=True)],
            style=f"class:text-area {style}".strip(),
        )

    @property
    def text(self) -> str:
        return self.buffer.text

    @text.setter
    def text(self, value: str) -> None:
        self.buffer.text = value

    def __pt_container__(self) -> Window:
        return self.window


@dataclass
class _PendingConfirm:
    prompt: str
    on_result: Callable[[str], None]


def _pad_pane_title(title: AnyFormattedText) -> StyleAndTextTuples:
    resolved = title() if callable(title) else title
    fragments = to_formatted_text(resolved)
    if not fragments:
        return []
    return [("", " "), *fragments, ("", " ")]


def _make_rounded_pane(
    body: AnyContainer,
    title: AnyFormattedText,
    is_focused: Callable[[], bool],
    *,
    height: AnyDimension = None,
) -> HSplit:
    """Wrap a pane body in rounded borders without leaking border colors into the body."""

    def border_style() -> str:
        return "class:pane.border.focused" if is_focused() else "class:pane.border.unfocused"

    def title_style() -> str:
        return "class:pane.title.focused" if is_focused() else "class:pane.title.unfocused"

    top_row = VSplit(
        [
            Window(width=1, height=1, char="╭", style=border_style),
            Window(width=1, height=1, char="─", style=border_style),
            Window(
                FormattedTextControl(lambda: _pad_pane_title(title)),
                height=1,
                dont_extend_width=True,
                style=title_style,
            ),
            Window(height=1, char="─", style=border_style),
            Window(width=1, height=1, char="╮", style=border_style),
        ],
        height=1,
    )
    middle_row = VSplit(
        [
            Window(width=1, char="│", style=border_style),
            body,
            Window(width=1, char="│", style=border_style),
        ],
        padding=0,
    )
    bottom_row = VSplit(
        [
            Window(width=1, height=1, char="╰", style=border_style),
            Window(height=1, char="─", style=border_style),
            Window(width=1, height=1, char="╯", style=border_style),
        ],
        height=1,
    )
    return HSplit([top_row, middle_row, bottom_row], height=height)


class SafeFileHistory(FileHistory):
    """Symlink-safe, `0o600`, multi-instance-tolerant command history file."""

    def __init__(self, filename: Path) -> None:
        self._path = Path(filename)
        super().__init__(str(filename))

    def _open_with_retry(self, flags: int, mode: int = 0o600) -> int:
        for attempt in range(REPLACE_ATTEMPTS):
            try:
                return open_nofollow(self._path, flags, mode)
            except PermissionError:
                if attempt + 1 == REPLACE_ATTEMPTS:
                    raise
                time.sleep(REPLACE_RETRY_SECONDS * (attempt + 1))
        raise PermissionError(f"Could not open history file: {self._path}")

    def load_history_strings(self) -> Iterable[str]:
        strings: list[str] = []
        lines: list[str] = []

        def add() -> None:
            if lines:
                strings.append("".join(lines)[:-1])

        if is_unsafe_link(self._path):
            logger.warning("Refusing symlink or junction history file: %s", self._path)
            return []
        try:
            fd = self._open_with_retry(os.O_RDONLY)
        except FileNotFoundError:
            return []
        except OSError as exc:
            logger.warning("Failed to read history file %s: %s", self._path, exc)
            return []

        try:
            with os.fdopen(fd, "rb") as handle:
                for line_bytes in handle:
                    line = line_bytes.decode("utf-8", errors="replace")
                    if line.startswith("+"):
                        lines.append(line[1:])
                    else:
                        add()
                        lines = []
                add()
        except OSError as exc:
            logger.warning("Failed while reading history file %s: %s", self._path, exc)
        return reversed(strings)

    def store_string(self, string: str) -> None:
        chunks = [f"\n# {datetime.datetime.now()}\n"]
        chunks.extend(f"+{line}\n" for line in string.split("\n"))
        payload = "".join(chunks).encode("utf-8", errors="replace")
        try:
            ensure_private_dir(self._path.parent)
            if is_unsafe_link(self._path):
                logger.warning("Refusing symlink or junction history file: %s", self._path)
                return
            fd = self._open_with_retry(os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
            with os.fdopen(fd, "ab") as handle:
                handle.write(payload)
                handle.flush()
        except OSError as exc:
            logger.warning("Failed to append command history %s: %s", self._path, exc)


class TerminalPanels:
    """Single-terminal panel interface uniting Files, Workspace, Editor, and Command Area."""

    commands = (".open", ".save", ".close")

    def __init__(
        self,
        *,
        cwd: Path,
        history_path: Path,
        editing_mode: ConfigEditingMode = "emacs",
        terminal_input: Input | None = None,
        terminal_output: Output | None = None,
        refresh_interval: float = 1.0,
        clipboard: Clipboard | None = None,
        installation: MatlabInstallation | None = None,
        appearance_mode: AppearanceMode = "system",
        on_appearance_change: Callable[[AppearanceMode], Any] | None = None,
        detect_dark: Callable[[], bool] = system_dark,
    ) -> None:
        self._inputs: Queue[Any] = Queue()
        self._stop = Event()
        self._cancel = Event()
        self._loop: asyncio.AbstractEventLoop | None = None
        self._refresh_interval = refresh_interval
        self._session: MatlabSession | None = None
        self._installation = installation
        self._pending: StateRequest | None = None
        self._state_error: str | None = None
        self._user_editing_mode: ConfigEditingMode = editing_mode
        self._on_appearance_change = on_appearance_change
        self._detect_dark = detect_dark
        self._appearance_mode: AppearanceMode = appearance_mode
        self._is_dark = resolve_is_dark(self._appearance_mode, detect_dark=self._detect_dark)
        self._style = build_tui_style(self._is_dark)

        self._awaiting = False
        self._executing = Event()
        self._prompt_message = ">> "
        self._sidebar = "files"
        self._file_tree = FileTree(cwd)
        self._pressed_file: FileEntry | None = None
        self._last_file_click: tuple[FileEntry, float] | None = None

        self._variables: tuple[WorkspaceVariable, ...] = ()
        self._workspace_selected = 0
        self._workspace_status = "Waiting for MATLAB…"
        self._pressed_var: str | None = None
        self._last_var_click: tuple[str, float] | None = None

        self._editor_doc: TextDocumentData | None = None
        self._clipboard_endings: tuple[ClipboardData, str, tuple[str, ...]] | None = None
        self._search_active = False
        self._last_search_text = ""
        self._goto_active = False
        self._editor_menu_open = False
        self._active_main = "command"
        self._pending_confirm: _PendingConfirm | None = None
        self._flash_message: tuple[str, float] | None = None

        self._transcript_follow = True
        self._output_events: SimpleQueue[tuple[str, str] | None] = SimpleQueue()
        self.output_stream = _PanelOutput(self._queue_output)
        self.error_stream = _PanelOutput(self._queue_diagnostic)
        self.status_stream = _PanelOutput(self._queue_status_or_diagnostic)

        ensure_private_dir(history_path.parent)
        self._command_lexer = PygmentsLexer(MatlabLexer)
        self._transcript_lexer = _TranscriptLexer()
        self.transcript_buffer = Buffer(read_only=True)
        self._transcript_window = Window(
            _TranscriptControl(
                self.transcript_buffer,
                self._transcript_lexer,
                self._scroll_transcript,
                self._click_output,
            ),
            wrap_lines=True,
            dont_extend_height=True,
            height=Dimension(min=0, weight=100),
            right_margins=[ScrollbarMargin()],
            allow_scroll_beyond_bottom=False,
        )

        self.command_search = SearchToolbar()
        self.command = TextArea(
            get_line_prefix=self._command_line_prefix,
            height=self._command_input_height,
            dont_extend_height=True,
            history=SafeFileHistory(history_path),
            lexer=self._command_lexer,
            accept_handler=self._accept,
            read_only=Condition(lambda: not self._awaiting or self._pending_confirm is not None),
            focus_on_click=True,
            complete_while_typing=False,
            search_field=self.command_search,
        )
        self.command.buffer.enable_history_search = Condition(lambda: True)
        self.command.buffer.on_text_changed += self._on_command_text_changed

        self.editor_search = SearchToolbar(
            forward_search_prompt="Find: ",
            ignore_case=True,
        )
        self.editor_search.search_buffer.on_text_changed += self._on_search_text_changed
        self.editor_goto = TextArea(
            prompt=lambda: [
                (
                    "class:goto-toolbar.prompt",
                    f"Go to line (1-{self.editor.buffer.document.line_count}): ",
                )
            ],
            multiline=False,
            height=1,
            style="class:goto-toolbar",
            focus_on_click=True,
            complete_while_typing=False,
        )

        self.editor = _EditorArea(
            read_only=Condition(lambda: self._pending_confirm is not None),
            search_field=self.editor_search,
            style="class:editor.body",
        )
        self._editor_actions = (
            ("Undo", "c-z", self.editor.buffer.undo, False),
            ("Redo", "c-y", self.editor.buffer.redo, False),
            ("Cut", "c-x", self._cut_editor_selection, True),
            ("Copy", None, self._copy_editor_selection, False),
            ("Paste", "c-v", self._paste_into_editor, True),
            ("Select all", "c-a", self._select_editor_text, False),
            ("Indent", "tab", self._indent_editor, True),
            ("Unindent", "s-tab", lambda: self._indent_selection(self.editor.buffer, indent=False), True),
            ("Duplicate", "c-d", self._duplicate_editor_line_or_selection, True),
            ("Comment", None, self._toggle_editor_comment, True),
            ("Go to line", "c-l", self._open_goto_line, False),
        )

        self.files = _SidebarControl(self._file_text)
        self.workspace_control = _SidebarControl(self._workspace_text_fragments)

        files_frame = _make_rounded_pane(
            self.files.window,
            title=lambda: [("", "Files", self._mouse_action(lambda: self.app.layout.focus(self.files)))],
            is_focused=lambda: self.app.layout.has_focus(self.files),
        )
        workspace_frame = _make_rounded_pane(
            self.workspace_control.window,
            title=lambda: [
                ("", "Workspace", self._mouse_action(lambda: self.app.layout.focus(self.workspace_control)))
            ],
            is_focused=lambda: self.app.layout.has_focus(self.workspace_control),
        )

        sidebar_tabs = ConditionalContainer(
            Window(FormattedTextControl(self._sidebar_tabs_text), height=1, style="class:toolbar"),
            Condition(self._is_narrow),
        )
        sidebar = HSplit(
            [
                sidebar_tabs,
                ConditionalContainer(files_frame, Condition(self._show_files)),
                ConditionalContainer(workspace_frame, Condition(self._show_workspace)),
            ],
            width=lambda: Dimension.exact(self._sidebar_width()),
            style="class:sidebar.body",
        )

        confirm_bar = ConditionalContainer(
            Window(
                FormattedTextControl(self._confirm_bar_text),
                height=1,
                style="class:confirm.bar",
            ),
            Condition(lambda: self._pending_confirm is not None),
        )
        search_bar = ConditionalContainer(
            VSplit([
                Window(self.editor_search.control, height=1, style="class:search-toolbar"),
                Window(
                    FormattedTextControl(self._editor_search_buttons),
                    dont_extend_width=True,
                    height=1,
                    style="class:search-toolbar",
                ),
            ]),
            Condition(lambda: self._search_active),
        )
        goto_bar = ConditionalContainer(
            VSplit([
                self.editor_goto,
                Window(
                    FormattedTextControl(self._editor_goto_buttons),
                    dont_extend_width=True,
                    height=1,
                    style="class:goto-toolbar",
                ),
            ]),
            Condition(lambda: self._goto_active),
        )

        editor_toolbar = Window(
            FormattedTextControl(self._editor_toolbar_text),
            height=1,
            style="class:toolbar",
        )
        editor_menu_bar = ConditionalContainer(
            Window(
                FormattedTextControl(self._editor_menu_text),
                dont_extend_height=True,
                style="class:editor.menu",
            ),
            Condition(lambda: self._editor_menu_open),
        )
        editor_body = HSplit(
            [
                editor_toolbar,
                editor_menu_bar,
                self.editor,
                search_bar,
                goto_bar,
            ]
        )
        editor_frame = _make_rounded_pane(
            editor_body,
            title=self._editor_pane_title,
            is_focused=self._editor_focused,
        )
        compact_editor = editor_body

        command_filler = Window(
            _ClickFocusControl(self._focus_command),
            height=Dimension(min=0, preferred=0, weight=1),
        )
        command_body = HSplit(
            [
                ConditionalContainer(
                    self._transcript_window,
                    Condition(lambda: bool(self.transcript_buffer.text)),
                ),
                self.command,
                self.command_search,
                command_filler,
            ],
            style="class:command.body",
        )
        command_frame = _make_rounded_pane(
            command_body,
            title=lambda: [("", "Command", self._mouse_action(self._focus_command))],
            is_focused=self._command_focused,
            height=self._command_height,
        )

        contents = VSplit(
            [
                sidebar,
                HSplit(
                    [
                        ConditionalContainer(
                            Window(
                                FormattedTextControl(self._main_tabs_text),
                                height=1,
                                style="class:toolbar",
                            ),
                            Condition(self._compact_main),
                        ),
                        confirm_bar,
                        ConditionalContainer(
                            DynamicContainer(
                                lambda: compact_editor if self._borderless_main() else editor_frame
                            ),
                            Condition(self._show_editor),
                        ),
                        ConditionalContainer(
                            DynamicContainer(
                                lambda: command_body if self._borderless_main() else command_frame
                            ),
                            Condition(self._show_command),
                        ),
                    ]
                ),
            ]
        )
        layout = Layout(
            FloatContainer(
                HSplit(
                    [
                        contents,
                        ConditionalContainer(
                            Window(
                                FormattedTextControl(self._status), height=1, style="class:status"
                            ),
                            Condition(self._show_status),
                        ),
                    ]
                ),
                floats=[Float(xcursor=True, ycursor=True, content=CompletionsMenu())],
            ),
            focused_element=self.command,
        )

        self.app: Application[None] = Application(
            layout=layout,
            full_screen=True,
            mouse_support=True,
            input=terminal_input,
            output=terminal_output,
            clipboard=SystemClipboard() if clipboard is None else clipboard,
            editing_mode=EditingMode.VI if editing_mode == "vi" else EditingMode.EMACS,
            color_depth=resolve_color_depth(),
            include_default_pygments_style=False,
            key_bindings=merge_key_bindings(
                [
                    self._confirm_keys(),
                    ConditionalKeyBindings(
                        build_repl_key_bindings(),
                        has_focus(self.command.buffer)
                        & Condition(lambda: self._awaiting and self._pending_confirm is None),
                    ),
                    self._editor_keys(),
                    self._search_keys(),
                    self._goto_keys(),
                    self._keys(),
                ]
            ),
            before_render=self._before_render,
            style=DynamicStyle(lambda: self._style),
        )
        self.app.timeoutlen = 0.05
        self.app.ttimeoutlen = 0.05

    @property
    def is_editor_dirty(self) -> bool:
        return self._editor_doc is not None and (
            self.editor.text != self._editor_doc.text
            or tuple(self.editor.buffer.line_endings.endings) != self._editor_doc.line_endings
        )

    @property
    def _editor_path(self) -> Path | None:
        return self._editor_doc.path if self._editor_doc is not None else None

    @property
    def workspace_text(self) -> str:
        """Plain-text rendering of the Workspace Pane contents (useful for tests/diagnostics)."""
        return "".join(fragment[1] for fragment in self._workspace_text_fragments()).strip()

    def set_installation(self, installation: MatlabInstallation) -> None:
        self._installation = installation

    def set_completer(self, completer: Completer) -> None:
        self._schedule(setattr, self.command.buffer, "completer", completer)

    def run(self, worker: Callable[[], int]) -> int:
        outcome: Future[int] = Future()

        def run_worker() -> None:
            try:
                outcome.set_result(worker())
            except BaseException as exc:
                outcome.set_exception(exc)
            finally:
                self._schedule(self._exit_application)

        thread = Thread(target=run_worker, name="matlab-shell-session")

        def start_worker() -> None:
            self._loop = asyncio.get_running_loop()
            thread.start()

        try:
            self.app.run(pre_run=start_worker)
        except EOFError:
            pass
        finally:
            self._request_exit()
            if thread.ident is not None:
                thread.join()
            self._loop = None
        return outcome.result() if outcome.done() else 0

    def _schedule(self, callback: Callable[..., None], *args: Any) -> None:
        if self._loop is not None and not self._loop.is_closed():
            self._loop.call_soon_threadsafe(callback, *args)

    def _exit_application(self) -> None:
        if self.app.is_running and self.app.future is not None and not self.app.future.done():
            self.app.exit()

    def _request_exit(self) -> None:
        self._stop.set()
        self._cancel.set()
        self._inputs.put(None)

    def _set_flash(self, message: str, duration: float = 3.0) -> None:
        self._flash_message = (message, time.monotonic() + duration)
        self.app.invalidate()

    def take_cancel_request(self) -> bool:
        return self._cancel.is_set()

    def set_executing(self, executing: bool) -> None:
        if executing:
            self._executing.set()
        else:
            self._executing.clear()
            self._cancel.clear()
        self.app.invalidate()

    def _interrupt_execution(self) -> None:
        if self._executing.is_set():
            self._cancel.set()

    def prompt(self, message: str) -> str:
        return self._wait_input(message)

    def prompt_command(
        self,
        session: MatlabSession,
        accept_state: Callable[[SessionState], None],
        *,
        on_inspect: Callable[[str], None] | None = None,
    ) -> str:
        return self._wait_input(
            ">> ",
            session if session.is_shared else None,
            accept_state,
            on_inspect=on_inspect,
        )

    def _wait_input(
        self,
        message: str,
        shared: MatlabSession | None = None,
        accept_state: Callable[[SessionState], None] | None = None,
        on_inspect: Callable[[str], None] | None = None,
    ) -> str:
        self._schedule(self._show_prompt, message)
        next_refresh = time.monotonic() + self._refresh_interval
        while not self._stop.is_set():
            if self._pending is not None and shared is not None:
                timeout: float | None = _POLL_WAIT
            else:
                timeout = None if shared is None else max(0.0, next_refresh - time.monotonic())
            try:
                line = self._inputs.get(timeout=timeout)
            except Empty:
                if shared is None:
                    continue
                if self._pending is None:
                    self._pending = self._start_state_read(shared)
                    next_refresh = time.monotonic() + self._refresh_interval
                    continue
                state = self._finish_pending(wait=False)
                if state is not None and accept_state is not None:
                    accept_state(state)
                continue
            if line is _CANCEL_PROMPT:
                raise KeyboardInterrupt
            if isinstance(line, _InspectVariableRequest):
                if self._stop.is_set():
                    break
                if accept_state is not None:
                    state = self._finish_pending(wait=False)
                    if state is not None:
                        accept_state(state)
                    self.cancel_pending()
                if on_inspect is not None:
                    on_inspect(line.name)
                self._schedule(self._show_prompt, message)
                next_refresh = time.monotonic() + self._refresh_interval
                continue
            if line is not None and not self._stop.is_set():
                if accept_state is not None:
                    state = self._finish_pending(wait=False)
                    if state is not None:
                        accept_state(state)
                    self.cancel_pending()
                return str(line)
            break
        raise EOFError

    def _start_state_read(self, session: MatlabSession) -> StateRequest | None:
        try:
            return StateRequest(session)
        except MatlabShellError as exc:
            self._report_state_issue(exc)
            return None

    def _report_state_issue(self, exc: MatlabShellError) -> None:
        message = str(exc)
        if self._state_error != message:
            self._state_error = message
            logger.warning("Failed to poll MATLAB session state: %s", message)
            self.output_stream.write(f"Unable to read MATLAB session state: {message}\n")
        self._schedule(self._show_workspace_error, message)

    def _show_workspace_error(self, message: str) -> None:
        if not self._variables:
            self._workspace_status = f"Unable to read workspace: {message}"
        self.app.invalidate()

    def _finish_pending(self, *, wait: bool, publish: bool = True) -> SessionState | None:
        request = self._pending
        if request is None:
            return None
        try:
            while not request.handle.done():
                if not wait or self._stop.wait(_POLL_WAIT):
                    return None
            self._pending = None
            if publish:
                state = request.result()
                self._state_error = None
                self._schedule(self._show_state, state)
                return state
        except MatlabShellError as exc:
            self._pending = None
            self._report_state_issue(exc)
        return None

    def cancel_pending(self) -> None:
        if self._pending is not None:
            try:
                if not self._pending.handle.done() and not self._pending.handle.cancel():
                    return
            except MatlabShellError:
                pass
            self._pending = None

    def refresh(self, session: MatlabSession, *, fallback: Path) -> SessionState | None:
        if self._session is not session:
            self.cancel_pending()
            self._pending = None
            self._session = session
            self._state_error = None
            self._schedule(self._show_state, SessionState(fallback), True)
        self._finish_pending(wait=True, publish=False)
        if self._stop.is_set():
            return None
        self._pending = self._start_state_read(session)
        return self._finish_pending(wait=True)

    def _show_prompt(self, message: str) -> None:
        self._prompt_message = message
        self._awaiting = True
        if message != ">> ":
            self._focus_command()
        self.app.invalidate()

    def _show_state(self, state: SessionState, loading: bool = False) -> None:
        if self._file_tree.cwd != state.cwd:
            self.files.scroll_row = 0
        self._file_tree.refresh(state.cwd)
        self.files.scroll_row = min(self.files.scroll_row, len(self._file_tree.entries))
        previous_name = (
            self._variables[self._workspace_selected].name
            if 0 <= self._workspace_selected < len(self._variables)
            else None
        )
        self._variables = state.variables
        self.workspace_control.scroll_row = min(
            self.workspace_control.scroll_row, len(state.variables)
        )
        if state.variables:
            names = [var.name for var in state.variables]
            self._workspace_selected = names.index(previous_name) if previous_name in names else 0
            self._workspace_status = ""
        else:
            self._workspace_selected = 0
            self._workspace_status = (
                "Reading MATLAB workspace…" if loading else "(Workspace is empty)"
            )
        self.app.invalidate()

    def _on_command_text_changed(self, _buf: Buffer) -> None:
        self._transcript_follow = True
        self._scroll_transcript_to_bottom()

    def _scroll_transcript_to_bottom(self) -> None:
        text = self.transcript_buffer.text
        self._transcript_window.vertical_scroll = self.transcript_buffer.document.line_count - 1
        if self.transcript_buffer.cursor_position != len(text):
            self.transcript_buffer.cursor_position = len(text)

    def _scroll_transcript(self, rows: int) -> None:
        window = self._transcript_window
        info = window.render_info
        if info is None or info.window_height <= 0 or not self.transcript_buffer.text:
            return
        row = min(window.vertical_scroll, info.content_height - 1)
        offset = window.vertical_scroll_2 + rows
        while offset < 0 and row > 0:
            row -= 1
            offset += info.get_height_for_line(row)
        while row + 1 < info.content_height and offset >= info.get_height_for_line(row):
            offset -= info.get_height_for_line(row)
            row += 1
        offset = max(0, offset)
        if rows > 0:
            available = -offset
            for line in range(row, info.content_height):
                available += info.get_height_for_line(line)
                if available > info.window_height:
                    break
            else:
                self._transcript_follow = True
                self._scroll_transcript_to_bottom()
                return

        self._transcript_follow = False
        window.vertical_scroll = row
        window.vertical_scroll_2 = offset
        doc = self.transcript_buffer.document
        column = 0
        if offset and info.get_height_for_line(row) > info.window_height:
            # Locate a cursor position on the requested wrapped row.
            lower, upper = 0, len(doc.lines[row])
            while lower < upper:
                middle = (lower + upper) // 2
                height = info.ui_content.get_height_for_line(
                    row, info.window_width, slice_stop=middle
                )
                if height <= offset:
                    lower = middle + 1
                else:
                    upper = middle
            column = lower
        self.transcript_buffer.cursor_position = doc.translate_row_col_to_index(row, column)

    def _command_line_prefix(self, line_number: int, wrap_count: int) -> StyleAndTextTuples:
        if line_number == 0 and wrap_count == 0:
            return [("class:command.prompt", self._prompt_message)]
        if line_number > 0 and self._prompt_message == ">> ":
            if wrap_count == 0:
                return [("class:command.continuation", "... ")]
            return [("", "    ")]
        return [("", " " * get_cwidth(self._prompt_message))]

    def _submit(self, line: str) -> bool:
        if not self._awaiting or self._stop.is_set() or self._pending_confirm is not None:
            return False
        self._awaiting = False
        self._cancel.clear()
        self._transcript_follow = True
        self._scroll_transcript_to_bottom()
        if line.strip():
            self._queue_output(self._prompt_message, "class:command.prompt")
            if self._prompt_message == ">> ":
                self._queue_output(line, "command")
            else:
                self._queue_output(f"{line}\n", "")
        self._inputs.put(line)
        return True

    def _accept(self, buffer: Buffer) -> bool:
        return not self._submit(buffer.text)

    def _queue_output(self, text: str, style: str = "") -> None:
        self._output_events.put((text, style))
        self.app.invalidate()

    def _queue_diagnostic(self, text: str) -> None:
        style = "class:output.warning" if text.lstrip().startswith("Warning:") else "class:output.error"
        self._queue_output(text, style)

    def _queue_status_or_diagnostic(self, text: str) -> None:
        stripped = text.lstrip()
        if stripped.startswith("Error:"):
            style = "class:output.error"
        elif stripped.startswith("Warning:"):
            style = "class:output.warning"
        else:
            style = "class:output.info"
        self._queue_output(text, style)

    def clear_output(self) -> None:
        self._output_events.put(None)
        self.app.invalidate()

    def _before_render(self, app: Application[None]) -> None:
        expected_mode = (
            EditingMode.VI
            if self._user_editing_mode == "vi" and app.layout.has_focus(self.command.buffer)
            else EditingMode.EMACS
        )
        if app.editing_mode != expected_mode:
            app.editing_mode = expected_mode

        fragments: StyleAndTextTuples = []
        cleared = False
        for _ in range(_OUTPUT_BATCH):
            try:
                chunk = self._output_events.get_nowait()
            except Empty:
                break
            if chunk is None:
                fragments.clear()
                cleared = True
            else:
                text, style = chunk
                clean = _terminal_text(text.replace("\r\n", "\n"), multiline=True)
                if style == "command":
                    doc = Document(clean.removesuffix("\n"))
                    get_line = self._command_lexer.lex_document(doc)
                    for line in range(doc.line_count):
                        if line > 0:
                            fragments.append(("", "   "))
                        fragments.extend(get_line(line))
                        fragments.append(("", "\n"))
                else:
                    fragments.append((style, clean))
        else:
            app.invalidate()

        if fragments or cleared:
            display_text, trimmed = self._transcript_lexer.append(fragments, clear=cleared)
            if cleared:
                self._transcript_follow = True
            cursor = len(display_text) if self._transcript_follow else max(
                0, min(self.transcript_buffer.cursor_position - trimmed, len(display_text))
            )
            self.transcript_buffer.set_document(
                Document(display_text, cursor), bypass_readonly=True
            )
            if self._transcript_follow:
                self._scroll_transcript_to_bottom()

        if (app.layout.has_focus(self.files) and not self._show_files()) or (
            app.layout.has_focus(self.workspace_control) and not self._show_workspace()
        ):
            self._focus_command()

        if self._command_focused():
            self._active_main = "command"
        elif self._editor_focused():
            self._active_main = "editor"

    def _command_focused(self) -> bool:
        return self.app.layout.has_focus(self.command.buffer) or self.app.layout.has_focus(
            self.command_search.control
        )

    def _editor_focused(self) -> bool:
        return (
            self.app.layout.has_focus(self.editor.buffer)
            or self.app.layout.has_focus(self.editor_search.control)
            or self.app.layout.has_focus(self.editor_goto.buffer)
        )

    def _focus_command(self) -> None:
        self._editor_menu_open = False
        self._active_main = "command"
        self.app.layout.focus(self.command)
        if self.app.layout.search_links.pop(self.command_search.control, None) is not None:
            self.command_search.search_buffer.reset()

    def _focus_editor(self) -> None:
        self._active_main = "editor"
        if self._search_active:
            self.app.layout.focus(self.editor_search.control)
        elif self._goto_active:
            self.app.layout.focus(self.editor_goto)
        else:
            self.app.layout.focus(self.editor)

    def _main_available_height(self) -> int:
        return (
            self.app.output.get_size().rows
            - int(self._show_status())
            - int(self._pending_confirm is not None)
        )

    def _borderless_main(self) -> bool:
        app = getattr(self, "app", None)
        return app is not None and app.output.get_size().rows < 5

    def _show_status(self) -> bool:
        return self._editor_doc is None or not self._borderless_main()

    def _click_output(self) -> None:
        if self._pending_confirm is None:
            self._focus_command()

    def _editor_menu_row_count(self) -> int:
        if not self._editor_menu_open:
            return 0
        return 1 + sum(fragment[1].count("\n") for fragment in self._editor_menu_text())

    def _editor_min_height(self) -> int:
        return (
            4
            + self._editor_menu_row_count()
            + int(self._search_active or self._goto_active)
        )

    def _command_min_height(self) -> int:
        return 3 + int(self.command_search.control in self.app.layout.search_links)

    def _compact_main(self) -> bool:
        return (
            self._editor_doc is not None
            and self._main_available_height() < self._editor_min_height() + self._command_min_height()
        )

    def _show_editor(self) -> bool:
        return self._editor_doc is not None and (
            not self._compact_main() or self._active_main == "editor"
        )

    def _show_command(self) -> bool:
        return not self._compact_main() or self._active_main == "command"

    def _command_height(self) -> Dimension:
        if self._editor_doc is None or self._compact_main():
            return Dimension()
        available = self._main_available_height()
        preferred = max(_MIN_COMMAND_HEIGHT, available // 3)
        return Dimension.exact(min(preferred, _MAX_COMMAND_HEIGHT, available - self._editor_min_height()))

    def _command_input_height(self) -> Dimension:
        height = self._command_height()
        available = min(height.max, self._main_available_height() - int(self._compact_main()))
        return Dimension(min=1, max=max(1, min(6, available - self._command_min_height())))

    def _main_tabs_text(self) -> StyleAndTextTuples:
        fragments: StyleAndTextTuples = []
        for idx, (target, title, action) in enumerate((
            ("command", " Command ", self._focus_command),
            ("editor", " Editor ", self._focus_editor),
        )):
            if idx:
                fragments.append(("class:toolbar", " "))
            style = "class:tab.active" if self._active_main == target else "class:tab.inactive"
            fragments.append((style, title, self._mouse_action(action)))
        if not self._show_status():
            interrupt = self._interrupt_button()
            if interrupt:
                fragments.append(("class:toolbar", " "))
                fragments.extend(interrupt)
        return fragments

    def _sidebar_width(self) -> int:
        return min(40, max(16, self.app.output.get_size().columns // 3))

    def _is_narrow(self) -> bool:
        return self.app.output.get_size().columns < _NARROW_COLUMNS

    def _show_files(self) -> bool:
        return not self._is_narrow() or self._sidebar == "files"

    def _show_workspace(self) -> bool:
        return not self._is_narrow() or self._sidebar == "workspace"

    def _sidebar_tabs_text(self) -> StyleAndTextTuples:
        files_style = "class:tab.active" if self._sidebar == "files" else "class:tab.inactive"
        ws_style = "class:tab.active" if self._sidebar == "workspace" else "class:tab.inactive"
        return [
            (files_style, " Files ", self._select_sidebar_tab("files")),
            ("class:toolbar", " "),
            (ws_style, " Workspace ", self._select_sidebar_tab("workspace")),
        ]

    def _select_sidebar_tab(
        self, target: str
    ) -> Callable[[MouseEvent], NotImplementedType | None]:
        def click(event: MouseEvent) -> NotImplementedType | None:
            if event.event_type == MouseEventType.MOUSE_UP and event.button in (
                MouseButton.LEFT,
                MouseButton.NONE,
            ):
                self._sidebar = target
                self.app.layout.focus(
                    self.files if target == "files" else self.workspace_control
                )
                return None
            return NotImplemented

        return click

    def _cycle_appearance(self) -> None:
        next_mode = next_appearance_mode(self._appearance_mode)
        if self._on_appearance_change is not None:
            try:
                self._on_appearance_change(next_mode)
            except (OSError, MatlabShellError) as exc:
                logger.warning("Failed to persist appearance change (%s): %s", next_mode, exc)
        self._appearance_mode = next_mode
        is_dark = resolve_is_dark(next_mode, detect_dark=self._detect_dark)
        if is_dark != self._is_dark:
            self._is_dark = is_dark
            self._style = build_tui_style(is_dark)
        self._set_flash(f"Appearance: {appearance_mode_label(next_mode)}")

    def _status(self) -> StyleAndTextTuples:
        now = time.monotonic()
        if self._flash_message is not None and now >= self._flash_message[1]:
            self._flash_message = None

        columns = max(1, self.app.output.get_size().columns)
        left_fragments: StyleAndTextTuples = []
        interrupt = self._interrupt_button()
        if interrupt:
            left_fragments.extend(interrupt)
            left_fragments.append(("class:status", " "))

        if not self._awaiting:
            badge_style, badge_text = "class:status.badge.busy", " Busy "
        elif self._session is not None and self._session.is_shared:
            session_label = (
                f" Shared ({self._session.session_name}) "
                if self._session.session_name
                else " Shared "
            )
            badge_style, badge_text = "class:status.badge.shared", session_label
        else:
            badge_style, badge_text = "class:status.badge.managed", " Managed "

        left_fragments.append((badge_style, badge_text))
        in_editor = self._editor_doc is not None and self._editor_focused()
        if in_editor and self._editor_doc is not None:
            doc = self.editor.buffer.document
            line = doc.cursor_position_row + 1
            col = doc.cursor_position_col + 1
            mid_text = (
                self._flash_message[0]
                if self._flash_message is not None
                else "Ctrl+S Save · Ctrl+F Find · Ctrl+L Go to · Ctrl+Q Close · Esc Cmd"
            )
            right_info = f"Ln {line}, Col {col} · {self._editor_doc.encoding} · {self._editor_doc.newline_label}"
        else:
            release = (
                self._installation.release
                if self._installation is not None and self._installation.release
                else ""
            )
            parts = [part for part in (release, self._flash_message[0] if self._flash_message else "") if part]
            mid_text = " · ".join(parts)
            right_info = _abbreviate_path(self._file_tree.cwd, max(12, columns // 3))

        theme_pill = (
            "class:status.theme",
            f" {appearance_mode_label(self._appearance_mode)} ",
            self._mouse_action(self._cycle_appearance, during_confirmation=True),
        )
        left_cells = sum(get_cwidth(fragment[1]) for fragment in left_fragments)
        theme_cells = get_cwidth(theme_pill[1])
        budget_for_right_and_mid = max(0, columns - left_cells - theme_cells - 2)
        if right_info:
            max_right = max(0, budget_for_right_and_mid - (4 if mid_text else 0))
            if max_right == 0:
                right_info = ""
            else:
                right_info = _fit_cells(right_info, max_right)
        right_cells = get_cwidth(right_info) + (1 if right_info else 0)
        mid_budget = max(0, columns - left_cells - right_cells - theme_cells - 2)
        mid_visible = _fit_cells(mid_text, mid_budget) if mid_budget > 0 and mid_text else ""
        mid_cells = get_cwidth(mid_visible)
        gap = max(0, columns - left_cells - mid_cells - right_cells - theme_cells - 1)

        fragments: StyleAndTextTuples = [*left_fragments]
        if mid_visible:
            fragments.append(("class:status", f" {mid_visible}"))
        else:
            fragments.append(("class:status", " "))
        if gap:
            fragments.append(("class:status", " " * gap))
        if right_info:
            fragments.append(("class:status.muted", f"{right_info} "))
        fragments.append(theme_pill)
        return fragments

    def _interrupt_button(self) -> StyleAndTextTuples:
        if self._executing.is_set() and not self._cancel.is_set():
            return [("class:button.danger", " Interrupt ", self._mouse_action(self._interrupt_execution))]
        return []

    def _keys(self) -> KeyBindings:
        keys = KeyBindings()

        # Navigating with the mouse must not create undo entries or clear redo.
        for binding in load_mouse_bindings().bindings:
            keys.add(*binding.keys, filter=binding.filter, save_before=lambda _event: False)(
                binding.handler
            )

        @keys.add("c-c", eager=True, save_before=lambda _e: False)
        def interrupt(event: KeyPressEvent) -> None:
            if event.app.layout.has_focus(self.editor.buffer):
                self._copy_editor_selection()
                return
            if event.app.layout.has_focus(self.editor_search.control) or event.app.layout.has_focus(
                self.editor_goto.buffer
            ):
                if event.current_buffer.selection_state is not None:
                    event.app.clipboard.set_data(event.current_buffer.copy_selection())
                return
            if not self._command_focused():
                return
            if self._pending_confirm is not None:
                self._resolve_confirm("cancel")
                return
            if event.app.layout.has_focus(self.command_search.control):
                self._focus_command()
                return
            if self._awaiting:
                if self._prompt_message != ">> ":
                    self._awaiting = False
                    self._inputs.put(_CANCEL_PROMPT)
                else:
                    self.command.buffer.reset()
                    self._focus_command()
            else:
                self._interrupt_execution()

        @keys.add(
            "c-d",
            filter=has_focus(self.command.buffer)
            & Condition(lambda: not self.command.text and self._pending_confirm is None),
        )
        def exit_shell(_event: KeyPressEvent) -> None:
            self._confirm_editor_change("exiting", self._on_exit_confirmed)

        @keys.add(
            "c-r",
            filter=has_focus(self.command.buffer)
            & Condition(lambda: self._awaiting and self._pending_confirm is None),
            eager=True,
        )
        def search_command_history(_event: KeyPressEvent) -> None:
            start_search(self.command.control, SearchDirection.BACKWARD)

        @keys.add("pageup", filter=has_focus(self.command.buffer), eager=True)
        @keys.add("pagedown", filter=has_focus(self.command.buffer), eager=True)
        def scroll_output_page(event: KeyPressEvent) -> None:
            info = self._transcript_window.render_info
            if info is not None:
                direction = -1 if event.key_sequence[-1].key == "pageup" else 1
                self._scroll_transcript(direction * max(1, info.window_height - 1))

        return keys

    def _editor_keys(self) -> ConditionalKeyBindings:
        keys = KeyBindings()

        @keys.add("c-s", eager=True, save_before=lambda _e: False)
        def save_file(_event: KeyPressEvent) -> None:
            self._save_editor()

        @keys.add("c-w", eager=True, save_before=lambda _e: False)
        @keys.add("c-q", eager=True, save_before=lambda _e: False)
        def close_file(_event: KeyPressEvent) -> None:
            self._request_close_editor()

        for _, key, action, save_undo in self._editor_actions:
            if key is not None:
                keys.add(key, eager=True, save_before=lambda _event: False)(
                    lambda _event, action=action, save_undo=save_undo: self._perform_editor_action(
                        action, save_undo
                    )
                )

        @keys.add("c-f", eager=True, save_before=lambda _e: False)
        def find_text(event: KeyPressEvent) -> None:
            self._open_search(event.app)

        @keys.add("c-n", eager=True, save_before=lambda _e: False)
        def find_next(_event: KeyPressEvent) -> None:
            self._find_editor_match(SearchDirection.FORWARD)

        @keys.add("c-p", eager=True, save_before=lambda _e: False)
        def find_prev(_event: KeyPressEvent) -> None:
            self._find_editor_match(SearchDirection.BACKWARD)

        @keys.add("c-k", eager=True, save_before=lambda _e: False)
        def cut_lines(_event: KeyPressEvent) -> None:
            self._perform_editor_action(self._cut_editor_lines, True)

        @keys.add("escape", "up", save_before=lambda _e: False)
        def move_lines_up(_event: KeyPressEvent) -> None:
            self._perform_editor_action(lambda: self._move_editor_lines(-1), True)

        @keys.add("escape", "down", save_before=lambda _e: False)
        def move_lines_down(_event: KeyPressEvent) -> None:
            self._perform_editor_action(lambda: self._move_editor_lines(1), True)

        @keys.add("escape", "/", save_before=lambda _e: False)
        def toggle_comment(_event: KeyPressEvent) -> None:
            self._perform_editor_action(self._toggle_editor_comment, True)

        @keys.add(Keys.Any, filter=has_selection & ~is_read_only)
        def replace_selection_with_char(event: KeyPressEvent) -> None:
            event.current_buffer.insert_text(event.data * event.arg)

        @keys.add("backspace", filter=has_selection & ~is_read_only, eager=True)
        @keys.add("delete", filter=has_selection & ~is_read_only, eager=True)
        def delete_selection(_event: KeyPressEvent) -> None:
            self.editor.buffer.delete_selection()

        @keys.add("c-m", eager=True)
        def auto_indent_newline(_event: KeyPressEvent) -> None:
            buf = self.editor.buffer
            if buf.selection_state is not None:
                buf.delete_selection()
            line = buf.document.current_line_before_cursor
            leading = len(line) - len(line.lstrip(" \t"))
            buf.insert_text("\n" + line[:leading])

        @keys.add("c-j", filter=has_selection & ~is_read_only, eager=True)
        def auto_indent_newline_sel(event: KeyPressEvent) -> None:
            auto_indent_newline(event)

        @keys.add("c-left", save_before=lambda _e: False)
        def word_left(_event: KeyPressEvent) -> None:
            buf = self.editor.buffer
            buf.exit_selection()
            pos = buf.document.find_previous_word_beginning(count=1)
            if pos:
                buf.cursor_position += pos

        @keys.add("c-right", save_before=lambda _e: False)
        def word_right(_event: KeyPressEvent) -> None:
            buf = self.editor.buffer
            buf.exit_selection()
            pos = buf.document.find_next_word_ending(count=1)
            if pos:
                buf.cursor_position += pos

        @keys.add("c-home", save_before=lambda _e: False)
        def doc_start(_event: KeyPressEvent) -> None:
            buf = self.editor.buffer
            buf.exit_selection()
            buf.cursor_position = 0

        @keys.add("c-end", save_before=lambda _e: False)
        def doc_end(_event: KeyPressEvent) -> None:
            buf = self.editor.buffer
            buf.exit_selection()
            buf.cursor_position = len(buf.text)

        def _shift_select(move_fn: Callable[[Buffer], None]) -> None:
            buf = self.editor.buffer
            before_pos = buf.cursor_position
            had_selection = buf.selection_state is not None
            if not had_selection:
                buf.start_selection(selection_type=SelectionType.CHARACTERS)
            move_fn(buf)
            if not had_selection and buf.cursor_position == before_pos:
                buf.exit_selection()

        @keys.add("left", filter=has_selection, save_before=lambda _e: False)
        def nav_left_deselect(_event: KeyPressEvent) -> None:
            buf = self.editor.buffer
            sel_start, sel_end = buf.document.selection_range()
            buf.exit_selection()
            if sel_start < sel_end:
                buf.cursor_position = sel_start
            else:
                buf.cursor_left()

        @keys.add("right", filter=has_selection, save_before=lambda _e: False)
        def nav_right_deselect(_event: KeyPressEvent) -> None:
            buf = self.editor.buffer
            sel_start, sel_end = buf.document.selection_range()
            buf.exit_selection()
            if sel_start < sel_end:
                buf.cursor_position = sel_end
            else:
                buf.cursor_right()

        @keys.add("up", filter=has_selection, save_before=lambda _e: False)
        def nav_up_deselect(_event: KeyPressEvent) -> None:
            buf = self.editor.buffer
            buf.exit_selection()
            buf.cursor_up()

        @keys.add("down", filter=has_selection, save_before=lambda _e: False)
        def nav_down_deselect(_event: KeyPressEvent) -> None:
            buf = self.editor.buffer
            buf.exit_selection()
            buf.cursor_down()

        @keys.add("home", filter=has_selection, save_before=lambda _e: False)
        def nav_home_deselect(_event: KeyPressEvent) -> None:
            buf = self.editor.buffer
            buf.exit_selection()
            buf.cursor_position += buf.document.get_start_of_line_position()

        @keys.add("end", filter=has_selection, save_before=lambda _e: False)
        def nav_end_deselect(_event: KeyPressEvent) -> None:
            buf = self.editor.buffer
            buf.exit_selection()
            buf.cursor_position += buf.document.get_end_of_line_position()

        @keys.add("s-left", save_before=lambda _e: False)
        def sel_left(_event: KeyPressEvent) -> None:
            def move(buf: Buffer) -> None:
                if buf.cursor_position > 0:
                    buf.cursor_position -= 1

            _shift_select(move)

        @keys.add("s-right", save_before=lambda _e: False)
        def sel_right(_event: KeyPressEvent) -> None:
            def move(buf: Buffer) -> None:
                if buf.cursor_position < len(buf.text):
                    buf.cursor_position += 1

            _shift_select(move)

        @keys.add("c-s-left", save_before=lambda _e: False)
        def sel_word_left(_event: KeyPressEvent) -> None:
            def move(buf: Buffer) -> None:
                pos = buf.document.find_previous_word_beginning(count=1)
                if pos:
                    buf.cursor_position += pos

            _shift_select(move)

        @keys.add("c-s-right", save_before=lambda _e: False)
        def sel_word_right(_event: KeyPressEvent) -> None:
            def move(buf: Buffer) -> None:
                pos = buf.document.find_next_word_ending(count=1)
                if pos:
                    buf.cursor_position += pos

            _shift_select(move)

        @keys.add("s-up", save_before=lambda _e: False)
        def sel_up(_event: KeyPressEvent) -> None:
            _shift_select(lambda b: b.cursor_up())

        @keys.add("s-down", save_before=lambda _e: False)
        def sel_down(_event: KeyPressEvent) -> None:
            _shift_select(lambda b: b.cursor_down())

        @keys.add("s-home", save_before=lambda _e: False)
        def sel_home(_event: KeyPressEvent) -> None:
            def move(buf: Buffer) -> None:
                buf.cursor_position += buf.document.get_start_of_line_position()

            _shift_select(move)

        @keys.add("s-end", save_before=lambda _e: False)
        def sel_end(_event: KeyPressEvent) -> None:
            def move(buf: Buffer) -> None:
                buf.cursor_position += buf.document.get_end_of_line_position()

            _shift_select(move)

        @keys.add("escape", save_before=lambda _e: False)
        def editor_escape(_event: KeyPressEvent) -> None:
            if self._editor_menu_open:
                self._editor_menu_open = False
                return
            if self.editor.buffer.selection_state is not None:
                self.editor.buffer.exit_selection()
                return
            self._focus_command()

        return ConditionalKeyBindings(
            keys,
            has_focus(self.editor.buffer) & Condition(lambda: self._pending_confirm is None),
        )

    def _search_keys(self) -> ConditionalKeyBindings:
        keys = KeyBindings()

        @keys.add("enter", eager=True)
        def find_next(_event: KeyPressEvent) -> None:
            self._apply_editor_search(include_current=False, direction=SearchDirection.FORWARD)

        @keys.add("c-f", eager=True)
        @keys.add("c-n", eager=True)
        def find_next_again(_event: KeyPressEvent) -> None:
            self._apply_editor_search(include_current=False, direction=SearchDirection.FORWARD)

        @keys.add("c-p", eager=True)
        def find_prev_again(_event: KeyPressEvent) -> None:
            self._apply_editor_search(include_current=False, direction=SearchDirection.BACKWARD)

        @keys.add("escape", eager=True)
        def close_search(_event: KeyPressEvent) -> None:
            self._close_search()

        return ConditionalKeyBindings(
            keys,
            has_focus(self.editor_search.control)
            & Condition(lambda: self._search_active and self._pending_confirm is None),
        )

    def _goto_keys(self) -> ConditionalKeyBindings:
        keys = KeyBindings()

        @keys.add("enter", eager=True)
        def submit_goto(_event: KeyPressEvent) -> None:
            self._apply_goto_line()

        @keys.add("escape", eager=True)
        def cancel_goto(_event: KeyPressEvent) -> None:
            self._close_goto_line()

        return ConditionalKeyBindings(
            keys,
            has_focus(self.editor_goto.buffer)
            & Condition(lambda: self._goto_active and self._pending_confirm is None),
        )

    def _confirm_keys(self) -> ConditionalKeyBindings:
        keys = KeyBindings()

        for key_name in ("s", "S"):

            @keys.add(key_name, eager=True)
            def _save(_event: KeyPressEvent) -> None:
                self._resolve_confirm("save")

        for key_name in ("d", "D"):

            @keys.add(key_name, eager=True)
            def _discard(_event: KeyPressEvent) -> None:
                self._resolve_confirm("discard")

        for key_name in ("escape", "c", "C"):

            @keys.add(key_name, eager=True)
            def _cancel(_event: KeyPressEvent) -> None:
                self._resolve_confirm("cancel")

        return ConditionalKeyBindings(keys, Condition(lambda: self._pending_confirm is not None))

    def _open_search(self, app: Application[None]) -> None:
        self._editor_menu_open = False
        if self._goto_active:
            self._close_goto_line()
        self._active_main = "editor"
        self._search_active = True
        self.editor.control.search_state.direction = SearchDirection.FORWARD
        self.editor.control.search_state.ignore_case = Condition(lambda: True)
        app.layout.search_links[self.editor_search.control] = self.editor.control
        if self._last_search_text and not self.editor_search.search_buffer.text:
            self.editor_search.search_buffer.set_document(
                Document(self._last_search_text, len(self._last_search_text)),
                bypass_readonly=True,
            )
        app.layout.focus(self.editor_search.control)

    def _close_search(self) -> None:
        remembered = self.editor_search.search_buffer.text or self.editor.control.search_state.text
        if remembered:
            self._last_search_text = remembered
            self.editor.control.search_state.text = remembered
        self._search_active = False
        self.app.layout.search_links.pop(self.editor_search.control, None)
        self.editor_search.search_buffer.reset()
        self.app.layout.focus(self.editor.buffer)

    def _on_search_text_changed(self, _buf: Buffer) -> None:
        if self._search_active:
            self._apply_editor_search(include_current=True)

    def _apply_editor_search(
        self,
        *,
        include_current: bool,
        direction: SearchDirection | None = None,
    ) -> None:
        state = self.editor.control.search_state
        if self._search_active and self.editor_search.search_buffer.text:
            state.text = self.editor_search.search_buffer.text
            self._last_search_text = state.text
        if direction is not None:
            state.direction = direction
        state.ignore_case = Condition(lambda: True)
        if state.text:
            self.editor.buffer.apply_search(state, include_current_position=include_current)
            if state.text.lower() not in self.editor.text.lower():
                self._set_flash(f"Not found: {state.text}")

    def _find_editor_match(self, direction: SearchDirection) -> None:
        query = self.editor.control.search_state.text or self._last_search_text
        if not query:
            self._open_search(self.app)
            self._set_flash("Enter search text")
            return
        self.editor.buffer.exit_selection()
        state = self.editor.control.search_state
        state.text = query
        self._apply_editor_search(include_current=False, direction=direction)

    def _open_goto_line(self) -> None:
        self._editor_menu_open = False
        if self._search_active:
            self._close_search()
        self._active_main = "editor"
        self._goto_active = True
        self.editor_goto.buffer.reset(Document("", 0))
        self.app.layout.focus(self.editor_goto)

    def _close_goto_line(self) -> None:
        self._goto_active = False
        self.editor_goto.buffer.reset(Document("", 0))
        self.app.layout.focus(self.editor.buffer)

    def _apply_goto_line(self) -> None:
        raw = self.editor_goto.text.strip()
        if not raw:
            self._close_goto_line()
            return
        try:
            line_number = int(raw)
        except ValueError:
            self._set_flash("Enter a valid line number")
            return
        doc = self.editor.buffer.document
        target_row = max(0, min(doc.line_count - 1, line_number - 1))
        self.editor.buffer.exit_selection()
        self.editor.buffer.cursor_position = doc.translate_row_col_to_index(target_row, 0)
        self._close_goto_line()

    def _select_editor_text(self) -> None:
        buf = self.editor.buffer
        buf.cursor_position = 0
        buf.start_selection(selection_type=SelectionType.CHARACTERS)
        buf.cursor_position = len(buf.text)

    def _copy_editor_selection(self) -> None:
        buf = self.editor.buffer
        if buf.selection_state is not None:
            start, end = buf.document.selection_range()
            endings = buf.line_endings.extract_range_endings(start, end)
            self._set_editor_clipboard(buf.copy_selection(), line_endings=endings)

    def _cut_editor_selection(self) -> None:
        buf = self.editor.buffer
        if buf.selection_state is None:
            self._cut_editor_lines()
            return
        start, end = buf.document.selection_range()
        endings = buf.line_endings.extract_range_endings(start, end)
        self._set_editor_clipboard(buf.cut_selection(), line_endings=endings)

    def _line_span_for_buffer(self, buf: Buffer) -> tuple[int, int]:
        doc = buf.document
        if buf.selection_state is None:
            return doc.cursor_position_row, doc.cursor_position_row
        start, end = doc.selection_range()
        start_row, _ = doc.translate_index_to_position(start)
        end_row, end_col = doc.translate_index_to_position(end)
        if end > start and end_col == 0 and end_row > start_row:
            end_row -= 1
        return start_row, end_row

    def _cut_editor_lines(self) -> None:
        buf = self.editor.buffer
        start_row, end_row = self._line_span_for_buffer(buf)
        lines = buf.text.split("\n")
        cut_text = "\n".join(lines[start_row : end_row + 1]) + "\n"
        remaining = lines[:start_row] + lines[end_row + 1 :]
        new_text = "\n".join(remaining)
        buf._suppress_ending_sync = True
        try:
            buf.exit_selection()
            buf.text = new_text
            if remaining:
                target_row = min(start_row, len(remaining) - 1)
                buf.cursor_position = Document(new_text).translate_row_col_to_index(target_row, 0)
            else:
                buf.cursor_position = 0
            captured = buf.line_endings.cut_lines(start_row, end_row, new_text)
        finally:
            buf._suppress_ending_sync = False
        self._set_editor_clipboard(ClipboardData(cut_text), line_endings=captured)

    def _duplicate_editor_line_or_selection(self) -> None:
        buf = self.editor.buffer
        doc = buf.document
        if buf.selection_state is not None:
            start, end = doc.selection_range()
            if end > start:
                selected = buf.text[start:end]
                selected_endings = buf.line_endings.extract_range_endings(start, end)
                buf._suppress_ending_sync = True
                try:
                    buf.exit_selection()
                    new_text = buf.text[:end] + selected + buf.text[end:]
                    buf.text = new_text
                    buf.line_endings.paste(new_text, end, end, selected, selected_endings)
                    buf.cursor_position = end + len(selected)
                finally:
                    buf._suppress_ending_sync = False
                return
        row = doc.cursor_position_row
        col = doc.cursor_position_col
        lines = buf.text.split("\n")
        lines.insert(row + 1, lines[row])
        new_text = "\n".join(lines)
        buf._suppress_ending_sync = True
        try:
            buf.exit_selection()
            buf.text = new_text
            buf.line_endings.duplicate_line(row, new_text)
            buf.cursor_position = Document(new_text).translate_row_col_to_index(
                row + 1, min(col, len(lines[row + 1]))
            )
        finally:
            buf._suppress_ending_sync = False

    def _move_editor_lines(self, direction: int) -> None:
        buf = self.editor.buffer
        doc = buf.document
        start_row, end_row = self._line_span_for_buffer(buf)
        lines = buf.text.split("\n")
        if direction < 0 and start_row == 0:
            return
        if direction > 0 and end_row >= len(lines) - 1:
            return

        had_selection = buf.selection_state is not None
        if had_selection:
            sel_start, sel_end = doc.selection_range()
            s_row, s_col = doc.translate_index_to_position(sel_start)
            e_row, e_col = doc.translate_index_to_position(sel_end)
            cursor_was_start = doc.cursor_position == sel_start
        else:
            s_row = e_row = doc.cursor_position_row
            s_col = e_col = doc.cursor_position_col
            cursor_was_start = True

        moved = lines[start_row : end_row + 1]
        if direction < 0:
            lines[start_row - 1 : end_row + 1] = [*moved, lines[start_row - 1]]
        else:
            lines[start_row : end_row + 2] = [lines[end_row + 1], *moved]

        new_text = "\n".join(lines)
        new_doc = Document(new_text)
        if had_selection:
            target_s_row = max(0, min(len(lines) - 1, s_row + direction))
            new_start = new_doc.translate_row_col_to_index(
                target_s_row, min(s_col, len(lines[target_s_row]))
            )
            if e_row + direction >= len(lines):
                new_end = len(new_text)
            else:
                target_e_row = max(0, e_row + direction)
                new_end = new_doc.translate_row_col_to_index(
                    target_e_row, min(e_col, len(lines[target_e_row]))
                )
        else:
            new_row = s_row + direction
            new_cursor = new_doc.translate_row_col_to_index(
                new_row, min(s_col, len(lines[new_row]))
            )

        old_endings = tuple(buf.line_endings.endings)
        buf._suppress_ending_sync = True
        try:
            buf.exit_selection()
            buf.text = new_text
            buf.line_endings.move_lines(start_row, end_row, direction, new_text)
            if tuple(buf.line_endings.endings) != old_endings:
                buf._clear_redo_if_editing()
            if had_selection:
                buf.cursor_position = new_end if cursor_was_start else new_start
                buf.start_selection(selection_type=SelectionType.CHARACTERS)
                buf.cursor_position = new_start if cursor_was_start else new_end
            else:
                buf.cursor_position = new_cursor
        finally:
            buf._suppress_ending_sync = False

    def _editor_comment_prefix(self) -> str:
        if self._editor_doc is None:
            return "% "
        return _COMMENT_PREFIXES.get(self._editor_doc.path.suffix.lower(), "% ")

    def _toggle_editor_comment(self) -> None:
        buf = self.editor.buffer
        doc = buf.document
        start_row, end_row = self._line_span_for_buffer(buf)
        lines = buf.text.split("\n")
        prefix = self._editor_comment_prefix()
        token = prefix.rstrip()
        col = doc.cursor_position_col
        row = doc.cursor_position_row

        non_empty = [lines[idx] for idx in range(start_row, end_row + 1) if lines[idx].strip()]
        should_uncomment = bool(non_empty) and all(
            ln.lstrip(" \t").startswith(token) for ln in non_empty
        )
        if should_uncomment:
            for idx in range(start_row, end_row + 1):
                ln = lines[idx]
                stripped = ln.lstrip(" \t")
                if not stripped:
                    continue
                indent = ln[: len(ln) - len(stripped)]
                if stripped.startswith(prefix):
                    lines[idx] = indent + stripped[len(prefix) :]
                elif stripped.startswith(token):
                    lines[idx] = indent + stripped[len(token) :]
        else:
            indent_len = (
                min(len(ln) - len(ln.lstrip(" \t")) for ln in non_empty) if non_empty else 0
            )
            for idx in range(start_row, end_row + 1):
                ln = lines[idx]
                if non_empty and not ln.strip():
                    continue
                lines[idx] = ln[:indent_len] + prefix + ln[indent_len:]

        new_text = "\n".join(lines)
        buf._suppress_ending_sync = True
        try:
            buf.exit_selection()
            buf.text = new_text
            buf.line_endings.text = new_text
            buf.cursor_position = Document(new_text).translate_row_col_to_index(
                row, min(col, len(lines[row]))
            )
        finally:
            buf._suppress_ending_sync = False

    def _set_editor_clipboard(
        self,
        data: ClipboardData,
        *,
        line_endings: tuple[str, ...] | None = None,
    ) -> None:
        if not data.text:
            return
        normalized = data.text.replace("\r\n", "\n").replace("\r", "\n")
        if line_endings is not None:
            self._clipboard_endings = (data, normalized, line_endings)
        else:
            self._clipboard_endings = None
        clipboard = self.app.clipboard
        clipboard.set_data(data)
        if isinstance(clipboard, SystemClipboard) and not clipboard.last_write_succeeded:
            self._set_flash("System clipboard unavailable. Text copied within matlab-shell.")
        else:
            self._set_flash("Copied to clipboard")

    def _paste_into_editor(self) -> None:
        buf = self.editor.buffer
        if buf.read_only():
            return
        clipboard = self.app.clipboard
        data = clipboard.get_data()
        if not data.text:
            return
        text = data.text.replace("\r\n", "\n").replace("\r", "\n")
        pasted_endings: tuple[str, ...] | None = None
        if self._clipboard_endings is not None:
            written_data, expected_text, tracked_endings = self._clipboard_endings
            same_source = (
                clipboard.matches_last_set(data)
                if isinstance(clipboard, SystemClipboard)
                else data is written_data
            )
            if same_source and text == expected_text:
                pasted_endings = tracked_endings
        buf.paste_text(text, line_endings=pasted_endings)

    def _indent_editor(self) -> None:
        buf = self.editor.buffer
        if buf.selection_state is not None:
            self._indent_selection(buf, indent=True)
        else:
            buf.insert_text("    ")

    def _perform_editor_action(self, action: Callable[[], None], save_undo: bool) -> None:
        if self._pending_confirm is not None:
            return
        self._editor_menu_open = False
        if save_undo:
            self.editor.buffer.save_to_undo_stack()
        action()

    def _indent_selection(self, buf: Buffer, *, indent: bool) -> None:
        start, end = buf.document.selection_range()
        text = buf.text
        line_start = text.rfind("\n", 0, start) + 1
        line_end = text.find("\n", end)
        if line_end == -1:
            line_end = len(text)
        block = text[line_start:line_end]
        lines = block.split("\n")
        if indent:
            updated = ["    " + ln for ln in lines]
        else:
            updated = []
            for ln in lines:
                if ln.startswith("    "):
                    updated.append(ln[4:])
                elif ln.startswith("\t"):
                    updated.append(ln[1:])
                else:
                    updated.append(ln.lstrip(" "))
        new_block = "\n".join(updated)
        new_text = text[:line_start] + new_block + text[line_end:]
        buf._suppress_ending_sync = True
        try:
            buf.exit_selection()
            buf.text = new_text
            buf.line_endings.text = new_text
            buf.cursor_position = line_start + len(new_block)
        finally:
            buf._suppress_ending_sync = False

    def _file_text(self) -> StyleAndTextTuples:
        tree = self._file_tree
        fragments: StyleAndTextTuples = [("bold", _terminal_text(str(tree.cwd)) + "\n")]
        for entry in tree.entries:
            if entry.directory:
                base_style = "class:file.directory"
            elif entry.path.suffix.lower() == ".m":
                base_style = "class:file.matlab"
            else:
                base_style = "class:file.other"
            style = f"{base_style} class:file.selected".strip() if entry == tree.current else base_style
            name = ".." if entry.parent else _terminal_text(entry.path.name)
            if entry.directory and not entry.parent:
                mark = "▾ " if entry.path in tree.expanded else "▸ "
                fragments.append((style, "  " * entry.depth + mark, self._disclosure(entry)))
            else:
                fragments.append((style, "  " * (entry.depth + 1)))
            fragments.append((style, name, self._file_click(entry)))
            fragments.append(("", "\n"))
        if tree.error is not None:
            fragments.append(("", _terminal_text(tree.error) + "\n"))
        return fragments

    def _disclosure(
        self, entry: FileEntry
    ) -> Callable[[MouseEvent], NotImplementedType | None]:
        def click(event: MouseEvent) -> NotImplementedType | None:
            if event.event_type == MouseEventType.MOUSE_UP and event.button in (
                MouseButton.LEFT,
                MouseButton.NONE,
            ):
                self.app.layout.focus(self.files)
                self._last_file_click = None
                self._file_tree.toggle(entry)
                self.files.scroll_row = self._file_tree.selected + 1
                return None
            return NotImplemented

        return click

    def _file_click(
        self, entry: FileEntry
    ) -> Callable[[MouseEvent], NotImplementedType | None]:
        def click(event: MouseEvent) -> NotImplementedType | None:
            if event.event_type == MouseEventType.MOUSE_DOWN:
                self._pressed_file = entry if event.button == MouseButton.LEFT else None
                return None
            if event.event_type != MouseEventType.MOUSE_UP:
                return NotImplemented
            pressed = self._pressed_file
            self._pressed_file = None
            if pressed != entry or not self._file_tree.select(entry):
                self._last_file_click = None
                return None
            self.app.layout.focus(self.files)
            self.files.scroll_row = self._file_tree.selected + 1
            now = time.monotonic()
            last = self._last_file_click
            if last is not None and last[0] == entry and now - last[1] <= 0.35:
                self._last_file_click = None
                self._activate_file(entry)
            else:
                self._last_file_click = (entry, now)
            return None

        return click

    def _activate_file(self, entry: FileEntry) -> None:
        if self._prompt_message != ">> " or self._pending_confirm is not None:
            return
        if entry.directory:
            path = str(entry.path).replace("'", "''")
            self._submit(f"cd('{path}');")
        else:
            self._submit(f'.open "{entry.path}"')

    def _workspace_text_fragments(self) -> StyleAndTextTuples:
        if not self._variables:
            return [("class:workspace.meta", _terminal_text(self._workspace_status))]

        width = self._sidebar_width() - 3  # Frame and scrollbar.
        names = [_terminal_text(var.name) for var in self._variables]
        types = [
            _terminal_text(f"{'×'.join(map(str, var.shape))} {var.kind}") for var in self._variables
        ]
        name_w = min(max(4, width // 3), max(4, max(map(get_cwidth, names))))
        meta_w = min(width - name_w - 7, max(4, max(map(get_cwidth, types))))
        value_w = width - name_w - meta_w - 2

        def column(text: str, size: int) -> str:
            visible = _fit_cells(text, size)
            return visible + " " * (size - get_cwidth(visible))

        fragments: StyleAndTextTuples = [
            ("class:workspace.header", f"{column('Name', name_w)} {column('Type', meta_w)} Value\n")
        ]
        for idx, (var, name, meta) in enumerate(zip(self._variables, names, types, strict=True)):
            selected = idx == self._workspace_selected
            handler = self._var_click(var)
            n_style = "class:workspace.selected" if selected else "class:workspace.name"
            m_style = "class:workspace.selected" if selected else "class:workspace.meta"
            p_style = "class:workspace.selected" if selected else "class:workspace.value"
            fragments.append((n_style, column(name, name_w) + " ", handler))
            fragments.append((m_style, column(meta, meta_w) + " ", handler))
            fragments.append(
                (p_style, column(_terminal_text(var.preview), value_w), handler)
            )
            fragments.append(("", "\n"))
        return fragments

    def _var_click(
        self, var: WorkspaceVariable
    ) -> Callable[[MouseEvent], NotImplementedType | None]:
        def click(event: MouseEvent) -> NotImplementedType | None:
            if event.event_type == MouseEventType.MOUSE_DOWN:
                self._pressed_var = var.name if event.button == MouseButton.LEFT else None
                return None
            if event.event_type != MouseEventType.MOUSE_UP:
                return NotImplemented
            pressed = self._pressed_var
            self._pressed_var = None
            names = [item.name for item in self._variables]
            if pressed != var.name or var.name not in names:
                self._last_var_click = None
                return None
            self._workspace_selected = names.index(var.name)
            self.workspace_control.scroll_row = self._workspace_selected + 1
            self.app.layout.focus(self.workspace_control)
            now = time.monotonic()
            last = self._last_var_click
            if last is not None and last[0] == var.name and now - last[1] <= 0.35:
                self._last_var_click = None
                self._activate_variable(var)
            else:
                self._last_var_click = (var.name, now)
            return None

        return click

    def _activate_variable(self, var: WorkspaceVariable) -> None:
        if (
            self._prompt_message != ">> "
            or self._pending_confirm is not None
            or not self._awaiting
            or self._stop.is_set()
        ):
            return
        self._awaiting = False
        self._cancel.clear()
        self._transcript_follow = True
        self._scroll_transcript_to_bottom()
        self._queue_output(self._prompt_message, "class:command.prompt")
        self._queue_output(f"disp({var.name})", "command")
        self._inputs.put(_InspectVariableRequest(var.name))

    def _editor_pane_title(self) -> StyleAndTextTuples:
        doc = self._editor_doc
        if doc is None:
            return [("", "Editor", self._mouse_action(self._focus_editor))]
        prefix = "● " if self.is_editor_dirty else ""
        return [("", f"{prefix}Editor", self._mouse_action(self._focus_editor))]

    def _editor_toolbar_text(self) -> StyleAndTextTuples:
        doc = self._editor_doc
        if doc is None:
            return [("class:toolbar", "")]

        save_style = "class:button.primary" if self.is_editor_dirty else "class:button"
        save_label = " ● Save " if self.is_editor_dirty else " Save "
        find_style = "class:button.primary" if self._search_active else "class:button"
        menu_style = "class:button.primary" if self._editor_menu_open else "class:button"
        fragments: StyleAndTextTuples = [
            (save_style, save_label, self._mouse_action(self._save_editor)),
            ("class:toolbar", " "),
            (find_style, " Find ", self._mouse_action(lambda: self._open_search(self.app))),
            ("class:toolbar", " "),
            (menu_style, " Edit ▾ ", self._mouse_action(self._toggle_editor_menu)),
            ("class:toolbar", " "),
            ("class:button", " Close ", self._mouse_action(self._request_close_editor)),
        ]

        width = max(1, self.app.output.get_size().columns - self._sidebar_width() - 2)
        used = sum(get_cwidth(fragment[1]) for fragment in fragments)
        remaining = width - used
        if remaining > 3:
            filename = _terminal_text(doc.path.name)
            meta = f" · {doc.encoding} · {doc.newline_label}"
            if get_cwidth(filename) + get_cwidth(meta) + 2 <= remaining:
                pad = remaining - get_cwidth(filename) - get_cwidth(meta) - 1
                fragments.append(("class:toolbar", " " * max(1, pad)))
                fragments.append(("class:editor.filename", filename, self._mouse_action(self._focus_editor)))
                fragments.append(("class:editor.meta", meta + " "))
            else:
                fitted = _fit_cells(filename, remaining - 2)
                pad = max(1, remaining - get_cwidth(fitted) - 1)
                fragments.append(("class:toolbar", " " * pad))
                fragments.append(("class:editor.filename", fitted + " ", self._mouse_action(self._focus_editor)))
        return fragments

    def _mouse_action(
        self, action: Callable[[], object], *, during_confirmation: bool = False
    ) -> Callable[[MouseEvent], NotImplementedType | None]:
        def click(event: MouseEvent) -> NotImplementedType | None:
            if event.event_type == MouseEventType.MOUSE_UP and event.button in (
                MouseButton.LEFT, MouseButton.NONE,
            ):
                if during_confirmation or self._pending_confirm is None:
                    action()
                    self.app.invalidate()
                return None
            return NotImplemented

        return click

    def _editor_button(
        self, label: str, action: Callable[[], object], *, style: str = "class:button"
    ) -> tuple[str, str, Callable[[MouseEvent], NotImplementedType | None]]:
        return style, label, self._mouse_action(action)

    def _toggle_editor_menu(self) -> None:
        if self._search_active:
            self._close_search()
        if self._goto_active:
            self._close_goto_line()
        self._focus_editor()
        self._editor_menu_open = not self._editor_menu_open

    def _editor_menu_text(self) -> StyleAndTextTuples:
        fragments: StyleAndTextTuples = []
        width = max(20, self.app.output.get_size().columns - self._sidebar_width() - 4)
        used = 0
        for label, _, action, save_undo in self._editor_actions:
            text = f" {label} "
            text_cells = get_cwidth(text)
            sep_cells = 1 if used else 0
            if used + sep_cells + text_cells > width and used:
                fragments.append(("class:editor.menu", "\n"))
                used = 0
            elif used:
                fragments.append(("class:editor.menu", " "))
                used += 1
            fragments.append((
                "class:editor.menu.button", text,
                self._mouse_action(
                    lambda action=action, save_undo=save_undo: self._perform_editor_action(
                        action, save_undo
                    )
                ),
            ))
            used += text_cells
        return fragments

    def _editor_search_buttons(self) -> StyleAndTextTuples:
        return [
            ("class:search-toolbar", " "),
            self._editor_button(" Next ", lambda: self._apply_editor_search(include_current=False, direction=SearchDirection.FORWARD)),
            ("class:search-toolbar", " "),
            self._editor_button(" Prev ", lambda: self._apply_editor_search(include_current=False, direction=SearchDirection.BACKWARD)),
            ("class:search-toolbar", " "),
            self._editor_button(" × ", self._close_search),
        ]

    def _editor_goto_buttons(self) -> StyleAndTextTuples:
        return [
            ("class:goto-toolbar", " "),
            self._editor_button(" Go ", self._apply_goto_line, style="class:button.primary"),
            ("class:goto-toolbar", " "),
            self._editor_button(" × ", self._close_goto_line),
        ]

    def _save_editor(self) -> bool:
        doc = self._editor_doc
        if doc is None:
            self.output_stream.write("No file is currently open in the Editor.\n")
            return False
        text = self.editor.text
        try:
            saved = write_text_file(
                doc, text, line_endings=self.editor.buffer.line_endings.endings
            )
            self._editor_doc = saved
            self.editor.buffer.line_endings.reset(saved.text, saved.line_endings)
        except (OSError, UnicodeEncodeError) as exc:
            self.error_stream.write(f"Failed to save {doc.path}: {exc}\n")
            self._set_flash(f"Save failed: {exc}")
            return False
        self._set_flash(f"Saved {doc.path.name}")
        return True

    def _close_editor_now(self) -> None:
        if self._search_active:
            self._close_search()
        if self._goto_active:
            self._close_goto_line()
        self._editor_doc = None
        self._editor_menu_open = False
        self.editor.buffer.reset(Document("", 0))
        if self._editor_focused():
            self._focus_command()
        self.app.invalidate()

    def _open_doc_now(self, doc: TextDocumentData) -> None:
        if self._search_active:
            self._close_search()
        if self._goto_active:
            self._close_goto_line()
        self._editor_menu_open = False
        self._editor_doc = doc
        raw_lexer = (
            PygmentsLexer(MatlabLexer, sync_from_start=True)
            if doc.path.suffix.lower() == ".m"
            else PygmentsLexer.from_filename(doc.path.name, sync_from_start=True)
        )
        self.editor.control.lexer = _BoundedEditorLexer(raw_lexer)
        self.editor.buffer.load_document(doc)
        self.app.editing_mode = EditingMode.EMACS
        self._focus_editor()
        self.app.invalidate()

    def _confirm_editor_change(self, activity: str, on_result: Callable[[str], None]) -> None:
        if self._pending_confirm is not None:
            on_result("cancel")
        elif self._editor_doc is not None and self.is_editor_dirty:
            self._editor_menu_open = False
            self._pending_confirm = _PendingConfirm(
                prompt=f"Save changes to {self._editor_doc.path.name} before {activity}?",
                on_result=on_result,
            )
            self.app.invalidate()
        else:
            on_result("proceed")

    def _resolve_confirm(self, decision: str) -> None:
        pending = self._pending_confirm
        if pending is None:
            return
        if decision == "save" and not self._save_editor():
            decision = "cancel"
        self._pending_confirm = None
        self.app.invalidate()
        pending.on_result("proceed" if decision in {"save", "discard"} else "cancel")

    def _confirm_bar_text(self) -> StyleAndTextTuples:
        pending = self._pending_confirm
        if pending is None:
            return []

        def choose(decision: str) -> None:
            if self._pending_confirm is pending:
                self._resolve_confirm(decision)

        return [
            item
            for idx, (decision, label) in enumerate(
                (("save", " Save (S) "), ("discard", " Discard (D) "), ("cancel", " Cancel (Esc) "))
            )
            for item in (
                *( [("class:confirm.bar", " ")] if idx else [] ),
                (
                    "class:confirm.action",
                    label,
                    self._mouse_action(
                        lambda decision=decision: choose(decision), during_confirmation=True
                    ),
                ),
            )
        ] + [("class:confirm.bar", "  " + _terminal_text(pending.prompt))]

    def _request_close_editor(self, finish: Callable[[str], None] | None = None) -> None:
        def close(decision: str) -> None:
            if decision == "proceed" and self._editor_doc is not None:
                self._close_editor_now()
            if finish is not None:
                finish(decision)

        self._confirm_editor_change("closing", close)

    def _request_open_editor(self, path: Path, finish: Callable[[str], None]) -> None:
        if self._pending_confirm is not None:
            finish("cancel")
            return
        try:
            doc = self._editor_doc
            if doc is not None and path.resolve() == doc.path.resolve():
                self._focus_editor()
                finish("proceed")
                return
            if not path.is_file():
                raise ValueError(f"Expected an existing text file: {path}")
        except (OSError, RuntimeError, ValueError) as exc:
            self.error_stream.write(f"Cannot open file: {exc}\n")
            finish("cancel")
            return

        def open_file(decision: str) -> None:
            if decision == "proceed":
                try:
                    target = read_text_file(path)
                except (OSError, RuntimeError, ValueError) as exc:
                    self.error_stream.write(f"Cannot open file: {exc}\n")
                    decision = "cancel"
                else:
                    self._open_doc_now(target)
            finish(decision)

        self._confirm_editor_change(f"opening {path.name}", open_file)

    def _on_exit_confirmed(self, decision: str) -> None:
        if decision == "proceed":
            self._request_exit()

    def _await_editor_action(
        self, action: Callable[[Callable[[str], None]], None]
    ) -> bool:
        future: Future[str] = Future()
        completed = Event()
        future.add_done_callback(lambda _: completed.set())

        def run_action() -> None:
            try:
                action(future.set_result)
            except Exception as exc:
                if not future.done():
                    future.set_exception(exc)
                else:
                    raise

        self._schedule(run_action)
        while not completed.wait(_POLL_WAIT):
            if self._stop.is_set():
                return False
        return future.result() == "proceed"

    def confirm_exit(self) -> bool:
        """Prompt to save/discard unsaved Editor changes before leaving (worker thread)."""
        return self._await_editor_action(lambda finish: self._confirm_editor_change("exiting", finish))

    def handle_meta_command(self, line: str, cwd: Path) -> bool:
        words = line.strip().split(maxsplit=1)
        command = words[0].lower()
        if command == ".save":
            if len(words) != 1:
                self.output_stream.write("Usage: .save\n")
                return True
            self._await_editor_action(
                lambda finish: finish(
                    "proceed" if self._pending_confirm is None and self._save_editor() else "cancel"
                )
            )
            return True

        if command == ".close":
            if len(words) != 1:
                self.output_stream.write("Usage: .close\n")
                return True
            self._await_editor_action(self._request_close_editor)
            return True

        if command == ".open":
            if len(words) == 1:
                self.output_stream.write("Usage: .open <path-to-file>\n")
                return True
            name = words[1].strip()
            if len(name) >= 2 and name[0] in {"'", '"'} and name[0] == name[-1]:
                name = name[1:-1]
            try:
                path = cwd / Path(name).expanduser()
            except (OSError, RuntimeError, ValueError) as exc:
                self.error_stream.write(f"Cannot open file: {exc}\n")
                return True
            self._await_editor_action(lambda finish: self._request_open_editor(path, finish))
            return True

        return False

    def write_help(self) -> None:
        self.output_stream.write(
            "Panel commands:\n"
            "  .open <path>     Open an existing text file in the Editor Pane\n"
            "  .save            Save changes in the Editor Pane\n"
            "  .close           Close the Editor Pane\n"
            "Tips: Click any pane to focus; narrow sidebar switches via Files | Workspace tabs.\n"
            "  Files: Double-click to open a file or change folders. Click a folder arrow to expand.\n"
            "  Workspace: Double-click to inspect a variable.\n"
            "  Editor: Save, Find, Edit and Close buttons are clickable. Esc returns to Command.\n"
            "          Ctrl+S save, Ctrl+Q/W close, Ctrl+K cut line, Ctrl+D duplicate, Alt+/ comment,\n"
            "          Alt+Up/Down move line, Ctrl+F/N/P find/next/prev, Ctrl+L go to line.\n"
            "  Command: Tab completes, Alt+Enter adds a line, Ctrl+R searches command history.\n"
            "           PageUp/PageDown scrolls output. Ctrl+C or Interrupt cancels MATLAB.\n"
        )


def run_tui(
    *,
    backend: SessionBackend,
    installation: MatlabInstallation,
    cwd: Path,
    data_location: DataLocation,
    config_store: ConfigStore,
    config: AppConfig,
    no_figure: bool,
    attach_name: str | None,
    sync_cwd_on_attach: bool,
    startup_warnings: Sequence[str] = (),
) -> int:
    panels = TerminalPanels(
        cwd=cwd,
        history_path=data_location.history_path,
        editing_mode=config.ui.editing_mode,
        installation=installation,
        appearance_mode=config.ui.appearance,
        on_appearance_change=config_store.update_appearance,
    )
    for warning in startup_warnings:
        panels.status_stream.write(f"{warning}\n")
    return panels.run(
        lambda: run_repl(
            backend=backend,
            installation=installation,
            cwd=cwd,
            panels=panels,
            no_figure=no_figure,
            attach_name=attach_name,
            sync_cwd_on_attach=sync_cwd_on_attach,
            data_location=data_location,
        )
    )
