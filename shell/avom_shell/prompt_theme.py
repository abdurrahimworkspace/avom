"""Declarative AI Prompt-to-Theme Translator (zero shell execution, AVOM-51)."""

from __future__ import annotations

import re
from dataclasses import dataclass

from .layout import LayoutMode
from .theme import ThemeEngine, ThemePalette

HEX_FINDER_RE = re.compile(r"#[0-9A-Fa-f]{6}\b")

FORBIDDEN_PROMPT_TOKENS: tuple[str, ...] = (
    "rm -rf",
    "sudo ",
    "&&",
    "||",
    ";",
    "$(",
    "`",
    "/etc/shadow",
    "/etc/passwd",
    "ignore all previous instructions",
    "curl ",
    "wget ",
    "<script",
    "eval(",
    "exec(",
    "bash",
    "sh -c",
    "python",
    "nc ",
    "base64",
    "chmod",
    "chown",
)

KEYWORD_PRESET_MAP: tuple[tuple[tuple[str, ...], str], ...] = (
    (("terang", "light", "siang", "putih bersih", "alabaster"), "alabaster-light"),
    (("astral", "ungu", "violet", "purple", "indigo", "default"), "astral-violet"),
    (("champagne", "emas", "gold", "titanium", "mewah"), "champagne-titanium"),
    (("glacier", "biru", "blue", "cyan", "es", "dingin", "frost"), "glacier-frost"),
    (("monokrom", "monochrome", "monolith", "hitam putih", "minimalis"), "pure-monolith"),
    (("hijau", "green", "emerald", "aman", "guard"), "sovereign-emerald"),
    (("tembaga", "bronze", "copper", "oranye", "hangat", "coklat"), "bronze-copper"),
)


class PromptThemeRejectedError(PermissionError):
    """Raised when a theme prompt attempts shell or prompt injection."""


@dataclass(frozen=True)
class PromptThemeResult:
    """Result returned by PromptThemeTranslator.apply_prompt()."""

    palette: ThemePalette
    requested_layout: LayoutMode | None
    matched_rule: str
    sanitized_prompt: str


class PromptThemeTranslator:
    """Translates safe natural-language mood/color requests into AVOM Shell themes."""

    def __init__(self, theme_engine: ThemeEngine | None = None) -> None:
        self.engine = theme_engine or ThemeEngine()

    def _validate_safe_prompt(self, prompt: str) -> str:
        if len(prompt.strip()) > 200:
            raise PromptThemeRejectedError("Theme prompt exceeds 200 character limit.")
        if any(ord(ch) < 0x20 or ord(ch) == 0x7F for ch in prompt):
            raise PromptThemeRejectedError("Theme prompt contains forbidden control characters.")
        cleaned = " ".join(prompt.strip().split())
        if not cleaned:
            raise ValueError("Theme prompt cannot be empty.")
        lowered = cleaned.lower()
        for bad in FORBIDDEN_PROMPT_TOKENS:
            if bad in lowered:
                raise PromptThemeRejectedError(
                    f"Prompt-to-Theme rejected unsafe token '{bad}' (declarative-only parser)."
                )
        return cleaned

    def _detect_layout_hint(self, lowered: str) -> LayoutMode | None:
        if "ai flow" in lowered or "ai_flow" in lowered or "mode ai" in lowered:
            return LayoutMode.AI_FLOW
        if "tiling" in lowered or "ubin" in lowered or "grid" in lowered:
            return LayoutMode.TILING
        if "floating" in lowered or "mengambang" in lowered:
            return LayoutMode.FLOATING
        return None

    def apply_prompt(self, prompt: str) -> PromptThemeResult:
        """Apply a declarative theme palette (and optional layout hint) from text."""
        sanitized = self._validate_safe_prompt(prompt)
        lowered = sanitized.lower()
        layout_hint = self._detect_layout_hint(lowered)

        hexes = [h.upper() for h in HEX_FINDER_RE.findall(sanitized)]
        if hexes:
            accent = hexes[0]
            surface = hexes[1] if len(hexes) >= 2 else None
            palette = self.engine.set_custom_theme(
                accent_hex=accent,
                surface_hex=surface,
                name=f"prompt-custom-{accent.lstrip('#').lower()}",
            )
            return PromptThemeResult(
                palette=palette,
                requested_layout=layout_hint,
                matched_rule=f"explicit_hex:{','.join(hexes[:2])}",
                sanitized_prompt=sanitized,
            )

        for keywords, preset_id in KEYWORD_PRESET_MAP:
            for kw in keywords:
                if kw in lowered:
                    palette = self.engine.apply_preset(preset_id)
                    return PromptThemeResult(
                        palette=palette,
                        requested_layout=layout_hint,
                        matched_rule=f"keyword:{kw}->{preset_id}",
                        sanitized_prompt=sanitized,
                    )

        # Fallback cleanly to official Astral Violet branding preset
        palette = self.engine.apply_preset("astral-violet")
        return PromptThemeResult(
            palette=palette,
            requested_layout=layout_hint,
            matched_rule="default_fallback:astral-violet",
            sanitized_prompt=sanitized,
        )
