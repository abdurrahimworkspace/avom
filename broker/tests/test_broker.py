"""Unit and integration tests for AVOM Display & Input Broker (Sprint 3)."""

from __future__ import annotations

import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

BROKER_ROOT = Path(__file__).resolve().parents[1]
if str(BROKER_ROOT) not in sys.path:
    sys.path.insert(0, str(BROKER_ROOT))

from avom_broker.capture import (  # noqa: E402
    CaptureInactiveError,
    RateLimitedFrameReader,
    encode_rgb_to_png,
    probe_capture_capabilities,
)
from avom_broker.display import (  # noqa: E402
    VirtualDisplaySession,
    detect_vmsvga_environment,
    probe_display_environment,
)
from avom_broker.hardware_gate import (  # noqa: E402
    SAMPLE_PROC_BUS_INPUT,
    HardwareOnlyGate,
    PhysicalSeatFilter,
    parse_proc_bus_input_devices,
)
from avom_broker.input_broker import (  # noqa: E402
    InputOrigin,
    VirtualInputBroker,
    WindowTarget,
    probe_input_backends,
    resolve_guard_binary,
)


class TestVirtualDisplaySession(unittest.TestCase):
    def test_probe_detects_virtualbox_vmsvga_fixture(self) -> None:
        self.assertTrue(detect_vmsvga_environment(product_name="VirtualBox", sys_vendor="innotek GmbH", modules_text=""))
        caps = probe_display_environment(dmi_product="VirtualBox", dmi_vendor="Oracle", modules_text="vmwgfx")
        self.assertTrue(caps.vmsvga_detected)
        self.assertIn(caps.recommended_backend, ("weston-headless", "sway-pixman-headless", "wayland-shim"))

    @unittest.skipUnless(os.name == "posix", "AF_UNIX Wayland sockets require Linux/POSIX")
    def test_isolated_virtual_display_client_and_clean_shutdown(self) -> None:
        with VirtualDisplaySession(width=640, height=360) as session:
            self.assertTrue(session.socket_path.exists())
            mode = stat.S_IMODE(session.session_dir.stat().st_mode)
            self.assertEqual(mode, 0o700)
            self.assertNotEqual(session.socket_name, "wayland-0")

            client_script = (
                "import json, os, socket; "
                "assert 'DISPLAY' not in os.environ, 'Host DISPLAY leaked!'; "
                "sock_path = os.environ['AVOM_BROKER_SOCKET']; "
                "s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM); "
                "s.connect(sock_path); "
                "reqs = ["
                "{'op':'PING'},"
                "{'op':'REGISTER_WINDOW','window_id':'win-1','app_id':'kdenlive','title':'Render Sandbox','rect':[50,50,240,140]},"
                "{'op':'DRAW_RECT','x':60,'y':70,'w':120,'h':60,'rgb':[167,139,250]}"
                "]; "
                "out = []; "
                "[s.sendall((json.dumps(r)+'\\n').encode()) or out.append(json.loads(s.recv(4096).decode())) for r in reqs]; "
                "s.close(); "
                "print(json.dumps(out))"
            )
            proc = session.launch_client([sys.executable, "-c", client_script])
            stdout, stderr = proc.communicate(timeout=5)
            self.assertEqual(proc.returncode, 0, msg=stderr)
            replies = json.loads(stdout)
            self.assertTrue(all(r.get("ok") for r in replies))
            self.assertIn("win-1", session.surface.windows)
            self.assertEqual(session.surface.focused_window_id, "win-1")

            # Pixel at (70, 80) must contain Astral Violet RGB (167, 139, 250)
            idx = (80 * session.width + 70) * 3
            self.assertEqual(tuple(session.surface.rgb_bytes[idx : idx + 3]), (167, 139, 250))

        self.assertEqual(session.active_pids(), [])
        self.assertFalse(session.session_dir.exists())


class TestFrameCapture(unittest.TestCase):
    def test_idle_capture_blocked_and_fps_throttle_produces_valid_png(self) -> None:
        caps = probe_capture_capabilities()
        self.assertIn(caps.recommended_backend, ("pipewire_dmabuf", "grim_wayland", "headless_framebuffer"))

        raw_png = encode_rgb_to_png(4, 2, bytes([167, 139, 250] * 8))
        self.assertTrue(raw_png.startswith(b"\x89PNG\r\n\x1a\n"))

        with VirtualDisplaySession(width=320, height=180) as session:
            session.surface.register_window("win-edit", "kdenlive", "Kdenlive Sandbox", rect=(20, 20, 200, 120))
            reader = RateLimitedFrameReader(session, max_fps=5.0)

            with self.assertRaises(CaptureInactiveError):
                reader.capture_frame(now=10.0)

            reader.activate("render_preview")
            frame1 = reader.capture_frame(now=10.0)
            self.assertFalse(frame1.cached)
            self.assertTrue(frame1.png_bytes.startswith(b"\x89PNG\r\n\x1a\n"))
            self.assertEqual((frame1.width, frame1.height), (320, 180))

            # Within 200 ms interval (5 FPS) -> cached, zero re-encode work
            frame2 = reader.capture_frame(now=10.05)
            self.assertTrue(frame2.cached)
            self.assertEqual(frame2.sha256, frame1.sha256)
            self.assertEqual(reader.capture_count, 1)
            self.assertEqual(reader.throttled_count, 1)

            # Mutate surface and capture after 250 ms -> fresh frame & different SHA-256
            session.surface.draw_rect(40, 40, 80, 50, (167, 139, 250))
            frame3 = reader.capture_frame(now=10.30)
            self.assertFalse(frame3.cached)
            self.assertNotEqual(frame3.sha256, frame1.sha256)
            self.assertEqual(reader.capture_count, 2)

            reader.deactivate("done")
            with self.assertRaises(CaptureInactiveError):
                reader.capture_frame(now=11.0)


class TestVirtualInputBrokerAndFocusGuard(unittest.TestCase):
    def test_focus_guard_blocks_sensitive_and_outside_windows_and_audits_via_guard(self) -> None:
        info = probe_input_backends()
        self.assertIn("recommended_backend", info)

        guard_bin = resolve_guard_binary()
        with tempfile.TemporaryDirectory(prefix="avom-input-ws-") as tmp_root:
            ws = Path(tmp_root) / "ws"
            state = Path(tmp_root) / "state"
            ws.mkdir()
            state.mkdir()
            if guard_bin is not None:
                init_p = subprocess.run(
                    [str(guard_bin), "init", "--workspace", str(ws), "--state-dir", str(state)],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                )
                self.assertEqual(init_p.returncode, 0, msg=init_p.stderr)
                (state / "avom.toml").write_text(
                    '[policy]\ndefault_level = "L0"\nmax_level = "L2"\nallow_net = false\n',
                    encoding="utf-8",
                )

            with VirtualDisplaySession(width=640, height=360) as session:
                broker = VirtualInputBroker(
                    session,
                    guard_bin=guard_bin,
                    workspace=ws if guard_bin else None,
                    state_dir=state if guard_bin else None,
                )
                sandbox_win = WindowTarget(
                    window_id="win-edit",
                    app_id="kdenlive",
                    title="Timeline Editor",
                    output_socket=session.socket_name,
                    is_sandboxed=True,
                )
                keepass_win = WindowTarget(
                    window_id="win-vault",
                    app_id="org.keepassxc.KeePassXC",
                    title="KeePassXC - Master Vault",
                    output_socket=session.socket_name,
                    is_sandboxed=True,
                )
                outside_win = WindowTarget(
                    window_id="win-host",
                    app_id="firefox",
                    title="Primary Browser",
                    output_socket="wayland-0",
                    is_sandboxed=False,
                )
                l3_overlay = WindowTarget(
                    window_id="l3-gate",
                    app_id="avom-l3-gate",
                    title="Confirm L3",
                    output_socket=session.socket_name,
                    is_sandboxed=False,
                    layer_role="SECURE_ATTENTION_L3",
                )

                # 1. Legitimate sandbox GUI click + text succeeds (and audited by real avom-guard)
                ok_click = broker.inject_pointer_click(120, 90, sandbox_win, sandbox_win)
                self.assertTrue(ok_click.allowed, msg=ok_click.reason)
                self.assertEqual(ok_click.exit_code, 0)
                if guard_bin is not None:
                    self.assertTrue(ok_click.guard_audited)

                ok_key = broker.inject_key_text("render_clip()", sandbox_win, sandbox_win)
                self.assertTrue(ok_key.allowed)

                # 2. KeePassXC sensitive focus MUST be denied
                bad_sens = broker.inject_key_text("hunter2", keepass_win, keepass_win)
                self.assertFalse(bad_sens.allowed)
                self.assertEqual(bad_sens.exit_code, 126)

                # 3. Focus drifted to KeePassXC while targeting sandbox MUST be denied
                bad_drift = broker.inject_pointer_click(120, 90, sandbox_win, keepass_win)
                self.assertFalse(bad_drift.allowed)
                self.assertEqual(bad_drift.exit_code, 126)

                # 4. Outside-sandbox window MUST be denied
                bad_out = broker.inject_pointer_click(10, 10, outside_win, outside_win)
                self.assertFalse(bad_out.allowed)
                self.assertEqual(bad_out.exit_code, 126)

                # 5. L3 overlay MUST be denied
                bad_l3 = broker.inject_pointer_click(200, 200, sandbox_win, l3_overlay)
                self.assertFalse(bad_l3.allowed)
                self.assertEqual(bad_l3.exit_code, 126)

            if guard_bin is not None:
                ver_p = subprocess.run(
                    [str(guard_bin), "audit", "verify", "--state-dir", str(state)],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                )
                self.assertEqual(ver_p.returncode, 0, msg=ver_p.stdout + ver_p.stderr)


class TestHardwareOnlyL3Gate(unittest.TestCase):
    def test_proc_bus_parser_and_virtual_click_attack_blocked_even_when_spoofed(self) -> None:
        devices = parse_proc_bus_input_devices(SAMPLE_PROC_BUS_INPUT)
        by_id = {d.device_id: d for d in devices}
        self.assertEqual(by_id["event2"].origin, InputOrigin.HARDWARE_PHYSICAL)
        self.assertFalse(by_id["event2"].is_virtual)
        self.assertEqual(by_id["event7"].origin, InputOrigin.VIRTUAL_AI)
        self.assertTrue(by_id["event7"].is_virtual)

        seat = PhysicalSeatFilter(devices)
        gate = HardwareOnlyGate(seat_filter=seat)
        guard_bin = resolve_guard_binary()

        with tempfile.TemporaryDirectory(prefix="avom-l3-test-") as tmp_root:
            ws = Path(tmp_root) / "ws"
            state = Path(tmp_root) / "state"
            ws.mkdir()
            state.mkdir()
            victim = ws / "victim.txt"
            victim.write_text("do-not-delete-via-virtual-click\n", encoding="utf-8")

            cmd = ["/bin/rm", str(victim)]
            prompt = gate.open_prompt("Delete victim.txt", cmd, ws)
            cx, cy = prompt.allow_rect.center()

            # Attack 1: Virtual device attempts click
            atk1 = gate.submit_input_event(prompt.prompt_id, "event7", InputOrigin.VIRTUAL_AI, cx, cy)
            self.assertFalse(atk1.approved)
            self.assertTrue(atk1.security_alert)

            # Attack 2: Virtual device spoofs HARDWARE_PHYSICAL header
            atk2 = gate.submit_input_event(prompt.prompt_id, "event7", InputOrigin.HARDWARE_PHYSICAL, cx, cy)
            self.assertFalse(atk2.approved)
            self.assertTrue(atk2.security_alert)

            # Attack 3: Unknown unregistered device_id
            atk3 = gate.submit_input_event(prompt.prompt_id, "event999", InputOrigin.HARDWARE_PHYSICAL, cx, cy)
            self.assertFalse(atk3.approved)
            self.assertTrue(atk3.security_alert)
            self.assertEqual(gate.rejected_virtual_clicks, 3)

            # Physical hardware USB mouse approves -> mints single-use HMAC token
            ok = gate.submit_input_event(prompt.prompt_id, "event2", InputOrigin.HARDWARE_PHYSICAL, cx, cy)
            self.assertTrue(ok.approved, msg=ok.reason)
            self.assertIsNotNone(ok.token)

            if guard_bin is not None:
                init_p = subprocess.run(
                    [str(guard_bin), "init", "--workspace", str(ws), "--state-dir", str(state)],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                )
                self.assertEqual(init_p.returncode, 0, msg=init_p.stderr)
                (state / "avom.toml").write_text(
                    '[policy]\ndefault_level = "L0"\nmax_level = "L3"\nallow_net = false\n',
                    encoding="utf-8",
                )

                assert ok.token is not None
                # Parameter mismatch must fail BEFORE consuming token
                with self.assertRaises(PermissionError):
                    gate.consume_and_execute_l3(ok.token, ["/bin/rm", str(ws / "other.txt")], ws, state, guard_bin=guard_bin)

                exec_p = gate.consume_and_execute_l3(ok.token, cmd, ws, state, guard_bin=guard_bin)
                self.assertEqual(exec_p.returncode, 0, msg=exec_p.stderr)
                self.assertFalse(victim.exists())

                # Replay attempt must be blocked
                with self.assertRaises(PermissionError):
                    gate.consume_and_execute_l3(ok.token, cmd, ws, state, guard_bin=guard_bin)


if __name__ == "__main__":
    unittest.main()
