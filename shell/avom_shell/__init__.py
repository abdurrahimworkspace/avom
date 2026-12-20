"""AVOM Shell v0.1 — Adaptive Desktop, Theme Engine, and Prompt-to-Theme package."""

from .theme import (
    DEFAULT_PRESET_ID,
    ThemeEngine,
    ThemePalette,
    auto_foreground_for,
    contrast_ratio,
    validate_hex_color,
)

__all__ = [
    "DEFAULT_PRESET_ID",
    "ThemeEngine",
    "ThemePalette",
    "auto_foreground_for",
    "contrast_ratio",
    "validate_hex_color",
]
