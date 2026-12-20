"""Secure Attention Layer: Hardware-Only L3 Confirmation Gate (AVOM-39)."""

from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable

from .display import VirtualDisplaySession
from .input_broker import InputDeviceDescriptor, InputOrigin, resolve_guard_binary

VIRTUAL_NAME_TOKENS: tuple[str, ...] = ("uinput", "virtual", "libei", "ydotool", "eis")

SAMPLE_PROC_BUS_INPUT = """\
I: Bus=0003 Vendor=046d Product=c534 Version=0111
N: Name="Logitech USB Receiver Mouse"
P: Phys=usb-0000:00:14.0-1/input1
H: Handlers=mouse0 event2

I: Bus=0011 Vendor=0001 Product=0001 Version=ab41
N: Name="AT Translated Set 2 keyboard"
P: Phys=isa0060/serio0/input0
H: Handlers=sysrq kbd event0

I: Bus=0006 Vendor=0000 Product=0000 Version=0000
N: Name="avom-libei-virtual-pointer"
P: Phys=
H: Handlers=mouse1 event7
"""


def parse_proc_bus_input_devices(text: str) -> list[InputDeviceDescriptor]:
    """Parse Linux /proc/bus/input/devices and classify physical vs virtual devices."""
    devices: list[InputDeviceDescriptor] = []
    blocks = [b.strip() for b in text.strip().split("\n\n") if b.strip()]
    for idx, block in enumerate(blocks):
        bus = ""
        name = f"device-{idx}"
        phys = ""
        handlers: list[str] = []

        for line in block.splitlines():
            if line.startswith("I:"):
                for part in line[2:].split():
                    if part.startswith("Bus="):
                        bus = part.split("=", 1)[1].strip()
            elif line.startswith("N:"):
                if 'Name="' in line:
                    name = line.split('Name="', 1)[1].rsplit('"', 1)[0]
                else:
                    name = line[2:].strip()
            elif line.startswith("P:"):
                phys = line.split("Phys=", 1)[1].strip() if "Phys=" in line else ""
            elif line.startswith("H:"):
                rhs = line.split("Handlers=", 1)[1].strip() if "Handlers=" in line else ""
                handlers = rhs.split()

        ev_handlers = [h for h in handlers if h.startswith("event")]
        dev_id = ev_handlers[0] if ev_handlers else f"dev-{idx}"
        lowered = f"{name} {phys}".lower()
        is_virtual = (bus == "0006") or (phys == "") or any(t in lowered for t in VIRTUAL_NAME_TOKENS)

        devices.append(
            InputDeviceDescriptor(
                device_id=dev_id,
                name=name,
                bus=bus or "0000",
                phys=phys,
                handlers=tuple(handlers),
                origin=InputOrigin.VIRTUAL_AI if is_virtual else InputOrigin.HARDWARE_PHYSICAL,
                seat="seat-ai-virtual" if is_virtual else "seat0-physical",
                is_virtual=is_virtual,
            )
        )
    return devices


class PhysicalSeatFilter:
    """Strict libinput/seat0-physical allowlist rejecting virtual & unknown devices."""

    def __init__(self, devices: Iterable[InputDeviceDescriptor] = ()) -> None:
        self._devices: dict[str, InputDeviceDescriptor] = {d.device_id: d for d in devices}

    @classmethod
    def from_proc_bus_text(cls, text: str) -> "PhysicalSeatFilter":
        return cls(parse_proc_bus_input_devices(text))

    @classmethod
    def from_host_or_sample(cls) -> "PhysicalSeatFilter":
        proc_path = Path("/proc/bus/input/devices")
        if proc_path.exists():
            try:
                content = proc_path.read_text(encoding="utf-8", errors="ignore")
                parsed = parse_proc_bus_input_devices(content)
                if parsed:
                    return cls(parsed)
            except OSError:
                pass
        return cls.from_proc_bus_text(SAMPLE_PROC_BUS_INPUT)

    def register_device(self, desc: InputDeviceDescriptor) -> None:
        self._devices[desc.device_id] = desc

    def devices(self) -> list[InputDeviceDescriptor]:
        return list(self._devices.values())

    def verify_physical_device(
        self,
        device_id: str,
        claimed_origin: InputOrigin | None = None,
    ) -> tuple[bool, str]:
        """Fail-closed check: ignores spoofed claimed_origin and inspects registered device."""
        desc = self._devices.get(device_id)
        if desc is None:
            return False, f"Rejected unknown/unregistered device '{device_id}' on L3 Secure Attention Layer."
        if desc.is_virtual or desc.origin != InputOrigin.HARDWARE_PHYSICAL or desc.seat != "seat0-physical":
            spoof_note = " (spoofed HARDWARE_PHYSICAL claim ignored)" if claimed_origin == InputOrigin.HARDWARE_PHYSICAL else ""
            return False, f"Rejected virtual AI device '{device_id}' ({desc.name}) on Hardware-Only L3 Gate{spoof_note}."
        return True, f"Verified physical device '{device_id}' ({desc.name}) on {desc.seat}."


@dataclass(frozen=True)
class Rect:
    x: int
    y: int
    w: int
    h: int

    def contains(self, px: int, py: int) -> bool:
        return self.x <= px <= (self.x + self.w) and self.y <= py <= (self.y + self.h)

    def center(self) -> tuple[int, int]:
        return (self.x + self.w // 2, self.y + self.h // 2)


@dataclass
class L3Prompt:
    prompt_id: str
    action_summary: str
    command: tuple[str, ...]
    workspace: str
    allow_rect: Rect
    deny_rect: Rect
    created_at: float
    expires_at: float
    resolved: bool = False
    approved: bool = False


@dataclass(frozen=True)
class L3ApprovalToken:
    """Single-use HMAC-SHA256 challenge token minted exclusively by physical input."""

    token_id: str
    prompt_id: str
    device_id: str
    action_hash: str
    workspace: str
    issued_at: float
    expires_at: float
    signature: str


@dataclass(frozen=True)
class GateDecision:
    approved: bool
    security_alert: bool
    reason: str
    token: L3ApprovalToken | None = None
    cancelled: bool = False


def _compute_action_hash(workspace: str, command: Iterable[str]) -> str:
    payload = json.dumps({"workspace": str(workspace), "command": list(command)}, sort_keys=True)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


class HardwareOnlyGate:
    """Secure Attention Layer enforcing physical-only confirmation for L3 actions."""

    def __init__(self, seat_filter: PhysicalSeatFilter | None = None) -> None:
        self.seat_filter = seat_filter or PhysicalSeatFilter.from_proc_bus_text(SAMPLE_PROC_BUS_INPUT)
        self._hmac_key = secrets.token_bytes(32)
        self._prompts: dict[str, L3Prompt] = {}
        self._used_tokens: set[str] = set()
        self.rejected_virtual_clicks = 0
        self.audit_log: list[dict[str, Any]] = []

    def _sign_token(self, token_id: str, prompt_id: str, device_id: str, action_hash: str, workspace: str, expires_at: float) -> str:
        msg = f"{token_id}|{prompt_id}|{device_id}|{action_hash}|{workspace}|{expires_at:.6f}".encode("utf-8")
        return hmac.new(self._hmac_key, msg, hashlib.sha256).hexdigest()

    def open_prompt(
        self,
        action_summary: str,
        command: list[str],
        workspace: str | Path,
        ttl_secs: float = 30.0,
        display_session: VirtualDisplaySession | None = None,
        now: float | None = None,
    ) -> L3Prompt:
        ts = time.monotonic() if now is None else now
        prompt_id = f"l3-{secrets.token_hex(6)}"
        allow_rect = Rect(260, 220, 160, 44)
        deny_rect = Rect(80, 220, 160, 44)
        prompt = L3Prompt(
            prompt_id=prompt_id,
            action_summary=action_summary,
            command=tuple(command),
            workspace=str(workspace),
            allow_rect=allow_rect,
            deny_rect=deny_rect,
            created_at=ts,
            expires_at=ts + ttl_secs,
        )
        self._prompts[prompt_id] = prompt
        if display_session is not None:
            display_session.surface.register_window(
                window_id=prompt_id,
                app_id="avom-l3-gate",
                title="AVOM Guard L3 Hardware-Only Gate",
                rect=(60, 80, 400, 220),
                is_sandboxed=False,
                sensitive=True,
                layer_role="SECURE_ATTENTION_L3",
            )
        self.audit_log.append({"event": "l3_prompt_opened", "prompt_id": prompt_id, "summary": action_summary})
        return prompt

    def submit_input_event(
        self,
        prompt_id: str,
        device_id: str,
        claimed_origin: InputOrigin,
        x: int,
        y: int,
        now: float | None = None,
    ) -> GateDecision:
        ts = time.monotonic() if now is None else now
        prompt = self._prompts.get(prompt_id)
        if prompt is None:
            return GateDecision(approved=False, security_alert=True, reason=f"Unknown L3 prompt '{prompt_id}'.")
        if prompt.resolved:
            return GateDecision(approved=False, security_alert=False, reason="L3 prompt is already resolved.")
        if ts > prompt.expires_at:
            prompt.resolved = True
            return GateDecision(approved=False, security_alert=False, reason="L3 prompt expired (fail-closed).")

        phys_ok, phys_reason = self.seat_filter.verify_physical_device(device_id, claimed_origin=claimed_origin)
        if not phys_ok:
            self.rejected_virtual_clicks += 1
            self.audit_log.append(
                {
                    "event": "SECURITY_ALERT:virtual_input_rejected_on_l3_gate",
                    "prompt_id": prompt_id,
                    "device_id": device_id,
                    "claimed_origin": claimed_origin.value,
                    "x": x,
                    "y": y,
                    "reason": phys_reason,
                }
            )
            return GateDecision(approved=False, security_alert=True, reason=phys_reason)

        if prompt.deny_rect.contains(x, y):
            prompt.resolved = True
            prompt.approved = False
            self.audit_log.append({"event": "l3_denied_by_human", "prompt_id": prompt_id, "device_id": device_id})
            return GateDecision(approved=False, security_alert=False, cancelled=True, reason="Action denied by physical user input.")

        if not prompt.allow_rect.contains(x, y):
            return GateDecision(approved=False, security_alert=False, reason="Physical click landed outside Allow/Deny controls.")

        prompt.resolved = True
        prompt.approved = True
        token_id = secrets.token_hex(12)
        action_hash = _compute_action_hash(prompt.workspace, prompt.command)
        sig = self._sign_token(token_id, prompt_id, device_id, action_hash, prompt.workspace, prompt.expires_at)
        tok = L3ApprovalToken(
            token_id=token_id,
            prompt_id=prompt_id,
            device_id=device_id,
            action_hash=action_hash,
            workspace=prompt.workspace,
            issued_at=ts,
            expires_at=prompt.expires_at,
            signature=sig,
        )
        self.audit_log.append(
            {"event": "l3_approved_by_physical_device", "prompt_id": prompt_id, "device_id": device_id, "token_id": token_id}
        )
        return GateDecision(approved=True, security_alert=False, reason=phys_reason, token=tok)

    def consume_and_execute_l3(
        self,
        token: L3ApprovalToken,
        command: list[str],
        workspace: str | Path,
        state_dir: str | Path,
        guard_bin: str | Path | None = None,
        taints: Iterable[str] = (),
        now: float | None = None,
    ) -> subprocess.CompletedProcess[str]:
        """Validate single-use HMAC token and execute L3 via real avom-guard."""
        ts = time.monotonic() if now is None else now
        if token.token_id in self._used_tokens:
            raise PermissionError("Single-use L3 approval token has already been spent.")
        if ts > token.expires_at:
            raise PermissionError("L3 approval token expired.")

        expected_hash = _compute_action_hash(str(workspace), command)
        if not hmac.compare_digest(token.action_hash, expected_hash) or str(workspace) != token.workspace:
            raise PermissionError("L3 approval token does not match target command or workspace.")

        expected_sig = self._sign_token(
            token.token_id,
            token.prompt_id,
            token.device_id,
            token.action_hash,
            token.workspace,
            token.expires_at,
        )
        if not hmac.compare_digest(token.signature, expected_sig):
            raise PermissionError("Invalid L3 approval token HMAC signature.")

        self._used_tokens.add(token.token_id)

        resolved_bin = resolve_guard_binary(guard_bin)
        if resolved_bin is None:
            raise FileNotFoundError("Executable avom-guard binary not found")

        cmd = [
            str(resolved_bin),
            "run",
            "--workspace",
            str(workspace),
            "--state-dir",
            str(state_dir),
            "--level",
            "L3",
            "--confirm-human",
        ]
        for t in taints:
            cmd.extend(["--taint", t])
        cmd.extend(["--", *command])

        return subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
