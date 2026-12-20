"""GPU/DRM/KMS and Wayland driver profile manager with fail-closed security audit (Fase 4B)."""

from __future__ import annotations

import re
import tomllib
from dataclasses import asdict, dataclass
from pathlib import Path

REQUIRED_PROFILES = (
    "amd_radv",
    "intel_anv",
    "nvidia_open",
    "virtualbox_vmsvga",
    "virtio_virgl",
    "software_fallback",
)

FORBIDDEN_KERNEL_PARAMS = (
    "nokaslr",
    "lsm=none",
    "apparmor=0",
    "selinux=0",
    "mitigations=off",
)

VENDOR_PRIORITY_ORDER = (
    "0x1002",  # AMD
    "0x10de",  # NVIDIA
    "0x8086",  # Intel
    "0x1af4",  # VirtIO
    "0x15ad",  # VMware / VirtualBox VMSVGA
)

CARD_NAME_RE = re.compile(r"^card[0-9]+$")


class DriverProfileError(ValueError):
    """Raised when GPU driver configuration introduces insecure kernel params or invalid schema."""


@dataclass(frozen=True)
class GpuProfileSpec:
    profile_id: str
    vendor_id: str
    kernel_module: str
    vulkan_icd_hint: str
    dmabuf_capable: bool
    kernel_params: tuple[str, ...]
    wayland_env: dict[str, str]
    description: str

    def to_dict(self) -> dict:
        return asdict(self)


def load_gpu_profiles(path: Path) -> dict[str, GpuProfileSpec]:
    """Parse and fail-closed validate os/drivers/gpu-profiles.toml."""
    if not path.is_file():
        raise DriverProfileError(f"Missing GPU driver profiles TOML: {path}")

    raw = tomllib.loads(path.read_text(encoding="utf-8"))
    profiles_raw = raw.get("profiles") or {}

    for req in REQUIRED_PROFILES:
        if req not in profiles_raw:
            raise DriverProfileError(f"Missing required GPU profile: {req!r}.")

    profiles: dict[str, GpuProfileSpec] = {}
    for pid, entry in profiles_raw.items():
        kparams = tuple(str(p).strip() for p in entry.get("kernel_params", []) if str(p).strip())
        for kp in kparams:
            lowered = kp.lower()
            for bad in FORBIDDEN_KERNEL_PARAMS:
                if bad in lowered:
                    raise DriverProfileError(
                        f"GPU profile '{pid}' contains forbidden security-weakening kernel param {kp!r}."
                    )

        wenv = {str(k): str(v) for k, v in (entry.get("wayland_env") or {}).items()}
        profiles[pid] = GpuProfileSpec(
            profile_id=pid,
            vendor_id=str(entry.get("vendor_id", "none")).strip().lower(),
            kernel_module=str(entry.get("kernel_module", "none")).strip(),
            vulkan_icd_hint=str(entry.get("vulkan_icd_hint", "")).strip(),
            dmabuf_capable=bool(entry.get("dmabuf_capable", False)),
            kernel_params=kparams,
            wayland_env=wenv,
            description=str(entry.get("description", "")),
        )
    return profiles


def probe_gpu_and_drm(
    profiles: dict[str, GpuProfileSpec],
    sys_drm_root: Path | None = None,
    pci_vendors_override: list[str] | None = None,
    vulkan_icd_dir: Path | None = None,
) -> dict:
    """Detect DRM PCI GPU vendor IDs, Vulkan ICD files, and select safe Wayland profile."""
    vendors: list[str] = []
    if pci_vendors_override is not None:
        vendors = [v.strip().lower() for v in pci_vendors_override if v.strip()]
    else:
        drm_root = sys_drm_root or Path("/sys/class/drm")
        if drm_root.is_dir():
            for child in sorted(drm_root.iterdir()):
                if not child.is_dir() or not CARD_NAME_RE.match(child.name):
                    continue
                vfile = child / "device" / "vendor"
                if vfile.is_file():
                    try:
                        val = vfile.read_text(encoding="utf-8", errors="replace").strip().lower()
                        if val and val not in vendors:
                            vendors.append(val)
                    except OSError:
                        pass

    selected: GpuProfileSpec = profiles["software_fallback"]
    for pref_vendor in VENDOR_PRIORITY_ORDER:
        if pref_vendor in vendors:
            for spec in profiles.values():
                if spec.vendor_id == pref_vendor:
                    selected = spec
                    break
            break

    icd_dir = vulkan_icd_dir or Path("/usr/share/vulkan/icd.d")
    icds = sorted(p.name for p in icd_dir.glob("*.json")) if icd_dir.is_dir() else []
    icd_matched = any(selected.vulkan_icd_hint and selected.vulkan_icd_hint in name for name in icds)

    return {
        "detected_pci_vendors": vendors,
        "active_profile": selected.profile_id,
        "vendor_id": selected.vendor_id,
        "kernel_module": selected.kernel_module,
        "dmabuf_ready": selected.dmabuf_capable and bool(vendors),
        "wayland_env": dict(selected.wayland_env),
        "kernel_params": list(selected.kernel_params),
        "vulkan_icds": icds,
        "icd_matched": icd_matched,
    }
