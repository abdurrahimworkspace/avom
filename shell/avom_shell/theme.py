"""User Custom Color & Theme Engine + Official Continuum Gate Branding (AVOM-45)."""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

HEX_COLOR_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")
DEFAULT_PRESET_ID = "astral-violet"

CREST_PATHS = (
    '<path d="M0 -34 L7.5 -21 L4.4 -15.5 L2 -5 L0 0 L-2 -5 L-4.4 -15.5 L-7.5 -21 Z" />'
    '<path d="M0 -34 L7.5 -21 L4.4 -15.5 L2 -5 L0 0 L-2 -5 L-4.4 -15.5 L-7.5 -21 Z" transform="rotate(60)" />'
    '<path d="M0 -34 L7.5 -21 L4.4 -15.5 L2 -5 L0 0 L-2 -5 L-4.4 -15.5 L-7.5 -21 Z" transform="rotate(120)" />'
    '<path d="M0 -34 L7.5 -21 L4.4 -15.5 L2 -5 L0 0 L-2 -5 L-4.4 -15.5 L-7.5 -21 Z" transform="rotate(180)" />'
    '<path d="M0 -34 L7.5 -21 L4.4 -15.5 L2 -5 L0 0 L-2 -5 L-4.4 -15.5 L-7.5 -21 Z" transform="rotate(240)" />'
    '<path d="M0 -34 L7.5 -21 L4.4 -15.5 L2 -5 L0 0 L-2 -5 L-4.4 -15.5 L-7.5 -21 Z" transform="rotate(300)" />'
    '<path d="M0 -16.5 L2.8 -10 L0 -5 L-2.8 -10 Z" transform="rotate(30)" />'
    '<path d="M0 -16.5 L2.8 -10 L0 -5 L-2.8 -10 Z" transform="rotate(90)" />'
    '<path d="M0 -16.5 L2.8 -10 L0 -5 L-2.8 -10 Z" transform="rotate(150)" />'
    '<path d="M0 -16.5 L2.8 -10 L0 -5 L-2.8 -10 Z" transform="rotate(210)" />'
    '<path d="M0 -16.5 L2.8 -10 L0 -5 L-2.8 -10 Z" transform="rotate(270)" />'
    '<path d="M0 -16.5 L2.8 -10 L0 -5 L-2.8 -10 Z" transform="rotate(330)" />'
    '<circle cx="0" cy="0" r="4.5" />'
)

MICRO_CREST_PATHS = (
    '<path d="M0 -42 L9 -14 L0 0 L-9 -14 Z" />'
    '<path d="M0 -42 L9 -14 L0 0 L-9 -14 Z" transform="rotate(60)" />'
    '<path d="M0 -42 L9 -14 L0 0 L-9 -14 Z" transform="rotate(120)" />'
    '<path d="M0 -42 L9 -14 L0 0 L-9 -14 Z" transform="rotate(180)" />'
    '<path d="M0 -42 L9 -14 L0 0 L-9 -14 Z" transform="rotate(240)" />'
    '<path d="M0 -42 L9 -14 L0 0 L-9 -14 Z" transform="rotate(300)" />'
    '<circle cx="0" cy="0" r="10" />'
)


def validate_hex_color(value: str) -> str:
    """Validate and normalize a #RRGGBB hex color string."""
    if not isinstance(value, str):
        raise ValueError("Color value must be a string")
    cleaned = value.strip()
    if not HEX_COLOR_RE.match(cleaned):
        raise ValueError(f"Invalid hex color '{value}': expected #RRGGBB")
    return cleaned.upper()


def _hex_to_rgb(hex_color: str) -> tuple[int, int, int]:
    norm = validate_hex_color(hex_color)
    return int(norm[1:3], 16), int(norm[3:5], 16), int(norm[5:7], 16)


def _rgb_to_hex(r: int, g: int, b: int) -> str:
    return f"#{max(0, min(255, r)):02X}{max(0, min(255, g)):02X}{max(0, min(255, b)):02X}"


def _blend_hex(hex_a: str, hex_b: str, t: float) -> str:
    ra, ga, ba = _hex_to_rgb(hex_a)
    rb, gb, bb = _hex_to_rgb(hex_b)
    return _rgb_to_hex(
        round(ra + (rb - ra) * t),
        round(ga + (gb - ga) * t),
        round(ba + (bb - ba) * t),
    )


def _rel_luminance(hex_color: str) -> float:
    r, g, b = _hex_to_rgb(hex_color)

    def _chan(c: int) -> float:
        s = c / 255.0
        return s / 12.92 if s <= 0.03928 else ((s + 0.055) / 1.055) ** 2.4

    return 0.2126 * _chan(r) + 0.7152 * _chan(g) + 0.0722 * _chan(b)


def contrast_ratio(hex_a: str, hex_b: str) -> float:
    """Compute WCAG 2.1 contrast ratio between two #RRGGBB colors."""
    la = _rel_luminance(hex_a)
    lb = _rel_luminance(hex_b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


def auto_foreground_for(bg_hex: str) -> str:
    """Return crisp Alabaster (#F5F5F3) or Obsidian (#090A0C) maximizing contrast."""
    bg = validate_hex_color(bg_hex)
    light_ink = "#F5F5F3"
    dark_ink = "#090A0C"
    return light_ink if contrast_ratio(light_ink, bg) >= contrast_ratio(dark_ink, bg) else dark_ink


@dataclass(frozen=True)
class ThemePalette:
    """Complete resolved AVOM Shell color & brand configuration."""

    name: str
    surface: str
    panel: str
    border: str
    text: str
    muted: str
    accent: str
    guard_safe: str = "#34D399"
    guard_attention: str = "#F59E0B"
    guard_deny: str = "#EF4444"
    logo_variant: str = "continuum-architectural"
    custom: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _default_tokens_path() -> Path:
    return Path(__file__).resolve().parents[2] / "design" / "brand" / "avom-tokens.tokens.json"


class ThemeEngine:
    """Manages preset & arbitrary user-custom themes anchored to AVOM brand tokens."""

    def __init__(self, tokens_path: str | Path | None = None) -> None:
        self.tokens_path = Path(tokens_path) if tokens_path else _default_tokens_path()
        self.raw_tokens = self._load_raw_tokens()
        self.presets = self._build_presets(self.raw_tokens)
        self.current: ThemePalette = self.presets[DEFAULT_PRESET_ID]

    def _load_raw_tokens(self) -> dict[str, Any]:
        if self.tokens_path.is_file():
            return json.loads(self.tokens_path.read_text(encoding="utf-8"))
        return {}

    def _tok(self, group: str, key: str, fallback: str) -> str:
        val = self.raw_tokens.get(group, {}).get(key, {}).get("$value", fallback)
        return validate_hex_color(val)

    def _build_presets(self, _raw: dict[str, Any]) -> dict[str, ThemePalette]:
        border = self._tok("border", "titanium", "#242830")
        text = self._tok("text", "primary", "#F5F5F3")
        muted = self._tok("text", "muted", "#8E95A2")
        ink = self._tok("text", "ink", "#090A0C")
        g_safe = self._tok("guard", "safe", "#34D399")
        g_att = self._tok("guard", "attention", "#F59E0B")
        g_deny = self._tok("guard", "deny", "#EF4444")

        return {
            "astral-violet": ThemePalette(
                name="astral-violet",
                surface=self._tok("surface", "abyssal-indigo", "#0A0B12"),
                panel="#131420",
                border=border,
                text=text,
                muted=muted,
                accent=self._tok("accent", "astral-violet", "#A78BFA"),
                guard_safe=g_safe,
                guard_attention=g_att,
                guard_deny=g_deny,
            ),
            "champagne-titanium": ThemePalette(
                name="champagne-titanium",
                surface=self._tok("surface", "obsidian", "#090A0C"),
                panel=self._tok("surface", "graphite", "#121418"),
                border=border,
                text=text,
                muted=muted,
                accent=self._tok("accent", "champagne-titanium", "#D4AF6A"),
                guard_safe=g_safe,
                guard_attention=g_att,
                guard_deny=g_deny,
            ),
            "glacier-frost": ThemePalette(
                name="glacier-frost",
                surface=self._tok("surface", "obsidian", "#090A0C"),
                panel=self._tok("surface", "graphite", "#121418"),
                border=border,
                text=text,
                muted=muted,
                accent=self._tok("accent", "glacier-frost", "#7DD3FC"),
                guard_safe=g_safe,
                guard_attention=g_att,
                guard_deny=g_deny,
            ),
            "pure-monolith": ThemePalette(
                name="pure-monolith",
                surface=self._tok("surface", "obsidian", "#090A0C"),
                panel=self._tok("surface", "graphite", "#121418"),
                border=border,
                text=text,
                muted=muted,
                accent=self._tok("accent", "pure-monolith", "#F5F5F3"),
                guard_safe=g_safe,
                guard_attention=g_att,
                guard_deny=g_deny,
            ),
            "sovereign-emerald": ThemePalette(
                name="sovereign-emerald",
                surface=self._tok("surface", "midnight-slate", "#0B1012"),
                panel="#11191C",
                border=border,
                text=text,
                muted=muted,
                accent=self._tok("accent", "sovereign-emerald", "#34D399"),
                guard_safe=g_safe,
                guard_attention=g_att,
                guard_deny=g_deny,
            ),
            "bronze-copper": ThemePalette(
                name="bronze-copper",
                surface=self._tok("surface", "deep-carbon", "#0E0C0B"),
                panel="#171311",
                border=border,
                text=text,
                muted=muted,
                accent=self._tok("accent", "bronze-copper", "#D98A5C"),
                guard_safe=g_safe,
                guard_attention=g_att,
                guard_deny=g_deny,
            ),
            "alabaster-light": ThemePalette(
                name="alabaster-light",
                surface=self._tok("surface", "alabaster", "#F5F5F3"),
                panel="#FFFFFF",
                border="#D4D4D8",
                text=ink,
                muted="#52525B",
                accent="#6D28D9",
                guard_safe="#059669",
                guard_attention="#D97706",
                guard_deny="#DC2626",
            ),
        }

    def list_presets(self) -> list[str]:
        return list(self.presets.keys())

    def apply_preset(self, preset_id: str) -> ThemePalette:
        key = preset_id.strip().lower()
        if key not in self.presets:
            raise KeyError(f"Unknown theme preset '{preset_id}'. Available: {', '.join(self.presets)}")
        self.current = self.presets[key]
        return self.current

    def set_custom_theme(
        self,
        accent_hex: str,
        surface_hex: str | None = None,
        panel_hex: str | None = None,
        text_hex: str | None = None,
        name: str = "custom",
    ) -> ThemePalette:
        """Apply an arbitrary user-chosen #RRGGBB color palette cleanly."""
        accent = validate_hex_color(accent_hex)
        surface = validate_hex_color(surface_hex) if surface_hex is not None else self.presets[DEFAULT_PRESET_ID].surface

        if text_hex is not None:
            text = validate_hex_color(text_hex)
            ratio = contrast_ratio(text, surface)
            if ratio < 4.5:
                raise ValueError(
                    f"Custom text {text} against surface {surface} fails WCAG AA contrast ({ratio:.2f} < 4.5)"
                )
        else:
            text = auto_foreground_for(surface)

        is_dark = _rel_luminance(surface) < 0.5
        if panel_hex is not None:
            panel = validate_hex_color(panel_hex)
        else:
            panel = _blend_hex(surface, "#FFFFFF" if is_dark else "#E4E4E7", 0.06 if is_dark else 0.5)

        border = _blend_hex(surface, text, 0.16)
        muted = _blend_hex(surface, text, 0.58)
        base_guards = self.presets[DEFAULT_PRESET_ID]

        self.current = ThemePalette(
            name=name.strip() or "custom",
            surface=surface,
            panel=panel,
            border=border,
            text=text,
            muted=muted,
            accent=accent,
            guard_safe=base_guards.guard_safe,
            guard_attention=base_guards.guard_attention,
            guard_deny=base_guards.guard_deny,
            custom=True,
        )
        return self.current

    def export_css_variables(self) -> str:
        """Render W3C-aligned CSS variables for GTK / Quickshell / Waybar."""
        p = self.current
        return "\n".join(
            [
                f"/* AVOM Shell Theme: {p.name} */",
                ":root {",
                f"  --avom-surface: {p.surface};",
                f"  --avom-panel: {p.panel};",
                f"  --avom-border: {p.border};",
                f"  --avom-text: {p.text};",
                f"  --avom-muted: {p.muted};",
                f"  --avom-accent: {p.accent};",
                f"  --avom-guard-safe: {p.guard_safe};",
                f"  --avom-guard-attention: {p.guard_attention};",
                f"  --avom-guard-deny: {p.guard_deny};",
                "}",
            ]
        )

    def export_hyprland_conf(self) -> str:
        """Render declarative Wayland compositor border/background configuration."""
        p = self.current
        acc = p.accent.lstrip("#").lower()
        brd = p.border.lstrip("#").lower()
        surf = p.surface.lstrip("#").lower()
        return "\n".join(
            [
                f"# AVOM Shell Declarative Theme ({p.name})",
                f"$avom_accent = rgb({acc})",
                f"$avom_border_inactive = rgb({brd})",
                f"$avom_surface = rgb({surf})",
                "",
                "general {",
                "    gaps_in = 6",
                "    gaps_out = 12",
                "    border_size = 2",
                "    col.active_border = $avom_accent",
                "    col.inactive_border = $avom_border_inactive",
                "}",
            ]
        )

    def render_branded_logo_svg(self, tier: str = "architectural", size: int = 128) -> str:
        """Return official Continuum Gate SVG tinted dynamically with active theme colors."""
        p = self.current
        t = tier.strip().lower()
        if t == "micro":
            return (
                f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" viewBox="0 0 512 512" fill="none">'
                f'<path d="M96 224 L256 64 L416 224 H368 L256 112 L144 224 Z" fill="{p.text}" />'
                f'<path d="M96 288 H144 L256 400 L368 288 H416 L256 448 Z" fill="{p.text}" />'
                f'<line x1="158" y1="256" x2="354" y2="256" stroke="{p.accent}" stroke-width="12" stroke-linecap="round" />'
                f'<g transform="translate(256 256)" fill="{p.accent}">{MICRO_CREST_PATHS}</g>'
                f"</svg>"
            )
        if t == "architectural":
            return (
                f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" viewBox="0 0 512 512" fill="none">'
                f'<path d="M100 232 L256 76 L412 232 H370 L256 118 L142 232 Z" fill="{p.text}" />'
                f'<path d="M100 280 H142 L256 394 L370 280 H412 L256 436 Z" fill="{p.text}" />'
                f'<line x1="164" y1="256" x2="348" y2="256" stroke="{p.accent}" stroke-width="5" stroke-linecap="round" />'
                f'<g transform="translate(256 256)" fill="{p.accent}">{CREST_PATHS}</g>'
                f"</svg>"
            )
        raise ValueError(f"Unsupported logo tier '{tier}'. Expected 'architectural' or 'micro'.")
