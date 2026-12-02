"""Lightweight cross-platform system clipboard bridge for prompt_toolkit."""

from __future__ import annotations

import ctypes
import logging
import platform
import shutil
import subprocess
import time
from ctypes import wintypes

from prompt_toolkit.clipboard import ClipboardData, InMemoryClipboard

logger = logging.getLogger(__name__)

_CF_UNICODETEXT = 13
_GMEM_MOVEABLE = 0x0002
_HWND_MESSAGE = -3


def _win_read_clipboard() -> str | None:
    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32
    user32.OpenClipboard.argtypes = [wintypes.HWND]
    user32.OpenClipboard.restype = wintypes.BOOL
    user32.GetClipboardData.argtypes = [wintypes.UINT]
    user32.GetClipboardData.restype = wintypes.HANDLE
    user32.CloseClipboard.argtypes = []
    user32.CloseClipboard.restype = wintypes.BOOL
    kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalLock.restype = ctypes.c_void_p
    kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalUnlock.restype = wintypes.BOOL

    if not user32.OpenClipboard(None):
        return None
    try:
        handle = user32.GetClipboardData(_CF_UNICODETEXT)
        if not handle:
            return None
        locked = kernel32.GlobalLock(handle)
        if not locked:
            return None
        try:
            return ctypes.wstring_at(locked)
        finally:
            kernel32.GlobalUnlock(handle)
    finally:
        user32.CloseClipboard()


def _win_write_clipboard(text: str) -> bool:
    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32
    user32.OpenClipboard.argtypes = [wintypes.HWND]
    user32.OpenClipboard.restype = wintypes.BOOL
    user32.EmptyClipboard.argtypes = []
    user32.EmptyClipboard.restype = wintypes.BOOL
    user32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
    user32.SetClipboardData.restype = wintypes.HANDLE
    user32.CloseClipboard.argtypes = []
    user32.CloseClipboard.restype = wintypes.BOOL
    user32.CreateWindowExW.argtypes = [
        wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
        ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
        wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, ctypes.c_void_p,
    ]
    user32.CreateWindowExW.restype = wintypes.HWND
    user32.DestroyWindow.argtypes = [wintypes.HWND]
    user32.DestroyWindow.restype = wintypes.BOOL
    kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
    kernel32.GlobalAlloc.restype = wintypes.HGLOBAL
    kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalLock.restype = ctypes.c_void_p
    kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalUnlock.restype = wintypes.BOOL
    kernel32.GlobalFree.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalFree.restype = wintypes.HGLOBAL

    encoded = text.replace("\r\n", "\n").replace("\n", "\r\n").encode("utf-16-le") + b"\x00\x00"
    hmem = kernel32.GlobalAlloc(_GMEM_MOVEABLE, len(encoded))
    if not hmem:
        return False
    try:
        locked = kernel32.GlobalLock(hmem)
        if not locked:
            return False
        try:
            ctypes.memmove(locked, encoded, len(encoded))
        finally:
            kernel32.GlobalUnlock(hmem)

        # A message-only window gives the clipboard an owner even in a pseudoconsole.
        owner = user32.CreateWindowExW(
            0, "STATIC", "", 0, 0, 0, 0, 0, _HWND_MESSAGE, None, None, None
        )
        if not owner:
            return False
        try:
            for attempt in range(4):
                if user32.OpenClipboard(owner):
                    break
                if attempt < 3:
                    time.sleep(0.01)
            else:
                return False
            try:
                if not user32.EmptyClipboard() or not user32.SetClipboardData(
                    _CF_UNICODETEXT, hmem
                ):
                    return False
                hmem = None  # ownership transferred to clipboard
                return True
            finally:
                user32.CloseClipboard()
        finally:
            user32.DestroyWindow(owner)
    finally:
        if hmem:
            kernel32.GlobalFree(hmem)


class SystemClipboard(InMemoryClipboard):
    """In-memory clipboard backed by best-effort OS clipboard synchronization."""

    def __init__(self) -> None:
        super().__init__()
        self.last_write_succeeded: bool | None = None
        self._failed_windows_sequence: int | None = None
        self._written_windows_sequence: int | None = None
        self._written_text: str | None = None

    def set_data(self, data: ClipboardData) -> None:
        super().set_data(data)
        self._written_text = data.text
        self.last_write_succeeded = self._write_os(data.text)
        if platform.system() == "Windows":
            seq = self._windows_sequence()
            if self.last_write_succeeded:
                self._written_windows_sequence = seq
                self._failed_windows_sequence = None
            else:
                self._written_windows_sequence = None
                self._failed_windows_sequence = seq

    def matches_last_set(self, data: ClipboardData) -> bool:
        """Return True only if `data` matches the most recent write through this clipboard."""
        if self.last_write_succeeded is False:
            return data is super().get_data()
        if platform.system() == "Windows":
            return (
                self._written_windows_sequence is not None
                and self._windows_sequence() == self._written_windows_sequence
            )
        return self._written_text is not None and data.text == self._written_text

    def get_data(self) -> ClipboardData:
        if self.last_write_succeeded is False:
            if platform.system() != "Windows" or self._windows_sequence() == self._failed_windows_sequence:
                return super().get_data()
            self.last_write_succeeded = None
        os_text = self._read_os()
        if os_text is not None:
            return ClipboardData(os_text)
        return super().get_data()

    @staticmethod
    def _windows_sequence() -> int:
        sequence = ctypes.windll.user32.GetClipboardSequenceNumber
        sequence.argtypes = []
        sequence.restype = wintypes.DWORD
        return sequence()

    def _write_os(self, text: str) -> bool:
        system = platform.system()
        try:
            if system == "Windows":
                return _win_write_clipboard(text)
            elif system == "Darwin":
                if shutil.which("pbcopy"):
                    return subprocess.run(
                        ["pbcopy"], input=text.encode("utf-8"), timeout=1, check=False
                    ).returncode == 0
            else:
                for cmd in (["wl-copy"], ["xclip", "-selection", "clipboard"]):
                    if shutil.which(cmd[0]):
                        result = subprocess.run(
                            cmd, input=text.encode("utf-8"), timeout=1, check=False
                        )
                        if result.returncode == 0:
                            return True
        except Exception as exc:
            logger.warning("System clipboard write failed (%s): %s", system, exc)
            return False
        return False

    def _read_os(self) -> str | None:
        system = platform.system()
        try:
            if system == "Windows":
                return _win_read_clipboard()
            if system == "Darwin" and shutil.which("pbpaste"):
                res = subprocess.run(
                    ["pbpaste"], capture_output=True, timeout=1, check=False
                )
                return res.stdout.decode("utf-8") if res.returncode == 0 else None
            for cmd in (["wl-paste", "--no-newline"], ["xclip", "-o", "-selection", "clipboard"]):
                if shutil.which(cmd[0]):
                    res = subprocess.run(
                        cmd, capture_output=True, timeout=1, check=False
                    )
                    if res.returncode == 0:
                        return res.stdout.decode("utf-8")
        except Exception as exc:
            logger.warning("System clipboard read failed (%s): %s", system, exc)
            return None
        return None
