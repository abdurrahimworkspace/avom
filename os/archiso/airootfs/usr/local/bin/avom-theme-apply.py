#!/usr/bin/env python3
"""
AVOM OS Live Theme Engine & Config Synchronizer.
Reads AVOM Shell ThemeEngine presets/PromptThemeTranslator and synchronizes
Waybar, SwayNC, nwg-dock-hyprland, Rofi, Kitty, Hyprpaper, and Hyprland live.
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

HEX_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")

FALLBACK_PRESETS: dict[str, dict[str, str]] = {
    "astral-violet": {
        "name": "astral-violet",
        "surface": "#0A0B12",
        "panel": "#131420",
        "border": "#242830",
        "text": "#F5F5F3",
        "muted": "#8E95A2",
        "accent": "#A78BFA",
    },
    "champagne-titanium": {
        "name": "champagne-titanium",
        "surface": "#090A0C",
        "panel": "#121418",
        "border": "#242830",
        "text": "#F5F5F3",
        "muted": "#8E95A2",
        "accent": "#D4AF6A",
    },
    "glacier-frost": {
        "name": "glacier-frost",
        "surface": "#090A0C",
        "panel": "#101720",
        "border": "#242830",
        "text": "#F5F5F3",
        "muted": "#8E95A2",
        "accent": "#7DD3FC",
    },
    "pure-monolith": {
        "name": "pure-monolith",
        "surface": "#090A0C",
        "panel": "#141519",
        "border": "#242830",
        "text": "#F5F5F3",
        "muted": "#8E95A2",
        "accent": "#F5F5F3",
    },
    "sovereign-emerald": {
        "name": "sovereign-emerald",
        "surface": "#0B1012",
        "panel": "#111A1D",
        "border": "#242830",
        "text": "#F5F5F3",
        "muted": "#8E95A2",
        "accent": "#34D399",
    },
    "bronze-copper": {
        "name": "bronze-copper",
        "surface": "#0E0C0B",
        "panel": "#191513",
        "border": "#242830",
        "text": "#F5F5F3",
        "muted": "#8E95A2",
        "accent": "#D98A5C",
    },
    "alabaster-light": {
        "name": "alabaster-light",
        "surface": "#F5F5F3",
        "panel": "#FFFFFF",
        "border": "#CBD5E1",
        "text": "#090A0C",
        "muted": "#475569",
        "accent": "#6D28D9",
    },
}

DEFAULT_WALLPAPERS: dict[str, str] = {
    "astral-violet": "/usr/share/backgrounds/avom/01-astral-horizon.png",
    "champagne-titanium": "/usr/share/backgrounds/avom/04-champagne-eclipse.png",
    "glacier-frost": "/usr/share/backgrounds/avom/03-glacier-nebula.png",
    "pure-monolith": "/usr/share/backgrounds/avom/02-obsidian-monolith.png",
    "sovereign-emerald": "/usr/share/backgrounds/avom/01-astral-horizon.png",
    "bronze-copper": "/usr/share/backgrounds/avom/04-champagne-eclipse.png",
    "alabaster-light": "/usr/share/backgrounds/avom/03-glacier-nebula.png",
}


def _try_import_avom_shell():
    try:
        candidates = ["/opt/avom/shell"]
        resolved_parents = Path(__file__).resolve().parents
        if len(resolved_parents) > 4:
            candidates.append(str(resolved_parents[4] / "shell"))
        for candidate in candidates:
            if os.path.isdir(candidate) and candidate not in sys.path:
                sys.path.insert(0, candidate)

        from avom_shell.prompt_theme import PromptThemeTranslator  # type: ignore
        from avom_shell.theme import ThemeEngine  # type: ignore

        token_candidates = ["/opt/avom/design/brand/avom-tokens.tokens.json"]
        if len(resolved_parents) > 4:
            token_candidates.append(str(resolved_parents[4] / "design" / "brand" / "avom-tokens.tokens.json"))
        tokens_file = next((tp for tp in token_candidates if os.path.isfile(tp)), None)
        eng = ThemeEngine(tokens_path=tokens_file)
        return eng, PromptThemeTranslator(eng)
    except Exception:
        return None, None


def _norm_hex(val: str) -> str:
    s = val.strip()
    if not HEX_RE.match(s):
        raise ValueError(f"Invalid hex color '{val}' (expected #RRGGBB)")
    return s.upper()


def _hex_rgba_css(hex_col: str, alpha: float) -> str:
    h = _norm_hex(hex_col).lstrip("#")
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return f"rgba({r}, {g}, {b}, {alpha:.2f})"


def _atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text.replace("\r\n", "\n"), encoding="utf-8", newline="\n")
    os.replace(tmp, path)


def _load_existing_state(state_path: Path) -> dict[str, Any]:
    if state_path.is_file():
        try:
            data = json.loads(state_path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
        except Exception:
            pass
    base = dict(FALLBACK_PRESETS["astral-violet"])
    return {
        **base,
        "radius": 12,
        "gaps": 8,
        "wallpaper": DEFAULT_WALLPAPERS["astral-violet"],
    }


def resolve_palette(args: argparse.Namespace, current: dict[str, Any]) -> dict[str, Any]:
    eng, translator = _try_import_avom_shell()
    resolved = dict(current)

    if args.prompt:
        if translator is not None:
            res = translator.apply_prompt(args.prompt)
            p = res.palette
            resolved.update(
                {
                    "name": p.name,
                    "surface": p.surface,
                    "panel": p.panel,
                    "border": p.border,
                    "text": p.text,
                    "muted": p.muted,
                    "accent": p.accent,
                    "matched_rule": res.matched_rule,
                }
            )
        else:
            raise RuntimeError("avom_shell.prompt_theme module not available for --prompt parsing")
    elif args.preset:
        preset_id = args.preset.strip().lower()
        if eng is not None and preset_id in eng.presets:
            p = eng.apply_preset(preset_id)
            resolved.update(
                {
                    "name": p.name,
                    "surface": p.surface,
                    "panel": p.panel,
                    "border": p.border,
                    "text": p.text,
                    "muted": p.muted,
                    "accent": p.accent,
                }
            )
        elif preset_id in FALLBACK_PRESETS:
            resolved.update(FALLBACK_PRESETS[preset_id])
        else:
            raise ValueError(f"Unknown preset '{preset_id}'. Valid: {', '.join(sorted(FALLBACK_PRESETS))}")
        if not args.wallpaper and preset_id in DEFAULT_WALLPAPERS:
            if os.path.isfile(DEFAULT_WALLPAPERS[preset_id]):
                resolved["wallpaper"] = DEFAULT_WALLPAPERS[preset_id]
    elif args.accent:
        accent_hex = _norm_hex(args.accent)
        surf_hex = _norm_hex(args.surface) if args.surface else resolved.get("surface", "#0A0B12")
        if eng is not None:
            p = eng.set_custom_theme(accent_hex=accent_hex, surface_hex=surf_hex, name=f"custom-{accent_hex[1:].lower()}")
            resolved.update(
                {
                    "name": p.name,
                    "surface": p.surface,
                    "panel": p.panel,
                    "border": p.border,
                    "text": p.text,
                    "muted": p.muted,
                    "accent": p.accent,
                }
            )
        else:
            resolved["name"] = f"custom-{accent_hex[1:].lower()}"
            resolved["accent"] = accent_hex
            resolved["surface"] = surf_hex
    elif args.surface:
        surf_hex = _norm_hex(args.surface)
        resolved["surface"] = surf_hex
        resolved["name"] = f"custom-surface-{surf_hex[1:].lower()}"

    if args.wallpaper:
        if any(ord(ch) < 32 or ord(ch) == 127 for ch in args.wallpaper):
            raise ValueError("Wallpaper path contains forbidden control characters")
        wp_path = Path(args.wallpaper).expanduser().resolve(strict=True)
        if wp_path.suffix.lower() not in {".png", ".jpg", ".jpeg", ".webp"}:
            raise ValueError(f"Unsupported wallpaper image extension: {wp_path.suffix}")
        hdr = wp_path.read_bytes()[:16]
        is_png = hdr.startswith(b"\x89PNG\r\n\x1a\n")
        is_jpg = hdr.startswith(b"\xff\xd8\xff")
        is_webp = len(hdr) >= 12 and hdr[:4] == b"RIFF" and hdr[8:12] == b"WEBP"
        if not (is_png or is_jpg or is_webp):
            raise ValueError(f"Invalid image header for wallpaper: {wp_path}")
        resolved["wallpaper"] = str(wp_path)

    if args.radius is not None:
        if not (0 <= args.radius <= 20):
            raise ValueError("--radius must be between 0 and 20")
        resolved["radius"] = int(args.radius)

    if args.gaps is not None:
        if not (2 <= args.gaps <= 16):
            raise ValueError("--gaps must be between 2 and 16")
        resolved["gaps"] = int(args.gaps)

    resolved.setdefault("radius", 12)
    resolved.setdefault("gaps", 8)
    resolved.setdefault("wallpaper", DEFAULT_WALLPAPERS["astral-violet"])
    return resolved


def write_configs(home: Path, theme: dict[str, Any]) -> None:
    cfg = home / ".config"
    surface = theme["surface"]
    panel = theme["panel"]
    border = theme["border"]
    text = theme["text"]
    muted = theme["muted"]
    accent = theme["accent"]
    radius = int(theme["radius"])
    wallpaper = theme["wallpaper"]
    ink = "#090A0C" if surface.upper() != "#F5F5F3" else "#FFFFFF"

    gtk_colors = (
        f"@define-color bg {surface};\n"
        f"@define-color panel {_hex_rgba_css(panel, 0.88)};\n"
        f"@define-color panel_solid {panel};\n"
        f"@define-color border {border};\n"
        f"@define-color text {text};\n"
        f"@define-color muted {muted};\n"
        f"@define-color accent {accent};\n"
        f"@define-color accent_soft {_hex_rgba_css(accent, 0.18)};\n"
        f"@define-color ink {ink};\n"
    )

    _atomic_write(cfg / "avom" / "theme.json", json.dumps(theme, indent=2) + "\n")
    _atomic_write(cfg / "waybar" / "colors.css", gtk_colors)
    _atomic_write(cfg / "swaync" / "colors.css", gtk_colors)
    _atomic_write(cfg / "nwg-dock-hyprland" / "colors.css", gtk_colors)

    rofi_colors = (
        "* {\n"
        f"    bg: {_hex_rgba_css(surface, 0.92)};\n"
        f"    panel: {_hex_rgba_css(panel, 0.95)};\n"
        f"    border-col: {accent};\n"
        f"    fg: {text};\n"
        f"    muted: {muted};\n"
        f"    accent: {accent};\n"
        f"    ink: {ink};\n"
        f"    radius: {radius}px;\n"
        "}\n"
    )
    _atomic_write(cfg / "rofi" / "colors.rasi", rofi_colors)

    kitty_colors = (
        "# Auto-generated by avom-theme-apply.py\n"
        f"background            {surface}\n"
        f"foreground            {text}\n"
        f"cursor                {accent}\n"
        f"cursor_text_color     {ink}\n"
        f"selection_background  {accent}\n"
        f"selection_foreground  {ink}\n"
        f"active_border_color   {accent}\n"
        f"inactive_border_color {border}\n"
    )
    _atomic_write(cfg / "kitty" / "colors.conf", kitty_colors)

    hyprpaper_conf = (
        "# Auto-generated by avom-theme-apply.py (Hyprpaper v0.8+)\n"
        "wallpaper {\n"
        "    monitor =\n"
        f"    path = {wallpaper}\n"
        "    fit_mode = cover\n"
        "}\n"
        "splash = false\n"
    )
    _atomic_write(cfg / "hypr" / "hyprpaper.conf", hyprpaper_conf)


def apply_live_hyprland(theme: dict[str, Any], prev_wallpaper: str | None) -> None:
    if not os.environ.get("HYPRLAND_INSTANCE_SIGNATURE"):
        return

    accent_hex = theme["accent"].lstrip("#").lower()
    border_hex = theme["border"].lstrip("#").lower()
    radius = int(theme["radius"])
    gaps_in = int(theme["gaps"])
    gaps_out = gaps_in + 4
    wallpaper = theme["wallpaper"]

    cmds = [
        ["hyprctl", "keyword", "general:col.active_border", f"rgba({accent_hex}ee)"],
        ["hyprctl", "keyword", "general:col.inactive_border", f"rgba({border_hex}aa)"],
        ["hyprctl", "keyword", "decoration:rounding", str(radius)],
        ["hyprctl", "keyword", "general:gaps_in", str(gaps_in)],
        ["hyprctl", "keyword", "general:gaps_out", str(gaps_out)],
    ]
    for cmd in cmds:
        subprocess.run(cmd, check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    if wallpaper and wallpaper != prev_wallpaper and os.path.isfile(wallpaper):
        is_vmwgfx = any(
            "DRIVER=vmwgfx" in Path(p).read_text(encoding="utf-8", errors="ignore")
            for p in glob.glob("/sys/class/drm/card*/device/uevent")
        )
        if is_vmwgfx and shutil.which("swaybg"):
            subprocess.run(["pkill", "-x", "swaybg"], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            subprocess.Popen(["swaybg", "-i", wallpaper, "-m", "fill"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        else:
            res = subprocess.run(
                ["hyprctl", "hyprpaper", "wallpaper", f", {wallpaper}, cover"],
                check=False,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            if res.returncode != 0:
                subprocess.run(["pkill", "-x", "hyprpaper"], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                if os.path.isfile("/usr/local/bin/avom-wallpaper-daemon.sh"):
                    subprocess.Popen(["/usr/local/bin/avom-wallpaper-daemon.sh"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
                elif shutil.which("hyprpaper"):
                    subprocess.Popen(["hyprpaper"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)

    subprocess.run(["pkill", "-SIGUSR2", "waybar"], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    subprocess.run(["pkill", "-SIGUSR1", "kitty"], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if shutil.which("swaync-client"):
        subprocess.run(["swaync-client", "-rs"], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def main() -> int:
    parser = argparse.ArgumentParser(description="AVOM OS Live Theme & Wallpaper Controller")
    parser.add_argument("--preset", help="Official AVOM preset name (e.g. astral-violet, champagne-titanium)")
    parser.add_argument("--accent", help="Custom accent hex color (#RRGGBB)")
    parser.add_argument("--surface", help="Custom background surface hex color (#RRGGBB)")
    parser.add_argument("--prompt", help="Natural language theme request (declarative anti-injection)")
    parser.add_argument("--wallpaper", help="Path to PNG/JPG wallpaper image")
    parser.add_argument("--radius", type=int, help="Corner rounding radius (0-20 px)")
    parser.add_argument("--gaps", type=int, help="Window inner gap size (2-16 px)")
    parser.add_argument("--dry-run", action="store_true", help="Resolve and print JSON without writing files or reloading desktop")
    args = parser.parse_args()

    home = Path.home()
    state_path = home / ".config" / "avom" / "theme.json"
    current = _load_existing_state(state_path)
    prev_wp = current.get("wallpaper")

    try:
        resolved = resolve_palette(args, current)
    except Exception as exc:
        print(json.dumps({"ok": False, "error": str(exc)}), file=sys.stderr)
        return 2

    if args.dry_run:
        print(json.dumps({"ok": True, "dry_run": True, "theme": resolved}, indent=2))
        return 0

    write_configs(home, resolved)
    apply_live_hyprland(resolved, prev_wp)
    print(json.dumps({"ok": True, "theme": resolved}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
