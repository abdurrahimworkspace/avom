"""AVOM Shell Top Bar telemetry and full desktop SVG preview renderer (AVOM-48)."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any
from xml.sax.saxutils import escape

from .layout import LayoutModeController, ShellWindow
from .theme import MICRO_CREST_PATHS, ThemePalette


@dataclass(frozen=True)
class ShellTelemetry:
    """Live security, memory, and GUI broker indicators shown in the AVOM Shell bar."""

    guard_taints: str = "CLEAN"
    guard_audit_valid: bool = True
    core_mem_used_pct: float = 6.4
    core_ai_state: str = "LOCAL:READY"
    broker_backend: str = "wayland-shim"
    l3_gate_armed: bool = True
    active_mode: str = "ai_flow"
    theme_name: str = "astral-violet"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def build_topbar_summary(palette: ThemePalette, telemetry: ShellTelemetry) -> dict[str, Any]:
    """Return structured status pills for Wayland top bar adapters."""
    guard_color = palette.guard_safe if telemetry.guard_taints == "CLEAN" and telemetry.guard_audit_valid else palette.guard_deny
    return {
        "brand": "AVOM",
        "logo_tier": "continuum-micro",
        "mode_label": telemetry.active_mode.upper().replace("_", " "),
        "theme": palette.name,
        "accent": palette.accent,
        "guard_badge": f"GUARD: {telemetry.guard_taints}",
        "guard_color": guard_color,
        "core_badge": f"CORE: {telemetry.core_ai_state} · RAM {telemetry.core_mem_used_pct:.1f}%",
        "broker_badge": f"BROKER: {telemetry.broker_backend} · L3 {'ARMED' if telemetry.l3_gate_armed else 'OFF'}",
    }


def render_desktop_preview_svg(
    layout_ctrl: LayoutModeController,
    palette: ThemePalette,
    telemetry: ShellTelemetry,
    preview_width: int = 1280,
    preview_height: int = 720,
) -> str:
    """Render an architectural vector mockup of AVOM Shell v0.1 at target screen layout."""
    sx = preview_width / layout_ctrl.screen_width
    sy = preview_height / layout_ctrl.screen_height
    bar_h = max(32, round(layout_ctrl.topbar_height * sy))
    summary = build_topbar_summary(palette, telemetry)
    windows: list[ShellWindow] = layout_ctrl.compute_layout()

    lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{preview_width}" height="{preview_height}" viewBox="0 0 {preview_width} {preview_height}" fill="none">',
        f'<rect width="{preview_width}" height="{preview_height}" fill="{palette.surface}" />',
        # Top bar surface
        f'<rect x="0" y="0" width="{preview_width}" height="{bar_h}" fill="{palette.panel}" />',
        f'<line x1="0" y1="{bar_h}" x2="{preview_width}" y2="{bar_h}" stroke="{palette.border}" stroke-width="1" />',
        # Official Varian C Micro Continuum Gate emblem in top bar (scaled cleanly)
        f'<g transform="translate(14 {max(6, (bar_h - 18) // 2)}) scale(0.03515625)">'
        f'<path d="M96 224 L256 64 L416 224 H368 L256 112 L144 224 Z" fill="{palette.text}" />'
        f'<path d="M96 288 H144 L256 400 L368 288 H416 L256 448 Z" fill="{palette.text}" />'
        f'<line x1="158" y1="256" x2="354" y2="256" stroke="{palette.accent}" stroke-width="12" stroke-linecap="round" />'
        f'<g transform="translate(256 256)" fill="{palette.accent}">{MICRO_CREST_PATHS}</g>'
        f"</g>",
        f'<text x="40" y="{bar_h // 2 + 4}" fill="{palette.text}" font-family="Space Grotesk, Inter, sans-serif" font-size="13" font-weight="700" letter-spacing="3">AVOM</text>',
        f'<rect x="108" y="{(bar_h - 20) // 2}" width="92" height="20" rx="10" fill="{palette.surface}" stroke="{palette.border}" stroke-width="1" />',
        f'<text x="154" y="{bar_h // 2 + 4}" text-anchor="middle" fill="{palette.accent}" font-family="Inter, sans-serif" font-size="11" font-weight="600">{escape(summary["mode_label"])}</text>',
        # Telemetry pills on right
        f'<text x="{preview_width - 18}" y="{bar_h // 2 + 4}" text-anchor="end" fill="{palette.muted}" font-family="JetBrains Mono, monospace" font-size="11">'
        f'{escape(summary["guard_badge"])}  |  {escape(summary["core_badge"])}  |  {escape(telemetry.theme_name)}</text>',
    ]

    for w in windows:
        wx = round(w.x * sx)
        wy = round(w.y * sy)
        ww = max(80, round(w.w * sx))
        wh = max(60, round(w.h * sy))
        border_col = palette.accent if (w.focused or w.role != "APP") else palette.border
        stroke_w = "2" if w.focused else "1"
        badge = "AI SANDBOX" if w.role != "APP" else ("SANDBOXED" if w.sandboxed else "HOST")
        lines.extend(
            [
                f'<rect x="{wx}" y="{wy}" width="{ww}" height="{wh}" rx="10" fill="{palette.panel}" stroke="{border_col}" stroke-width="{stroke_w}" />',
                f'<rect x="{wx}" y="{wy}" width="{ww}" height="28" rx="10" fill="{palette.surface}" />',
                f'<line x1="{wx}" y1="{wy + 28}" x2="{wx + ww}" y2="{wy + 28}" stroke="{palette.border}" stroke-width="1" />',
                f'<text x="{wx + 12}" y="{wy + 18}" fill="{palette.text}" font-family="Inter, sans-serif" font-size="12" font-weight="600">{escape(w.title)}</text>',
                f'<text x="{wx + ww - 12}" y="{wy + 18}" text-anchor="end" fill="{palette.accent}" font-family="JetBrains Mono, monospace" font-size="10">{escape(badge)}</text>',
                f'<text x="{wx + 16}" y="{wy + 54}" fill="{palette.muted}" font-family="JetBrains Mono, monospace" font-size="11">app={escape(w.app_id)} · role={escape(w.role)} · {w.w}x{w.h}</text>',
            ]
        )

    lines.append("</svg>")
    return "\n".join(lines)
