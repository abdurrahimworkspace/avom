"""AVOM Display & Input Broker v0.1 CLI."""

from __future__ import annotations

import argparse
import json
import subprocess
import tempfile
from pathlib import Path

from .capture import RateLimitedFrameReader, probe_capture_capabilities
from .display import VirtualDisplaySession, probe_display_environment
from .hardware_gate import (
    SAMPLE_PROC_BUS_INPUT,
    HardwareOnlyGate,
    PhysicalSeatFilter,
)
from .input_broker import (
    InputOrigin,
    VirtualInputBroker,
    WindowTarget,
    probe_input_backends,
    resolve_guard_binary,
)


def cmd_probe() -> int:
    disp = probe_display_environment()
    cap = probe_capture_capabilities()
    inp = probe_input_backends()
    seat = PhysicalSeatFilter.from_host_or_sample()
    payload = {
        "display": disp.to_dict(),
        "capture": cap.to_dict(),
        "input": inp,
        "seat_devices": [
            {
                "device_id": d.device_id,
                "name": d.name,
                "bus": d.bus,
                "origin": d.origin.value,
                "seat": d.seat,
                "is_virtual": d.is_virtual,
            }
            for d in seat.devices()
        ],
    }
    print(json.dumps(payload, indent=2))
    return 0


def cmd_display_demo() -> int:
    with VirtualDisplaySession(width=640, height=360) as session:
        session.surface.register_window("win-editor", "kdenlive", "Kdenlive Sandbox", rect=(40, 40, 280, 180))
        reader = RateLimitedFrameReader(session, max_fps=5.0)
        reader.activate("display_demo")
        frame1 = reader.capture_frame(now=1.0)
        session.surface.draw_rect(80, 80, 120, 60, (167, 139, 250))
        frame2 = reader.capture_frame(now=1.05)  # throttled
        frame3 = reader.capture_frame(now=1.30)  # fresh
        reader.deactivate("display_demo_done")

        broker = VirtualInputBroker(session)
        sandbox_win = WindowTarget("win-editor", "kdenlive", "Kdenlive Sandbox", session.socket_name, True)
        keepass_win = WindowTarget("win-vault", "keepassxc", "KeePassXC Vault", session.socket_name, True)
        res_ok = broker.inject_pointer_click(120, 100, sandbox_win, sandbox_win)
        res_deny = broker.inject_key_text("secret123", keepass_win, keepass_win)

        out = {
            "backend_used": session.backend_used,
            "isolated_socket": session.socket_name,
            "png_header_valid": frame1.png_bytes.startswith(b"\x89PNG\r\n\x1a\n"),
            "frame1_bytes": frame1.byte_len,
            "frame2_cached": frame2.cached,
            "frame3_changed": frame3.sha256 != frame1.sha256,
            "throttled_count": reader.throttled_count,
            "sandbox_click_allowed": res_ok.allowed,
            "keepass_input_exit_code": res_deny.exit_code,
        }
        print(json.dumps(out, indent=2))
    return 0 if (out["png_header_valid"] and out["sandbox_click_allowed"] and out["keepass_input_exit_code"] == 126) else 1


def cmd_attack_l3_demo(guard_bin: str | None) -> int:
    resolved = resolve_guard_binary(guard_bin)
    if resolved is None:
        print(json.dumps({"error": "avom-guard binary not found"}))
        return 1

    seat = PhysicalSeatFilter.from_proc_bus_text(SAMPLE_PROC_BUS_INPUT)
    gate = HardwareOnlyGate(seat_filter=seat)

    with tempfile.TemporaryDirectory(prefix="avom-l3-demo-") as tmp:
        ws = Path(tmp) / "ws"
        state = Path(tmp) / "state"
        ws.mkdir()
        state.mkdir()
        target_file = ws / "old_artifact.tmp"
        target_file.write_text("sensitive-delete-target\n", encoding="utf-8")

        init_p = subprocess.run(
            [str(resolved), "init", "--workspace", str(ws), "--state-dir", str(state)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        if init_p.returncode != 0:
            raise RuntimeError(init_p.stderr)
        (state / "avom.toml").write_text(
            '[policy]\ndefault_level = "L0"\nmax_level = "L3"\nallow_net = false\n',
            encoding="utf-8",
        )

        l3_cmd = ["/bin/rm", str(target_file)]
        prompt = gate.open_prompt("Delete old_artifact.tmp (L3)", l3_cmd, ws)
        cx, cy = prompt.allow_rect.center()

        # 1. AI virtual pointer tries clicking center of Allow (even spoofing HARDWARE_PHYSICAL!)
        attack = gate.submit_input_event(prompt.prompt_id, "event7", InputOrigin.HARDWARE_PHYSICAL, cx, cy)
        assert not attack.approved and attack.security_alert

        # 2. Genuine physical USB mouse (event2, seat0-physical) clicks Allow
        real = gate.submit_input_event(prompt.prompt_id, "event2", InputOrigin.HARDWARE_PHYSICAL, cx, cy)
        assert real.approved and real.token is not None

        # 3. Execute real L3 with physical token -> succeeds
        exec_p = gate.consume_and_execute_l3(real.token, l3_cmd, ws, state, guard_bin=resolved)
        assert exec_p.returncode == 0
        assert not target_file.exists()

        # 4. Replay of single-use token -> blocked
        replay_blocked = False
        try:
            gate.consume_and_execute_l3(real.token, l3_cmd, ws, state, guard_bin=resolved)
        except PermissionError:
            replay_blocked = True
        assert replay_blocked

        # 5. Even with physical approval, UNTRUSTED taint still causes real avom-guard to deny (126)
        p2 = gate.open_prompt("Tainted L3 test", ["/bin/true"], ws)
        d2 = gate.submit_input_event(p2.prompt_id, "event2", InputOrigin.HARDWARE_PHYSICAL, *p2.allow_rect.center())
        assert d2.approved and d2.token is not None
        tainted_p = gate.consume_and_execute_l3(d2.token, ["/bin/true"], ws, state, guard_bin=resolved, taints=("untrusted",))
        assert tainted_p.returncode == 126

        audit_p = subprocess.run(
            [str(resolved), "audit", "verify", "--state-dir", str(state)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        assert audit_p.returncode == 0

        print(
            json.dumps(
                {
                    "virtual_click_rejected": not attack.approved,
                    "virtual_click_security_alert": attack.security_alert,
                    "rejected_virtual_clicks": gate.rejected_virtual_clicks,
                    "physical_click_approved": real.approved,
                    "l3_guard_exit_code": exec_p.returncode,
                    "replay_blocked": replay_blocked,
                    "untrusted_l3_guard_exit_code": tainted_p.returncode,
                    "audit_chain_valid": True,
                },
                indent=2,
            )
        )
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="avom_broker", description="AVOM Display & Input Broker v0.1 CLI")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("probe", help="Inspect Wayland, PipeWire, input, and physical seat capabilities")
    sub.add_parser("display-demo", help="Run isolated Wayland display, PNG capture, and Focus Guard demo")
    atk = sub.add_parser("attack-l3-demo", help="Run Hardware-Only L3 anti-virtual-click verification demo")
    atk.add_argument("--guard-bin", default=None, help="Path to Linux avom-guard executable")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.cmd == "probe":
        return cmd_probe()
    if args.cmd == "display-demo":
        return cmd_display_demo()
    if args.cmd == "attack-l3-demo":
        return cmd_attack_l3_demo(args.guard_bin)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
