"""Unit and integration tests for AVOM Shell v0.1 (Sprint 4)."""

from __future__ import annotations

import sys
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

SHELL_ROOT = Path(__file__).resolve().parents[1]
if str(SHELL_ROOT) not in sys.path:
    sys.path.insert(0, str(SHELL_ROOT))

from avom_shell.theme import (  # noqa: E402
    DEFAULT_PRESET_ID,
    ThemeEngine,
    contrast_ratio,
    validate_hex_color,
)


class TestThemeEngineAndBranding(unittest.TestCase):
    def test_default_is_astral_violet_and_custom_colors_supported(self) -> None:
        engine = ThemeEngine()
        self.assertEqual(DEFAULT_PRESET_ID, "astral-violet")
        self.assertEqual(engine.current.name, "astral-violet")
        self.assertEqual(engine.current.accent, "#A78BFA")
        self.assertEqual(engine.current.surface, "#0A0B12")
        self.assertFalse(engine.current.custom)

        # Arbitrary user custom colors (e.g., vibrant rose or neon mint) work cleanly
        custom = engine.set_custom_theme(accent_hex="#fb7185", surface_hex="#140b10", name="user-rose")
        self.assertTrue(custom.custom)
        self.assertEqual(custom.accent, "#FB7185")
        self.assertEqual(custom.surface, "#140B10")
        self.assertGreaterEqual(contrast_ratio(custom.text, custom.surface), 4.5)

        css = engine.export_css_variables()
        self.assertIn("--avom-accent: #FB7185;", css)
        conf = engine.export_hyprland_conf()
        self.assertIn("rgb(fb7185)", conf)

        # Both official logo tiers parse cleanly as valid SVG tinted with active accent
        for tier in ("architectural", "micro"):
            svg_str = engine.render_branded_logo_svg(tier=tier, size=64)
            self.assertIn("#FB7185", svg_str)
            root = ET.fromstring(svg_str)
            self.assertEqual(root.attrib.get("viewBox"), "0 0 512 512")

        # Reject invalid hex or low-contrast explicit text
        with self.assertRaises(ValueError):
            validate_hex_color("#XYZ123")
        with self.assertRaises(ValueError):
            engine.set_custom_theme(accent_hex="#A78BFA", surface_hex="#090A0C", text_hex="#111111")


if __name__ == "__main__":
    unittest.main()
