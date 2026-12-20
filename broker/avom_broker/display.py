"""Isolated Headless Wayland Display Broker for AVOM OS (AVOM-28)."""

from __future__ import annotations

import glob
import json
import os
import shutil
import socket
import subprocess
import tempfile
import threading
import time
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class DisplayCapabilities:
    """Host display & compositor capability summary."""

    xdg_runtime_dir: str | None
    primary_wayland_display: str | None
    x11_display: str | None
    wslg_present: bool
    drm_render_nodes: list[str]
    has_weston: bool
    has_sway: bool
    has_cage: bool
    vmsvga_detected: bool
    recommended_backend: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _read_text_safe(path: str) -> str:
    try:
        return Path(path).read_text(encoding="utf-8", errors="ignore").strip()
    except OSError:
        return ""


def detect_vmsvga_environment(
    product_name: str | None = None,
    sys_vendor: str | None = None,
    modules_text: str | None = None,
) -> bool:
    """Return True when running inside VirtualBox or on VMSVGA/vmwgfx graphics."""
    p = (product_name if product_name is not None else _read_text_safe("/sys/class/dmi/id/product_name")).lower()
    v = (sys_vendor if sys_vendor is not None else _read_text_safe("/sys/class/dmi/id/sys_vendor")).lower()
    m = (modules_text if modules_text is not None else _read_text_safe("/proc/modules")).lower()
    return ("virtualbox" in p) or ("innotek" in v) or ("oracle" in v) or ("vboxguest" in m) or ("vmwgfx" in m)


def probe_display_environment(
    dmi_product: str | None = None,
    dmi_vendor: str | None = None,
    modules_text: str | None = None,
) -> DisplayCapabilities:
    """Inspect Wayland/DRM/VirtualBox VMSVGA capabilities without side effects."""
    has_weston = bool(shutil.which("weston"))
    has_sway = bool(shutil.which("sway"))
    has_cage = bool(shutil.which("cage"))
    vmsvga = detect_vmsvga_environment(dmi_product, dmi_vendor, modules_text)

    if has_weston:
        recommended = "weston-headless"
    elif has_sway:
        recommended = "sway-pixman-headless"
    else:
        recommended = "wayland-shim"

    return DisplayCapabilities(
        xdg_runtime_dir=os.environ.get("XDG_RUNTIME_DIR"),
        primary_wayland_display=os.environ.get("WAYLAND_DISPLAY"),
        x11_display=os.environ.get("DISPLAY"),
        wslg_present=os.path.exists("/mnt/wslg"),
        drm_render_nodes=sorted(glob.glob("/dev/dri/renderD*")),
        has_weston=has_weston,
        has_sway=has_sway,
        has_cage=has_cage,
        vmsvga_detected=vmsvga,
        recommended_backend=recommended,
    )


@dataclass
class SurfaceWindow:
    """Tracked window inside the virtual broker surface."""

    window_id: str
    app_id: str
    title: str
    rect: tuple[int, int, int, int] = (40, 40, 480, 320)
    is_sandboxed: bool = True
    sensitive: bool = False
    layer_role: str = "APP"


class VirtualSurface:
    """Offscreen RGB framebuffer and window registry for isolated GUI apps."""

    def __init__(self, width: int = 1280, height: int = 720) -> None:
        if width <= 0 or height <= 0:
            raise ValueError("Surface dimensions must be positive")
        self.width = width
        self.height = height
        # Astral Abyssal Indigo (#0A0B12) baseline background
        pixel = bytes((10, 11, 18))
        self.rgb_bytes = bytearray(pixel * (width * height))
        self._lock = threading.Lock()
        self.windows: dict[str, SurfaceWindow] = {}
        self.focused_window_id: str | None = None
        self.events: list[dict[str, Any]] = []

    def draw_rect(self, x: int, y: int, w: int, h: int, rgb: tuple[int, int, int]) -> None:
        """Draw a clipped solid rectangle onto the RGB framebuffer."""
        r, g, b = (int(rgb[0]) & 0xFF, int(rgb[1]) & 0xFF, int(rgb[2]) & 0xFF)
        x0 = max(0, x)
        y0 = max(0, y)
        x1 = min(self.width, x + w)
        y1 = min(self.height, y + h)
        if x0 >= x1 or y0 >= y1:
            return
        row_bytes = bytes((r, g, b)) * (x1 - x0)
        stride = self.width * 3
        with self._lock:
            for row in range(y0, y1):
                start = row * stride + x0 * 3
                self.rgb_bytes[start : start + len(row_bytes)] = row_bytes

    def register_window(
        self,
        window_id: str,
        app_id: str,
        title: str,
        rect: tuple[int, int, int, int] = (40, 40, 480, 320),
        is_sandboxed: bool = True,
        sensitive: bool = False,
        layer_role: str = "APP",
        focus: bool = True,
    ) -> SurfaceWindow:
        win = SurfaceWindow(
            window_id=window_id,
            app_id=app_id,
            title=title,
            rect=rect,
            is_sandboxed=is_sandboxed,
            sensitive=sensitive,
            layer_role=layer_role,
        )
        with self._lock:
            self.windows[window_id] = win
            if focus or self.focused_window_id is None:
                self.focused_window_id = window_id
        # Paint subtle window chrome on surface for realistic frame captures
        wx, wy, ww, wh = rect
        self.draw_rect(wx, wy, ww, wh, (18, 20, 28))
        accent = (167, 139, 250) if is_sandboxed else (239, 68, 68)
        self.draw_rect(wx, wy, ww, 4, accent)
        return win

    def set_focus(self, window_id: str) -> SurfaceWindow:
        with self._lock:
            if window_id not in self.windows:
                raise KeyError(f"Unknown window_id: {window_id}")
            self.focused_window_id = window_id
            return self.windows[window_id]

    def get_active_window(self) -> SurfaceWindow | None:
        with self._lock:
            if self.focused_window_id is None:
                return None
            return self.windows.get(self.focused_window_id)

    def record_input_event(self, event: dict[str, Any]) -> None:
        with self._lock:
            self.events.append(dict(event))

    def snapshot_rgb(self) -> bytes:
        with self._lock:
            return bytes(self.rgb_bytes)


class WaylandShimServer:
    """AF_UNIX JSON-over-stream control socket simulating an isolated compositor."""

    def __init__(self, socket_path: Path, surface: VirtualSurface) -> None:
        self.socket_path = Path(socket_path)
        self.surface = surface
        self._sock: socket.socket | None = None
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        if self.socket_path.exists():
            self.socket_path.unlink()
        srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        srv.bind(str(self.socket_path))
        os.chmod(self.socket_path, 0o600)
        srv.listen(16)
        srv.settimeout(0.1)
        self._sock = srv
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._serve_loop, daemon=True)
        self._thread.start()

    def _serve_loop(self) -> None:
        assert self._sock is not None
        while not self._stop_event.is_set():
            try:
                conn, _ = self._sock.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            with conn:
                self._handle_connection(conn)

    def _handle_connection(self, conn: socket.socket) -> None:
        buf = b""
        while not self._stop_event.is_set():
            chunk = conn.recv(65536)
            if not chunk:
                break
            buf += chunk
            while b"\n" in buf:
                line, buf = buf.split(b"\n", 1)
                if not line.strip():
                    continue
                resp = self._dispatch_json(line.decode("utf-8", errors="replace"))
                conn.sendall((json.dumps(resp) + "\n").encode("utf-8"))

    def _dispatch_json(self, raw: str) -> dict[str, Any]:
        try:
            req = json.loads(raw)
        except json.JSONDecodeError as exc:
            return {"ok": False, "error": f"invalid json: {exc}"}

        op = str(req.get("op", "")).upper()
        if op == "PING":
            return {"ok": True, "pong": True, "socket": str(self.socket_path)}
        if op == "REGISTER_WINDOW":
            rect = tuple(req.get("rect", [40, 40, 480, 320]))
            win = self.surface.register_window(
                window_id=str(req["window_id"]),
                app_id=str(req.get("app_id", "sandbox-app")),
                title=str(req.get("title", "AVOM App")),
                rect=(int(rect[0]), int(rect[1]), int(rect[2]), int(rect[3])),
                is_sandboxed=bool(req.get("is_sandboxed", True)),
                sensitive=bool(req.get("sensitive", False)),
                layer_role=str(req.get("layer_role", "APP")),
                focus=bool(req.get("focus", True)),
            )
            return {"ok": True, "window_id": win.window_id}
        if op == "DRAW_RECT":
            rgb = req.get("rgb", [167, 139, 250])
            self.surface.draw_rect(
                int(req["x"]),
                int(req["y"]),
                int(req["w"]),
                int(req["h"]),
                (int(rgb[0]), int(rgb[1]), int(rgb[2])),
            )
            return {"ok": True}
        if op == "INJECT_EVENT":
            self.surface.record_input_event(req.get("event", {}))
            return {"ok": True, "event_count": len(self.surface.events)}
        if op == "GET_EVENTS":
            return {"ok": True, "events": list(self.surface.events)}
        if op == "STATUS":
            return {
                "ok": True,
                "width": self.surface.width,
                "height": self.surface.height,
                "window_count": len(self.surface.windows),
                "focused_window_id": self.surface.focused_window_id,
            }
        return {"ok": False, "error": f"unknown op: {op}"}

    def stop(self) -> None:
        self._stop_event.set()
        if self._sock is not None:
            try:
                self._sock.close()
            except OSError:
                pass
            self._sock = None
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=1.5)
        self._thread = None
        if self.socket_path.exists():
            try:
                self.socket_path.unlink()
            except OSError:
                pass


def _terminate_proc(proc: subprocess.Popen[Any], timeout: float = 1.5) -> None:
    if proc.poll() is not None:
        return
    proc.terminate()
    try:
        proc.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait(timeout=1.5)


class VirtualDisplaySession:
    """Manages an isolated virtual Wayland output and its sandboxed GUI clients."""

    def __init__(
        self,
        width: int = 1280,
        height: int = 720,
        runtime_base: str | Path | None = None,
    ) -> None:
        self.width = width
        self.height = height
        base = Path(runtime_base) if runtime_base else Path(tempfile.gettempdir())
        self.session_id = uuid.uuid4().hex[:8]
        self.session_dir = Path(tempfile.mkdtemp(prefix=f"avom-disp-{self.session_id}-", dir=base))
        os.chmod(self.session_dir, 0o700)
        self.socket_name = f"avom-wayland-{self.session_id}"
        self.socket_path = self.session_dir / self.socket_name
        self.surface = VirtualSurface(width=width, height=height)
        self.backend_used: str | None = None
        self.compositor_proc: subprocess.Popen[str] | None = None
        self._shim: WaylandShimServer | None = None
        self._clients: list[subprocess.Popen[str]] = []
        self._started = False

    def __enter__(self) -> "VirtualDisplaySession":
        self.start()
        return self

    def __exit__(self, *_exc: object) -> None:
        self.stop()

    def _wait_for_socket(self, timeout: float = 2.0) -> bool:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if self.socket_path.exists():
                return True
            if self.compositor_proc and self.compositor_proc.poll() is not None:
                return False
            time.sleep(0.05)
        return self.socket_path.exists()

    def start(self, backend: str = "auto") -> str:
        """Start an isolated headless compositor (or WaylandShimServer fallback)."""
        if self._started:
            return self.backend_used or "wayland-shim"

        env = {**os.environ, "XDG_RUNTIME_DIR": str(self.session_dir)}
        env.pop("DISPLAY", None)
        env.pop("WAYLAND_DISPLAY", None)

        if backend in ("auto", "weston-headless") and shutil.which("weston"):
            proc = subprocess.Popen(
                [
                    "weston",
                    "--backend=headless",
                    f"--socket={self.socket_name}",
                    f"--width={self.width}",
                    f"--height={self.height}",
                    "--idle-time=0",
                ],
                env=env,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                text=True,
            )
            self.compositor_proc = proc
            if self._wait_for_socket(timeout=2.5):
                self.backend_used = "weston-headless"
                self._started = True
                return self.backend_used
            _terminate_proc(proc)
            self.compositor_proc = None
            if backend == "weston-headless":
                raise RuntimeError("weston-headless failed to open isolated Wayland socket")

        if backend == "sway" and shutil.which("sway"):
            env["WLR_BACKENDS"] = "headless"
            env["WLR_RENDERER"] = "pixman"
            env["WAYLAND_DISPLAY"] = self.socket_name
            proc = subprocess.Popen(
                ["sway", "--unsupported-gpu"],
                env=env,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                text=True,
            )
            self.compositor_proc = proc
            if self._wait_for_socket(timeout=2.5):
                self.backend_used = "sway-pixman-headless"
                self._started = True
                return self.backend_used
            _terminate_proc(proc)
            self.compositor_proc = None
            raise RuntimeError("sway headless pixman failed to start")

        shim = WaylandShimServer(self.socket_path, self.surface)
        shim.start()
        self._shim = shim
        self.backend_used = "wayland-shim"
        self._started = True
        return self.backend_used

    def client_env(self, extra: dict[str, str] | None = None) -> dict[str, str]:
        """Return an isolated subprocess environment stripped of host X11 DISPLAY."""
        env = dict(os.environ)
        env.pop("DISPLAY", None)
        env["XDG_RUNTIME_DIR"] = str(self.session_dir)
        env["WAYLAND_DISPLAY"] = self.socket_name
        env["AVOM_BROKER_SOCKET"] = str(self.socket_path)
        env["GDK_BACKEND"] = "wayland"
        env["QT_QPA_PLATFORM"] = "wayland"
        if extra:
            env.update(extra)
        return env

    def launch_client(
        self,
        command: list[str],
        env_extra: dict[str, str] | None = None,
        stdout: int | None = subprocess.PIPE,
        stderr: int | None = subprocess.PIPE,
    ) -> subprocess.Popen[str]:
        """Launch a GUI or Wayland client isolated to this virtual display."""
        if not self._started:
            raise RuntimeError("VirtualDisplaySession must be started before launching clients")
        proc = subprocess.Popen(
            command,
            env=self.client_env(env_extra),
            stdout=stdout,
            stderr=stderr,
            text=True,
        )
        self._clients.append(proc)
        return proc

    def send_shim_command(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Send one JSON command directly to the WaylandShimServer socket."""
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as cli:
            cli.connect(str(self.socket_path))
            cli.sendall((json.dumps(payload) + "\n").encode("utf-8"))
            data = b""
            while not data.endswith(b"\n"):
                chunk = cli.recv(65536)
                if not chunk:
                    break
                data += chunk
        return json.loads(data.decode("utf-8"))

    def active_pids(self) -> list[int]:
        pids = [p.pid for p in self._clients if p.poll() is None]
        if self.compositor_proc and self.compositor_proc.poll() is None:
            pids.append(self.compositor_proc.pid)
        return pids

    def stop(self) -> None:
        """Stop all client apps and compositor, cleaning up sockets without zombies."""
        for proc in self._clients:
            _terminate_proc(proc)
        self._clients.clear()

        if self.compositor_proc is not None:
            _terminate_proc(self.compositor_proc)
            self.compositor_proc = None

        if self._shim is not None:
            self._shim.stop()
            self._shim = None

        if self.session_dir.exists():
            shutil.rmtree(self.session_dir, ignore_errors=True)
        self._started = False
