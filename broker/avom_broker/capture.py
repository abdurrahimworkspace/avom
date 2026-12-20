"""PipeWire capability probe and rate-limited headless PNG capture (AVOM-32)."""

from __future__ import annotations

import glob
import hashlib
import os
import shutil
import struct
import subprocess
import time
import zlib
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from .display import VirtualDisplaySession


class CaptureInactiveError(RuntimeError):
    """Raised when frame capture is attempted while visual mode is idle."""


@dataclass(frozen=True)
class CaptureCapabilities:
    """Host screen-capture capability report."""

    has_pipewire: bool
    has_pw_cli: bool
    has_wireplumber: bool
    has_grim: bool
    pipewire_socket: str | None
    drm_render_nodes: list[str]
    dmabuf_candidate: bool
    recommended_backend: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def probe_capture_capabilities(xdg_runtime_dir: str | None = None) -> CaptureCapabilities:
    """Inspect PipeWire, DMA-BUF render nodes, and wlroots grim availability."""
    rt = xdg_runtime_dir if xdg_runtime_dir is not None else os.environ.get("XDG_RUNTIME_DIR", "")
    pw_sock_path = Path(rt) / "pipewire-0" if rt else None
    pw_sock = str(pw_sock_path) if (pw_sock_path and pw_sock_path.exists()) else None
    has_pipewire = bool(shutil.which("pipewire"))
    has_pw_cli = bool(shutil.which("pw-cli"))
    has_wireplumber = bool(shutil.which("wireplumber"))
    has_grim = bool(shutil.which("grim"))
    drm_nodes = sorted(glob.glob("/dev/dri/renderD*"))
    dmabuf_candidate = bool(pw_sock and drm_nodes)

    if dmabuf_candidate and has_pw_cli:
        recommended = "pipewire_dmabuf"
    elif has_grim:
        recommended = "grim_wayland"
    else:
        recommended = "headless_framebuffer"

    return CaptureCapabilities(
        has_pipewire=has_pipewire,
        has_pw_cli=has_pw_cli,
        has_wireplumber=has_wireplumber,
        has_grim=has_grim,
        pipewire_socket=pw_sock,
        drm_render_nodes=drm_nodes,
        dmabuf_candidate=dmabuf_candidate,
        recommended_backend=recommended,
    )


def _png_chunk(tag: bytes, payload: bytes) -> bytes:
    length = struct.pack("!I", len(payload))
    crc = struct.pack("!I", zlib.crc32(tag + payload) & 0xFFFFFFFF)
    return length + tag + payload + crc


def encode_rgb_to_png(width: int, height: int, rgb_bytes: bytes | bytearray) -> bytes:
    """Encode raw packed RGB24 pixel bytes into a valid PNG image."""
    expected_len = width * height * 3
    if len(rgb_bytes) != expected_len:
        raise ValueError(f"Expected {expected_len} RGB bytes, got {len(rgb_bytes)}")

    stride = width * 3
    raw_rows = bytearray()
    mv = memoryview(rgb_bytes)
    for row in range(height):
        raw_rows.append(0)  # Filter type 0 (None)
        raw_rows.extend(mv[row * stride : (row + 1) * stride])

    ihdr = struct.pack("!IIBBBBB", width, height, 8, 2, 0, 0, 0)
    idat = zlib.compress(bytes(raw_rows), level=1)
    return (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"IDAT", idat)
        + _png_chunk(b"IEND", b"")
    )


@dataclass(frozen=True)
class CapturedFrame:
    """Single captured frame returned by RateLimitedFrameReader."""

    width: int
    height: int
    png_bytes: bytes
    sha256: str
    backend: str
    timestamp: float
    cached: bool

    @property
    def byte_len(self) -> int:
        return len(self.png_bytes)


class RateLimitedFrameReader:
    """On-demand FPS-capped frame reader with zero idle capture overhead."""

    def __init__(self, display_session: VirtualDisplaySession, max_fps: float = 5.0) -> None:
        if max_fps <= 0:
            raise ValueError("max_fps must be positive")
        self.display_session = display_session
        self.max_fps = max_fps
        self.active = False
        self.capture_count = 0
        self.throttled_count = 0
        self.audit_events: list[dict[str, Any]] = []
        self._last_capture_ts: float | None = None
        self._last_frame: CapturedFrame | None = None

    def activate(self, reason: str = "gui_task_started") -> None:
        self.active = True
        self.audit_events.append({"event": "capture_activated", "reason": reason, "ts": time.monotonic()})

    def deactivate(self, reason: str = "gui_task_completed") -> None:
        self.active = False
        self.audit_events.append({"event": "capture_deactivated", "reason": reason, "ts": time.monotonic()})

    def _capture_from_compositor_or_surface(self) -> tuple[bytes, str]:
        if (
            self.display_session.backend_used in ("weston-headless", "sway-pixman-headless")
            and shutil.which("grim")
        ):
            proc = subprocess.run(
                ["grim", "-"],
                env=self.display_session.client_env(),
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
            )
            if proc.returncode == 0 and proc.stdout.startswith(b"\x89PNG\r\n\x1a\n"):
                return proc.stdout, "grim_wayland"

        rgb = self.display_session.surface.snapshot_rgb()
        png = encode_rgb_to_png(self.display_session.width, self.display_session.height, rgb)
        return png, "headless_framebuffer"

    def capture_frame(self, now: float | None = None) -> CapturedFrame:
        """Capture one frame respecting activation state and FPS budget."""
        if not self.active:
            raise CaptureInactiveError(
                "Visual capture is inactive; zero CPU polling enforced when idle."
            )

        ts = time.monotonic() if now is None else now
        min_interval = 1.0 / self.max_fps
        if self._last_frame is not None and self._last_capture_ts is not None:
            if (ts - self._last_capture_ts) < min_interval:
                self.throttled_count += 1
                self.audit_events.append(
                    {"event": "capture_throttled", "ts": ts, "sha256": self._last_frame.sha256}
                )
                return CapturedFrame(
                    width=self._last_frame.width,
                    height=self._last_frame.height,
                    png_bytes=self._last_frame.png_bytes,
                    sha256=self._last_frame.sha256,
                    backend=self._last_frame.backend,
                    timestamp=ts,
                    cached=True,
                )

        png_bytes, backend = self._capture_from_compositor_or_surface()
        digest = hashlib.sha256(png_bytes).hexdigest()
        frame = CapturedFrame(
            width=self.display_session.width,
            height=self.display_session.height,
            png_bytes=png_bytes,
            sha256=digest,
            backend=backend,
            timestamp=ts,
            cached=False,
        )
        self._last_capture_ts = ts
        self._last_frame = frame
        self.capture_count += 1
        self.audit_events.append(
            {"event": "frame_captured", "ts": ts, "backend": backend, "sha256": digest, "bytes": len(png_bytes)}
        )
        return frame
