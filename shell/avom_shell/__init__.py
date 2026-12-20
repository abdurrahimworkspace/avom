"""AVOM Shell v0.1 — Adaptive Desktop, Theme Engine, and Prompt-to-Theme package."""

from .layout import LayoutMode, LayoutModeController, ShellWindow, windows_overlap
from .prompt_theme import (
    PromptThemeRejectedError,
    PromptThemeResult,
    PromptThemeTranslator,
)
from .theme import (
    DEFAULT_PRESET_ID,
    ThemeEngine,
    ThemePalette,
    auto_foreground_for,
    contrast_ratio,
    validate_hex_color,
)
from .topbar import ShellTelemetry, build_topbar_summary, render_desktop_preview_svg

__all__ = [
    "DEFAULT_PRESET_ID",
    "LayoutMode",
    "LayoutModeController",
    "PromptThemeRejectedError",
    "PromptThemeResult",
    "PromptThemeTranslator",
    "ShellTelemetry",
    "ShellWindow",
    "ThemeEngine",
    "ThemePalette",
    "auto_foreground_for",
    "build_topbar_summary",
    "contrast_ratio",
    "render_desktop_preview_svg",
    "validate_hex_color",
    "windows_overlap",
]
