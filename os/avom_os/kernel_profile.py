"""Kernel tuning validator and host/VM capability probe for AVOM OS (AVOM-67)."""

from __future__ import annotations

import ctypes
import platform
import re
import sys
from pathlib import Path

MANDATORY_SECURITY_SYSCTLS = {
    "kernel.kptr_restrict": {"2"},
    "kernel.dmesg_restrict": {"1"},
    "kernel.randomize_va_space": {"2"},
    "kernel.yama.ptrace_scope": {"1", "2", "3"},
    "fs.protected_hardlinks": {"1"},
    "fs.protected_symlinks": {"1"},
    "fs.suid_dumpable": {"0"},
}

FORBIDDEN_SYSCTL_VALUES = {
    "kernel.randomize_va_space": {"0"},
    "kernel.kptr_restrict": {"0"},
    "kernel.dmesg_restrict": {"0"},
    "kernel.unprivileged_bpf_disabled": {"0"},
    "kernel.sysrq": {"1"},
}

X86_64_V3_REQUIRED_FLAGS = frozenset({
    "avx",
    "avx2",
    "bmi1",
    "bmi2",
    "f16c",
    "fma",
    "movbe",
    "xsave",
})


class KernelProfileError(ValueError):
    """Raised when sysctl, zram, or udev kernel profile configuration violates fail-closed security rules."""


def parse_sysctl_conf(path: Path) -> dict[str, str]:
    """Parse sysctl key = value lines, ignoring empty lines and comments."""
    if not path.is_file():
        raise KernelProfileError(f"Missing sysctl config file: {path}")
    parsed: dict[str, str] = {}
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith(("#", ";")):
            continue
        if "=" not in line:
            raise KernelProfileError(f"Malformed sysctl line in {path.name}: {line!r}")
        key, val = line.split("=", 1)
        parsed[key.strip()] = val.strip()
    return parsed


def audit_sysctl_profile(path: Path) -> dict:
    """Validate CachyOS-inspired tuning settings and reject any weakened security invariant."""
    kv = parse_sysctl_conf(path)

    for key, forbidden in FORBIDDEN_SYSCTL_VALUES.items():
        if kv.get(key) in forbidden:
            raise KernelProfileError(
                f"{path.name}: forbidden insecure sysctl value {key} = {kv[key]!r}."
            )

    for key, allowed in MANDATORY_SECURITY_SYSCTLS.items():
        val = kv.get(key)
        if val not in allowed:
            raise KernelProfileError(
                f"{path.name}: security invariant {key} must be in {sorted(allowed)}, got {val!r}."
            )

    if int(kv.get("vm.max_map_count", "0")) < 262144:
        raise KernelProfileError(f"{path.name}: vm.max_map_count must be >= 262144 for modern workloads.")

    return {
        "file": path.name,
        "parameter_count": len(kv),
        "swappiness": kv.get("vm.swappiness"),
        "tcp_congestion_control": kv.get("net.ipv4.tcp_congestion_control"),
        "security_invariants_verified": True,
    }


def audit_zram_conf(path: Path) -> dict:
    """Validate systemd zram-generator.conf uses zstd and safe priority."""
    if not path.is_file():
        raise KernelProfileError(f"Missing zram config file: {path}")

    section = ""
    kv: dict[str, str] = {}
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith(("#", ";")):
            continue
        if line.startswith("[") and line.endswith("]"):
            section = line[1:-1].strip()
            continue
        if section == "zram0" and "=" in line:
            key, val = line.split("=", 1)
            kv[key.strip()] = val.strip()

    if kv.get("compression-algorithm") != "zstd":
        raise KernelProfileError(f"{path.name}: compression-algorithm must be 'zstd', got {kv.get('compression-algorithm')!r}.")
    if kv.get("fs-type") != "swap":
        raise KernelProfileError(f"{path.name}: fs-type must be 'swap', got {kv.get('fs-type')!r}.")
    if not kv.get("zram-size"):
        raise KernelProfileError(f"{path.name}: zram-size must be set.")
    prio = int(kv.get("swap-priority", "0"))
    if prio <= 0:
        raise KernelProfileError(f"{path.name}: swap-priority must be > 0, got {prio}.")

    return {
        "file": path.name,
        "compression_algorithm": kv["compression-algorithm"],
        "zram_size": kv["zram-size"],
        "swap_priority": prio,
        "valid": True,
    }


def audit_udev_io_rules(path: Path) -> dict:
    """Validate udev I/O scheduler rules and reject shell execution hooks (RUN+=, PROGRAM=)."""
    if not path.is_file():
        raise KernelProfileError(f"Missing udev I/O rules file: {path}")

    active_lines = [
        line.strip()
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    ]
    joined = "\n".join(active_lines)
    if re.search(r"\b(?:RUN|PROGRAM)\s*[+:]?=", joined):
        raise KernelProfileError(f"{path.name}: RUN+= / PROGRAM= shell hooks are forbidden in AVOM I/O rules.")

    for sched in ("none", "mq-deadline", "bfq"):
        if f'ATTR{{queue/scheduler}}="{sched}"' not in joined:
            raise KernelProfileError(f"{path.name}: missing scheduler rule for {sched!r}.")

    return {
        "file": path.name,
        "rule_count": len(active_lines),
        "schedulers": ["none", "mq-deadline", "bfq"],
        "no_shell_hooks": True,
    }


def audit_kernel_bundle(kernel_dir: Path) -> dict:
    """Validate all AVOM kernel tuning configuration files inside kernel_dir."""
    sysctl_audit = audit_sysctl_profile(kernel_dir / "99-avom-performance.conf")
    zram_audit = audit_zram_conf(kernel_dir / "zram-generator.conf")
    udev_audit = audit_udev_io_rules(kernel_dir / "60-avom-io-scheduler.rules")
    return {
        "sysctl": sysctl_audit,
        "zram": zram_audit,
        "udev_io": udev_audit,
        "passed": True,
    }


def probe_host_kernel(
    proc_cpuinfo: str | None = None,
    proc_sys_root: Path | None = None,
    sched_ext_path: Path | None = None,
) -> dict:
    """Inspect current Linux/WSL2/VM kernel capabilities and x86-64-v3 CPU ISA support."""
    if proc_cpuinfo is None:
        cpuinfo_file = Path("/proc/cpuinfo")
        proc_cpuinfo = cpuinfo_file.read_text(encoding="utf-8", errors="replace") if cpuinfo_file.is_file() else ""

    flags: set[str] = set()
    for line in proc_cpuinfo.splitlines():
        if line.lower().startswith("flags"):
            _, rhs = line.split(":", 1)
            flags.update(rhs.strip().split())
            break

    missing_v3 = sorted(f for f in X86_64_V3_REQUIRED_FLAGS if f not in flags)
    has_lzcnt = "abm" in flags or "lzcnt" in flags
    if not has_lzcnt:
        missing_v3.append("abm/lzcnt")
    x86_64_v3_supported = len(flags) > 0 and len(missing_v3) == 0

    scx_dir = sched_ext_path or Path("/sys/kernel/sched_ext")
    sched_ext_available = scx_dir.is_dir()
    sched_ext_state = None
    if sched_ext_available and (scx_dir / "state").is_file():
        sched_ext_state = (scx_dir / "state").read_text(encoding="utf-8", errors="replace").strip()

    lsm_path = Path("/sys/kernel/security/lsm")
    securityfs_mounted = lsm_path.is_file()
    active_lsms = (
        [item.strip() for item in lsm_path.read_text(encoding="utf-8", errors="replace").strip().split(",") if item.strip()]
        if securityfs_mounted
        else []
    )
    landlock_abi = 0
    if sys.platform.startswith("linux") and platform.machine() in ("x86_64", "aarch64"):
        try:
            libc = ctypes.CDLL(None, use_errno=True)
            # __NR_landlock_create_ruleset = 444 on x86_64 & aarch64; flag 1 = LANDLOCK_CREATE_RULESET_VERSION
            abi_res = libc.syscall(ctypes.c_long(444), ctypes.c_void_p(0), ctypes.c_size_t(0), ctypes.c_uint32(1))
            if abi_res >= 1:
                landlock_abi = int(abi_res)
        except Exception:
            landlock_abi = 0

    sys_root = proc_sys_root or Path("/proc/sys")
    live_sysctls: dict[str, str | None] = {}
    for key in (
        "kernel.randomize_va_space",
        "kernel.kptr_restrict",
        "kernel.dmesg_restrict",
        "vm.swappiness",
        "net.ipv4.tcp_congestion_control",
    ):
        p = sys_root.joinpath(*key.split("."))
        if p.is_file():
            try:
                live_sysctls[key] = p.read_text(encoding="utf-8", errors="replace").strip()
            except OSError:
                live_sysctls[key] = None
        else:
            live_sysctls[key] = None

    return {
        "kernel_release": platform.release(),
        "machine": platform.machine(),
        "x86_64_v3_supported": x86_64_v3_supported,
        "missing_v3_flags": missing_v3,
        "sched_ext_available": sched_ext_available,
        "sched_ext_state": sched_ext_state,
        "securityfs_mounted": securityfs_mounted,
        "landlock_abi": landlock_abi,
        "landlock_lsm_active": ("landlock" in active_lsms) or (landlock_abi >= 1),
        "active_lsms": active_lsms,
        "live_sysctls": live_sysctls,
    }
