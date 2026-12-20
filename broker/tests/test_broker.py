"""Unit and integration tests for AVOM Display & Input Broker (Sprint 3)."""

from __future__ import annotations

import json
import os
import stat
import sys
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


if __name__ == "__main__":
    unittest.main()
