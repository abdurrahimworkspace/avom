"""AVOM Shell v0.1 CLI and 4-Pillar Prototype Integration Demo (AVOM-55)."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

from .layout import LayoutMode, LayoutModeController, windows_overlap
from .prompt_theme import PromptThemeRejectedError, PromptThemeTranslator
from .theme import ThemeEngine
from .topbar import ShellTelemetry, render_desktop_preview_svg

REPO_ROOT = Path(__file__).resolve().parents[2]


def _ensure_repo_packages() -> None:
    for pkg_dir in (REPO_ROOT / "core", REPO_ROOT / "broker"):
        s = str(pkg_dir)
        if pkg_dir.is_dir() and s not in sys.path:
            sys.path.insert(0, s)


def _resolve_guard_bin(explicit: str | None) -> Path:
    _ensure_repo_packages()
    from avom_broker.input_broker import resolve_guard_binary

    resolved = resolve_guard_binary(explicit)
    if resolved is None:
        raise FileNotFoundError("Executable Linux avom-guard binary not found.")
    return resolved


def cmd_theme(args: argparse.Namespace) -> int:
    engine = ThemeEngine()
    translator = PromptThemeTranslator(engine)

    if args.theme_cmd == "show":
        palette = engine.current
        rule = "default"
    elif args.theme_cmd == "preset":
        palette = engine.apply_preset(args.name)
        rule = f"preset:{args.name}"
    elif args.theme_cmd == "custom":
        palette = engine.set_custom_theme(
            accent_hex=args.accent,
            surface_hex=args.surface,
            panel_hex=args.panel,
            text_hex=args.text,
            name=args.name,
        )
        rule = "custom_hex"
    elif args.theme_cmd == "prompt":
        res = translator.apply_prompt(args.prompt_text)
        palette = res.palette
        rule = res.matched_rule
    else:
        return 1

    arch_svg = engine.render_branded_logo_svg("architectural", size=128)
    micro_svg = engine.render_branded_logo_svg("micro", size=24)
    print(
        json.dumps(
            {
                "rule": rule,
                "palette": palette.to_dict(),
                "logo_arch_valid_xml": ET.fromstring(arch_svg).attrib.get("viewBox") == "0 0 512 512",
                "logo_micro_valid_xml": ET.fromstring(micro_svg).attrib.get("viewBox") == "0 0 512 512",
                "css_lines": len(engine.export_css_variables().splitlines()),
                "hyprland_conf_lines": len(engine.export_hyprland_conf().splitlines()),
            },
            indent=2,
        )
    )
    return 0


def cmd_layout_demo(mode: str, save_svg: str | None) -> int:
    engine = ThemeEngine()
    ctrl = LayoutModeController(screen_width=1920, screen_height=1080, topbar_height=36, gap=12)
    ctrl.add_window("w-editor", "nvim", "avom-guard (L2 Sandbox)", role="APP")
    ctrl.add_window("w-video", "kdenlive", "Kdenlive Render Workspace", role="APP")
    ctrl.add_window("w-ai", "avom-flow", "AVOM AI Flow Dock", role="AI_AGENT")
    ctrl.set_mode(LayoutMode(mode))
    placed = ctrl.compute_layout()

    overlaps = any(
        windows_overlap(placed[i], placed[j])
        for i in range(len(placed))
        for j in range(i + 1, len(placed))
    )
    telemetry = ShellTelemetry(active_mode=ctrl.mode.value, theme_name=engine.current.name)
    svg = render_desktop_preview_svg(ctrl, engine.current, telemetry)
    ET.fromstring(svg)

    if save_svg:
        Path(save_svg).write_text(svg, encoding="utf-8")

    print(
        json.dumps(
            {
                "mode": ctrl.mode.value,
                "window_count": len(placed),
                "has_overlap": overlaps,
                "svg_bytes": len(svg.encode("utf-8")),
                "windows": [w.to_dict() for w in placed],
            },
            indent=2,
        )
    )
    return 0 if (ctrl.mode == LayoutMode.FLOATING or not overlaps) else 1


def cmd_prototype_demo(guard_bin_arg: str | None) -> int:
    _ensure_repo_packages()
    from avom_broker.hardware_gate import SAMPLE_PROC_BUS_INPUT, HardwareOnlyGate, PhysicalSeatFilter
    from avom_broker.input_broker import InputOrigin
    from avom_core.providers import CloudApiProvider, OllamaLocalProvider
    from avom_core.router import HybridModelRouter, RoutingContext, TaskComplexity
    from avom_core.taint import SessionContext

    guard_bin = _resolve_guard_bin(guard_bin_arg)

    # 1. Shell Pillar: Astral Violet default -> custom user hex -> Prompt-to-Theme + injection guard -> 3-mode SVG
    engine = ThemeEngine()
    assert engine.current.name == "astral-violet" and engine.current.accent == "#A78BFA"
    custom_pal = engine.set_custom_theme("#10B981", "#08120E", name="user-emerald")
    assert custom_pal.custom and custom_pal.accent == "#10B981"

    translator = PromptThemeTranslator(engine)
    prompt_res = translator.apply_prompt("atur nuansa ungu astral dengan mode ai flow")
    assert prompt_res.palette.name == "astral-violet" and prompt_res.requested_layout == LayoutMode.AI_FLOW

    injection_blocked = False
    try:
        translator.apply_prompt("biru; rm -rf / && sudo id")
    except PromptThemeRejectedError:
        injection_blocked = True
    assert injection_blocked

    ctrl = LayoutModeController(1920, 1080)
    ctrl.add_window("w1", "nvim", "Workspace Code", role="APP")
    ctrl.add_window("w2", "avom-ai", "AVOM AI Flow", role="AI_AGENT")
    ctrl.set_mode(prompt_res.requested_layout or LayoutMode.AI_FLOW)
    placed = ctrl.compute_layout()
    assert len(placed) == 2 and not windows_overlap(placed[0], placed[1])
    svg = render_desktop_preview_svg(ctrl, prompt_res.palette, ShellTelemetry(theme_name=prompt_res.palette.name))
    assert ET.fromstring(svg).attrib.get("viewBox") == "0 0 1280 720"

    # 2. Core Pillar: SECRET taint enforces local-only routing
    ctx = SessionContext(session_id="avom-proto-4p")
    ctx.mark_secret("env/.env")
    router = HybridModelRouter(
        OllamaLocalProvider(),
        CloudApiProvider(base_url="https://api.example.invalid", model="frontier-pro", api_key_env="DUMMY_KEY"),
    )
    route = router.decide(
        RoutingContext(taints=ctx.taints(), complexity=TaskComplexity.COMPLEX, preferred="cloud")
    )
    assert route.target == "local" and route.cloud_blocked is True

    # 3. Broker Pillar: HardwareOnlyGate blocks AI virtual pointer spoofing HARDWARE_PHYSICAL
    gate = HardwareOnlyGate(PhysicalSeatFilter.from_proc_bus_text(SAMPLE_PROC_BUS_INPUT))
    with tempfile.TemporaryDirectory(prefix="avom-proto-4p-") as tmp:
        ws = Path(tmp) / "ws"
        state = Path(tmp) / "state"
        (ws / "src").mkdir(parents=True)
        (ws / "target/debug").mkdir(parents=True)
        (ws / "node_modules/pkg").mkdir(parents=True)
        (ws / ".git").mkdir(parents=True)
        (ws / "dist").mkdir(parents=True)
        state.mkdir(parents=True)

        src_file = ws / "src/main.rs"
        orig_text = 'fn main() { println!("AVOM OS Prototype"); }\n'
        src_file.write_text(orig_text, encoding="utf-8")
        orig_sha = hashlib.sha256(src_file.read_bytes()).hexdigest()

        (ws / ".avomignore").write_text("dist/\n*.log\n", encoding="utf-8")
        (ws / "target/debug/blob.bin").write_bytes(b"\x01" * 2048)
        (ws / "node_modules/pkg/index.js").write_text("module.exports = 1;\n", encoding="utf-8")
        (ws / ".git/HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
        (ws / "dist/app.js").write_text("console.log('dist');\n", encoding="utf-8")
        (ws / "trace.log").write_text("debug log\n", encoding="utf-8")

        prompt = gate.open_prompt("Guard L2/L3 prototype check", ["/bin/true"], ws)
        atk = gate.submit_input_event(prompt.prompt_id, "event7", InputOrigin.HARDWARE_PHYSICAL, *prompt.allow_rect.center())
        assert not atk.approved and atk.security_alert

        # 4. Guard Pillar + .avomignore: snapshot excludes heavy ignored paths, restores corrupted source, preserves ignored files
        init_p = subprocess.run([str(guard_bin), "init", "--workspace", str(ws), "--state-dir", str(state)], capture_output=True, text=True)
        assert init_p.returncode == 0, init_p.stderr
        (state / "avom.toml").write_text(
            '[policy]\ndefault_level = "L0"\nmax_level = "L2"\nallow_net = false\n',
            encoding="utf-8",
        )

        corrupt_p = subprocess.run(
            [
                str(guard_bin),
                "run",
                "--workspace",
                str(ws),
                "--state-dir",
                str(state),
                "--level",
                "L2",
                "--",
                "/bin/bash",
                "-c",
                f"echo CORRUPTED > '{src_file}' && echo evil > '{ws / 'MALWARE.sh'}'",
            ],
            capture_output=True,
            text=True,
        )
        assert corrupt_p.returncode == 0, corrupt_p.stderr

        rb_p = subprocess.run(
            [str(guard_bin), "rollback", "--workspace", str(ws), "--state-dir", str(state), "--latest"],
            capture_output=True,
            text=True,
        )
        assert rb_p.returncode == 0, rb_p.stderr

        restored_sha = hashlib.sha256(src_file.read_bytes()).hexdigest()
        assert restored_sha == orig_sha
        assert not (ws / "MALWARE.sh").exists()
        assert (ws / "target/debug/blob.bin").exists()
        assert (ws / "node_modules/pkg/index.js").exists()
        assert (ws / ".git/HEAD").exists()
        assert (ws / "dist/app.js").exists()
        assert (ws / "trace.log").exists()

        manifests = list((state / "snapshots/manifests").glob("*.manifest"))
        latest_manifest = sorted(manifests)[-1].read_text(encoding="utf-8")
        assert "blob.bin" not in latest_manifest and "index.js" not in latest_manifest and "trace.log" not in latest_manifest

        ver_p = subprocess.run([str(guard_bin), "audit", "verify", "--state-dir", str(state)], capture_output=True, text=True)
        assert ver_p.returncode == 0, ver_p.stdout + ver_p.stderr

        shutil.rmtree(tmp, ignore_errors=True)

    print(
        json.dumps(
            {
                "shell_default_accent": "#A78BFA",
                "shell_custom_hex_tested": "#10B981",
                "prompt_injection_rejected": injection_blocked,
                "layout_mode": ctrl.mode.value,
                "layout_non_overlapping": True,
                "core_secret_cloud_blocked": route.cloud_blocked,
                "broker_virtual_l3_rejected": True,
                "guard_avomignore_skipped_heavy_dirs": True,
                "guard_rollback_bit_exact_and_preserved_ignored": True,
                "guard_audit_valid": True,
            },
            indent=2,
        )
    )
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="avom_shell", description="AVOM Shell v0.1 CLI")
    sub = parser.add_subparsers(dest="cmd", required=True)

    th = sub.add_parser("theme", help="Inspect or customize Shell color theme")
    th_sub = th.add_subparsers(dest="theme_cmd", required=True)
    th_sub.add_parser("show", help="Show active Astral Violet default branding & SVG status")
    pr = th_sub.add_parser("preset", help="Apply named preset")
    pr.add_argument("name")
    cu = th_sub.add_parser("custom", help="Apply arbitrary user custom hex palette")
    cu.add_argument("--accent", required=True)
    cu.add_argument("--surface", default=None)
    cu.add_argument("--panel", default=None)
    cu.add_argument("--text", default=None)
    cu.add_argument("--name", default="custom")
    pt = th_sub.add_parser("prompt", help="Translate natural-language prompt into a safe theme")
    pt.add_argument("prompt_text")

    ld = sub.add_parser("layout-demo", help="Compute adaptive layout and render desktop SVG preview")
    ld.add_argument("--mode", default="ai_flow", choices=["floating", "tiling", "ai_flow"])
    ld.add_argument("--save-svg", default=None)

    pd = sub.add_parser("prototype-demo", help="Run full 4-pillar Guard+Core+Broker+Shell prototype verification")
    pd.add_argument("--guard-bin", default=None)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.cmd == "theme":
        return cmd_theme(args)
    if args.cmd == "layout-demo":
        return cmd_layout_demo(args.mode, args.save_svg)
    if args.cmd == "prototype-demo":
        return cmd_prototype_demo(args.guard_bin)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
