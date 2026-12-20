"""Isolated Virtual Input Broker, Focus Guard, and avom-guard Audit Bridge (AVOM-35)."""

from __future__ import annotations

import os
import shutil
import subprocess
import time
from dataclasses import asdict, dataclass
from enum import Enum
from pathlib import Path
from typing import Any, Iterable

from .display import SurfaceWindow, VirtualDisplaySession


class InputOrigin(str, Enum):
    """Classification of physical vs AI-synthesized input devices."""

    HARDWARE_PHYSICAL = "hardware_physical"
    VIRTUAL_AI = "virtual_ai"


@dataclass(frozen=True)
class InputDeviceDescriptor:
    """Metadata describing an input device from /proc/bus/input/devices or libinput."""

    device_id: str
    name: str
    bus: str
    phys: str
    handlers: tuple[str, ...]
    origin: InputOrigin
    seat: str
    is_virtual: bool


@dataclass(frozen=True)
class WindowTarget:
    """Window security metadata evaluated by FocusGuard before virtual input."""

    window_id: str
    app_id: str
    title: str
    output_socket: str
    is_sandboxed: bool = True
    sensitive: bool = False
    layer_role: str = "APP"

    @classmethod
    def from_surface_window(cls, win: SurfaceWindow, output_socket: str) -> "WindowTarget":
        return cls(
            window_id=win.window_id,
            app_id=win.app_id,
            title=win.title,
            output_socket=output_socket,
            is_sandboxed=win.is_sandboxed,
            sensitive=win.sensitive,
            layer_role=win.layer_role,
        )


class FocusGuardViolation(PermissionError):
    """Raised when FocusGuard blocks virtual input toward a protected window."""


@dataclass(frozen=True)
class InputDispatchResult:
    """Outcome of a virtual pointer or keyboard dispatch attempt."""

    allowed: bool
    exit_code: int
    reason: str
    guard_audited: bool
    event: dict[str, Any]
    guard_stdout: str = ""
    guard_stderr: str = ""


SENSITIVE_WINDOW_PATTERNS: tuple[str, ...] = (
    "keepass",
    "1password",
    "bitwarden",
    "gnome-keyring",
    "polkit",
    "pinentry",
    "bank",
    "login",
    "oauth",
    "password",
    "wallet",
    "sudo",
)


class FocusGuard:
    """Deterministic focus isolation policy blocking virtual AI input on sensitive windows."""

    def __init__(self, sensitive_patterns: Iterable[str] = SENSITIVE_WINDOW_PATTERNS) -> None:
        self.sensitive_patterns = tuple(p.lower() for p in sensitive_patterns)

    def _matches_sensitive(self, win: WindowTarget) -> str | None:
        if win.sensitive:
            return "explicit_sensitive_flag"
        haystack = f"{win.app_id} {win.title}".lower()
        for pat in self.sensitive_patterns:
            if pat in haystack:
                return f"sensitive_pattern:{pat}"
        return None

    def evaluate(
        self,
        target_window: WindowTarget,
        active_window: WindowTarget | None,
        allowed_socket: str,
    ) -> tuple[bool, str]:
        if active_window is None:
            return False, "Focus Guard blocked input: no active window focused on sandbox output."
        if active_window.layer_role == "SECURE_ATTENTION_L3":
            return False, "Focus Guard blocked input: virtual AI input forbidden on SECURE_ATTENTION_L3 gate."
        if not target_window.is_sandboxed or target_window.output_socket != allowed_socket:
            return False, "Focus Guard blocked input: target window is outside isolated sandbox output."
        sens_match = self._matches_sensitive(active_window)
        if sens_match is not None:
            return False, f"Focus Guard blocked input: active window is protected ({sens_match})."
        if active_window.window_id != target_window.window_id:
            return False, (
                f"Focus Guard blocked input: active focus '{active_window.window_id}' "
                f"differs from target '{target_window.window_id}'."
            )
        return True, "Focus Guard verified isolated sandbox window."


def probe_input_backends() -> dict[str, Any]:
    """Probe virtual input backend readiness without requiring root."""
    uinput = Path("/dev/uinput")
    uinput_exists = uinput.exists()
    uinput_rw = bool(uinput_exists and os.access(uinput, os.R_OK | os.W_OK))
    euid = os.geteuid() if hasattr(os, "geteuid") else -1
    return {
        "uinput_exists": uinput_exists,
        "uinput_rw": uinput_rw,
        "has_ydotool": bool(shutil.which("ydotool")),
        "has_wtype": bool(shutil.which("wtype")),
        "has_libinput": bool(shutil.which("libinput")),
        "non_root_user": euid != 0,
        "recommended_backend": "wayland_shim_ei",
    }


def resolve_guard_binary(explicit: str | Path | None = None) -> Path | None:
    """Locate an executable Linux avom-guard binary if present."""
    candidates = [
        explicit,
        os.environ.get("AVOM_GUARD_BIN"),
        "/home/alim/.local/bin/avom-guard",
        "/tmp/avom-guard",
        Path(__file__).resolve().parents[2] / "guard/target/x86_64-unknown-linux-musl/release/avom-guard",
    ]
    for cand in candidates:
        if not cand:
            continue
        p = Path(cand)
        if p.is_file() and os.access(p, os.X_OK):
            return p
    return None


class VirtualInputBroker:
    """Mediates virtual pointer & keyboard injection through FocusGuard and avom-guard."""

    def __init__(
        self,
        display_session: VirtualDisplaySession,
        focus_guard: FocusGuard | None = None,
        guard_bin: str | Path | None = None,
        workspace: str | Path | None = None,
        state_dir: str | Path | None = None,
    ) -> None:
        self.display_session = display_session
        self.focus_guard = focus_guard or FocusGuard()
        self.guard_bin = resolve_guard_binary(guard_bin)
        self.workspace = Path(workspace) if workspace else None
        self.state_dir = Path(state_dir) if state_dir else None
        self.audit_events: list[dict[str, Any]] = []

    def _run_guard_check(
        self,
        level: str,
        taints: Iterable[str],
        marker: str,
    ) -> tuple[bool, int, str, str]:
        if not (self.guard_bin and self.workspace and self.state_dir):
            return False, 0, "", ""

        cmd = [
            str(self.guard_bin),
            "run",
            "--workspace",
            str(self.workspace),
            "--state-dir",
            str(self.state_dir),
            "--level",
            level,
        ]
        for t in taints:
            cmd.extend(["--taint", t])
        cmd.extend(["--", "/bin/echo", marker])

        proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        return True, proc.returncode, proc.stdout, proc.stderr

    def _dispatch(
        self,
        kind: str,
        payload: dict[str, Any],
        target_window: WindowTarget,
        active_window: WindowTarget | None,
        level: str,
        taints: Iterable[str],
    ) -> InputDispatchResult:
        allowed, reason = self.focus_guard.evaluate(
            target_window=target_window,
            active_window=active_window,
            allowed_socket=self.display_session.socket_name,
        )
        event = {
            "kind": kind,
            "origin": InputOrigin.VIRTUAL_AI.value,
            "target_window_id": target_window.window_id,
            "active_window_id": active_window.window_id if active_window else None,
            "ts": time.monotonic(),
            **payload,
        }

        if not allowed:
            self.audit_events.append({"decision": "DENY", "reason": reason, "event": event})
            return InputDispatchResult(
                allowed=False,
                exit_code=126,
                reason=reason,
                guard_audited=False,
                event=event,
            )

        guarded, rc, out, err = self._run_guard_check(
            level=level,
            taints=taints,
            marker=f"AVOM_GUI_{kind.upper()}:{target_window.window_id}",
        )
        if guarded and rc != 0:
            deny_reason = f"avom-guard denied GUI input at {level} (exit {rc})"
            self.audit_events.append({"decision": "DENY", "reason": deny_reason, "event": event})
            return InputDispatchResult(
                allowed=False,
                exit_code=rc,
                reason=deny_reason,
                guard_audited=True,
                event=event,
                guard_stdout=out,
                guard_stderr=err,
            )

        self.display_session.surface.record_input_event(event)
        self.audit_events.append({"decision": "ALLOW", "reason": reason, "event": event})
        return InputDispatchResult(
            allowed=True,
            exit_code=0,
            reason=reason,
            guard_audited=guarded,
            event=event,
            guard_stdout=out,
            guard_stderr=err,
        )

    def inject_pointer_click(
        self,
        x: int,
        y: int,
        target_window: WindowTarget,
        active_window: WindowTarget | None,
        button: str = "left",
        level: str = "L1",
        taints: Iterable[str] = (),
    ) -> InputDispatchResult:
        """Inject a virtual pointer click if FocusGuard and avom-guard allow it."""
        return self._dispatch(
            kind="pointer_click",
            payload={"x": x, "y": y, "button": button},
            target_window=target_window,
            active_window=active_window,
            level=level,
            taints=taints,
        )

    def inject_key_text(
        self,
        text: str,
        target_window: WindowTarget,
        active_window: WindowTarget | None,
        level: str = "L1",
        taints: Iterable[str] = (),
    ) -> InputDispatchResult:
        """Inject virtual keyboard text if FocusGuard and avom-guard allow it."""
        return self._dispatch(
            kind="key_text",
            payload={"text": text},
            target_window=target_window,
            active_window=active_window,
            level=level,
            taints=taints,
        )
