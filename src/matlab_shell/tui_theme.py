"""Dual purple modern flat themes, OS appearance detection, and persistence."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from prompt_toolkit.output.color_depth import ColorDepth
from prompt_toolkit.styles import Style

ThemeMode = Literal["system", "light", "dark"]
THEME_MODES: tuple[ThemeMode, ...] = ("system", "light", "dark")


@dataclass(frozen=True)
class ThemePalette:
    """Semantic color tokens for the purple modern flat dual theme."""

    background: str
    surface: str
    panel: str
    entry_bg: str
    line: str
    foreground: str
    muted: str
    primary: str
    primary_hover: str
    accent: str
    success: str
    warning: str
    error: str
    button_fg: str
    selection_bg: str
    selection_fg: str


DARK_PALETTE = ThemePalette(
    background="#14121E",
    surface="#1E1A2E",
    panel="#2A2440",
    entry_bg="#1B1729",
    line="#3E355C",
    foreground="#F3F1FA",
    muted="#9E95BA",
    primary="#8B5CF6",
    primary_hover="#7C3AED",
    accent="#C4B5FD",
    success="#34D399",
    warning="#FBBF24",
    error="#F87171",
    button_fg="#FFFFFF",
    selection_bg="#5B21B6",
    selection_fg="#FFFFFF",
)

LIGHT_PALETTE = ThemePalette(
    background="#F7F6FC",
    surface="#ECE8F8",
    panel="#E3DCF5",
    entry_bg="#FFFFFF",
    line="#CFC6EA",
    foreground="#1E1833",
    muted="#6B6189",
    primary="#6D28D9",
    primary_hover="#5B21B6",
    accent="#5B21B6",
    success="#059669",
    warning="#B45309",
    error="#DC2626",
    button_fg="#FFFFFF",
    selection_bg="#DDD6FE",
    selection_fg="#1E1833",
)


def system_dark() -> bool:
    """Detect the OS appearance preference (defaults to True on Windows error, False on Unix error)."""
    try:
        if sys.platform == "win32":
            import winreg

            key_path = r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path) as key:
                value = winreg.QueryValueEx(key, "AppsUseLightTheme")[0]
                return isinstance(value, int) and value == 0
        command = (
            ["defaults", "read", "-g", "AppleInterfaceStyle"]
            if sys.platform == "darwin"
            else ["gsettings", "get", "org.gnome.desktop.interface", "color-scheme"]
        )
        result = subprocess.run(command, capture_output=True, text=True, timeout=1, check=False)
        return result.returncode == 0 and result.stdout.strip().strip("'").lower() in {
            "dark",
            "prefer-dark",
        }
    except (OSError, subprocess.SubprocessError):
        return sys.platform == "win32"


def next_theme_mode(mode: ThemeMode) -> ThemeMode:
    """Cycle appearance mode: system -> light -> dark -> system."""
    if mode == "system":
        return "light"
    if mode == "light":
        return "dark"
    return "system"


def theme_mode_label(mode: ThemeMode) -> str:
    """Return the compact user-facing label for the status bar toggle."""
    return {"system": "Auto", "light": "Light", "dark": "Dark"}[mode]


def load_appearance_mode(path: Path) -> ThemeMode | None:
    """Read persisted UI appearance preference from `appearance.json`."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError):
        return None
    if not isinstance(data, dict):
        return None
    mode = data.get("theme")
    if mode in THEME_MODES:
        return mode  # type: ignore[return-value]
    return None


def save_appearance_mode(path: Path, mode: ThemeMode) -> None:
    """Atomically write the selected appearance preference to `appearance.json`."""
    if mode not in THEME_MODES:
        raise ValueError(f"Unknown appearance mode: {mode}")
    path.parent.mkdir(parents=True, exist_ok=True)
    temp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=path.parent,
            delete=False,
        ) as file:
            temp_path = Path(file.name)
            json.dump({"theme": mode}, file)
            file.write("\n")
            file.flush()
        os.replace(temp_path, path)
    finally:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)


def resolve_is_dark(
    mode: ThemeMode,
    *,
    detect_dark: Callable[[], bool] = system_dark,
) -> bool:
    """Resolve whether the active palette should be dark."""
    if mode == "dark":
        return True
    if mode == "light":
        return False
    return bool(detect_dark())


def resolve_color_depth(env: Mapping[str, str] | None = None) -> ColorDepth | None:
    """Respect COLORTERM=truecolor/24bit without overriding NO_COLOR or PROMPT_TOOLKIT_COLOR_DEPTH."""
    env_map = os.environ if env is None else env
    if env_map.get("NO_COLOR") or env_map.get("PROMPT_TOOLKIT_COLOR_DEPTH"):
        return None
    if env_map.get("COLORTERM", "").strip().lower() in {"truecolor", "24bit"}:
        return ColorDepth.TRUE_COLOR
    return None


def _pygments_rules(dark: bool, p: ThemePalette) -> dict[str, str]:
    if dark:
        kw = "#C4B5FD"
        fn = "#60A5FA"
        builtin = "#38BDF8"
        string = "#34D399"
        number = "#FBBF24"
        escape = "#F472B6"
        op = "#E2DCF7"
        comment = "#9E95BA"
    else:
        kw = "#6D28D9"
        fn = "#1D4ED8"
        builtin = "#0369A1"
        string = "#047857"
        number = "#B45309"
        escape = "#BE185D"
        op = "#4338CA"
        comment = "#6B6189"

    return {
        "pygments.whitespace": "",
        "pygments.comment": f"italic {comment}",
        "pygments.comment.preproc": f"noitalic {number}",
        "pygments.keyword": f"bold {kw}",
        "pygments.keyword.constant": f"bold {number}",
        "pygments.keyword.declaration": f"bold {kw}",
        "pygments.keyword.namespace": f"bold {kw}",
        "pygments.keyword.pseudo": f"nobold {kw}",
        "pygments.keyword.reserved": f"bold {kw}",
        "pygments.keyword.type": f"nobold {builtin}",
        "pygments.operator": op,
        "pygments.operator.word": f"bold {kw}",
        "pygments.punctuation": p.foreground,
        "pygments.name": p.foreground,
        "pygments.name.builtin": builtin,
        "pygments.name.function": fn,
        "pygments.name.class": f"bold {fn}",
        "pygments.name.namespace": f"bold {fn}",
        "pygments.name.exception": f"bold {p.error}",
        "pygments.name.variable": p.foreground,
        "pygments.name.constant": number,
        "pygments.name.label": fn,
        "pygments.name.entity": p.muted,
        "pygments.name.attribute": builtin,
        "pygments.name.tag": f"bold {kw}",
        "pygments.name.decorator": fn,
        "pygments.literal.string": string,
        "pygments.literal.string.doc": f"italic {comment}",
        "pygments.literal.string.interpol": f"bold {escape}",
        "pygments.literal.string.escape": f"bold {escape}",
        "pygments.literal.string.regex": escape,
        "pygments.literal.string.symbol": string,
        "pygments.literal.string.other": string,
        "pygments.literal.number": number,
        "pygments.generic.heading": f"bold {kw}",
        "pygments.generic.subheading": f"bold {fn}",
        "pygments.generic.deleted": p.error,
        "pygments.generic.inserted": p.success,
        "pygments.generic.error": p.error,
        "pygments.generic.emph": "italic",
        "pygments.generic.strong": "bold",
        "pygments.generic.prompt": f"bold {p.primary}",
        "pygments.error": p.error,
    }


def build_tui_style(dark: bool) -> Style:
    """Construct the prompt_toolkit Style for dark or light mode."""
    p = DARK_PALETTE if dark else LIGHT_PALETTE
    title_focused = p.accent if dark else p.primary
    rules: dict[str, str] = {
        "": f"bg:{p.background} fg:{p.foreground}",
        "sidebar.body": f"bg:{p.background} fg:{p.foreground}",
        "editor.body": f"bg:{p.entry_bg} fg:{p.foreground}",
        "command.body": f"bg:{p.background} fg:{p.foreground}",
        "pane.border.focused": f"fg:{p.primary}",
        "pane.title.focused": f"fg:{title_focused} bold",
        "pane.border.unfocused": f"fg:{p.line}",
        "pane.title.unfocused": f"fg:{p.muted}",
        "toolbar": f"bg:{p.surface} fg:{p.foreground}",
        "button": f"bg:{p.panel} fg:{p.foreground}",
        "button.primary": f"bg:{p.primary} fg:{p.button_fg} bold",
        "button.danger": f"bg:{p.error} fg:{p.button_fg} bold",
        "button.warning": f"bg:{p.warning} fg:#14121E bold",
        "editor.menu": f"bg:{p.surface} fg:{p.foreground}",
        "editor.menu.button": f"bg:{p.panel} fg:{p.foreground}",
        "editor.meta": f"bg:{p.surface} fg:{p.muted}",
        "editor.filename": f"bg:{p.surface} fg:{p.foreground} bold",
        "editor.dirty": f"bg:{p.surface} fg:{p.warning} bold",
        "tab.active": f"bg:{p.primary} fg:{p.button_fg} bold",
        "tab.inactive": f"bg:{p.surface} fg:{p.muted}",
        "confirm.bar": f"bg:{p.warning} fg:#14121E bold",
        "confirm.action": f"bg:#14121E fg:{p.warning} bold",
        "search-toolbar": f"bg:{p.surface} fg:{p.foreground}",
        "search-toolbar.prompt": f"bg:{p.surface} fg:{title_focused} bold",
        "goto-toolbar": f"bg:{p.surface} fg:{p.foreground}",
        "goto-toolbar.prompt": f"bg:{p.surface} fg:{title_focused} bold",
        "line-number": f"bg:{p.entry_bg} fg:{p.muted}",
        "line-number.current": f"bg:{p.entry_bg} fg:{title_focused} bold",
        "scrollbar.background": f"bg:{p.surface}",
        "scrollbar.button": f"bg:{p.line}",
        "scrollbar.arrow": f"bg:{p.surface} fg:{p.muted}",
        "selected-text": f"bg:{p.selection_bg} fg:{p.selection_fg}",
        "search": f"bg:{p.warning} fg:#14121E",
        "search.current": f"bg:{p.primary} fg:{p.button_fg} bold",
        "completion-menu": f"bg:{p.surface} fg:{p.foreground}",
        "completion-menu.completion": f"bg:{p.surface} fg:{p.foreground}",
        "completion-menu.completion.current": f"bg:{p.primary} fg:{p.button_fg} bold",
        "completion-menu.meta.completion": f"bg:{p.surface} fg:{p.muted}",
        "completion-menu.meta.completion.current": f"bg:{p.primary_hover} fg:{p.button_fg}",
        "command.prompt": f"fg:{p.primary} bold",
        "command.continuation": f"fg:{p.muted} bold",
        "output.error": f"fg:{p.error}",
        "output.warning": f"fg:{p.warning}",
        "output.info": f"fg:{p.muted}",
        "file.cwd": f"fg:{title_focused} bold",
        "file.directory": f"fg:{title_focused} bold",
        "file.matlab": f"fg:{p.success}",
        "file.other": f"fg:{p.foreground}",
        "file.selected": f"bg:{p.panel} fg:{p.foreground} bold",
        "workspace.header": f"fg:{p.muted} bold",
        "workspace.name": f"fg:{p.foreground} bold",
        "workspace.meta": f"fg:{p.muted}",
        "workspace.value": f"fg:{p.success}",
        "workspace.selected": f"bg:{p.panel} fg:{p.foreground} bold",
        "status": f"bg:{p.surface} fg:{p.foreground}",
        "status.muted": f"bg:{p.surface} fg:{p.muted}",
        "status.badge.managed": f"bg:{p.primary} fg:{p.button_fg} bold",
        "status.badge.shared": f"bg:{p.success} fg:#14121E bold",
        "status.badge.busy": f"bg:{p.warning} fg:#14121E bold",
        "status.badge.editor": (
            f"bg:{p.accent} fg:#14121E bold" if dark else f"bg:{p.primary} fg:{p.button_fg} bold"
        ),
        "status.theme": f"bg:{p.panel} fg:{p.foreground}",
        "window-too-small": f"bg:{p.error} fg:{p.button_fg}",
    }
    rules.update(_pygments_rules(dark, p))
    return Style.from_dict(rules)
