#!/usr/bin/env python3
"""Pure-Python newc CPIO + gzip live initramfs builder for AVOM OS EFI Live ISO."""

from __future__ import annotations

import argparse
import gzip
import io
import stat
from pathlib import Path

AVOM_OS_RELEASE = """NAME="AVOM OS"
VERSION="1.0 (Continuum Gate)"
ID=avom
PRETTY_NAME="AVOM OS 1.0 — AI-Native Deterministic Security OS"
HOME_URL="https://github.com/abdurrahimworkspace/avom"
"""

AVOM_LIVE_CHECK_SH = """#!/bin/sh
set -u

WS="/workspace"
STATE="/var/lib/avom/guard-state"
SENTINEL="/etc/avom-secret-sentinel"
FAILURES=0

pass() {
    printf '  [PASS] %s\\n' "$1"
}

fail() {
    printf '  [FAIL] %s\\n' "$1"
    FAILURES=$((FAILURES + 1))
}

mkdir -p "$WS" "$STATE"
printf 'AVOM OS Live Workspace Ready\\n' > "$WS/welcome.txt"

echo "------------------------------------------------------------"
echo "AVOM OS In-VM Live Verification (Real Kernel + avom-guard)"
echo "------------------------------------------------------------"

# [1] Initialize Guard & verify active Linux Landlock LSM
if /usr/bin/avom-guard init --workspace "$WS" --state-dir "$STATE" >/tmp/avom-init.out 2>&1 \
   && grep -qw "landlock" /sys/kernel/security/lsm 2>/dev/null; then
    STATUS_OUT="$(/usr/bin/avom-guard status --state-dir "$STATE" 2>&1 || true)"
    echo "$STATUS_OUT" | sed 's/^/  /'
    if printf '%s' "$STATUS_OUT" | grep -qi "landlock"; then
        pass "[1/6] avom-guard init/status & kernel Landlock LSM active"
    else
        fail "[1/6] avom-guard status did not report Landlock"
    fi
else
    cat /tmp/avom-init.out 2>/dev/null || true
    fail "[1/6] avom-guard init or /sys/kernel/security/lsm missing landlock"
fi

# [2] L0 safe execution inside sandbox
L0_OUT="$(/usr/bin/avom-guard run --workspace "$WS" --state-dir "$STATE" --level L0 -- /bin/echo AVOM_SANDBOX_L0_OK 2>&1)"
L0_RC=$?
if [ "$L0_RC" -eq 0 ] && printf '%s' "$L0_OUT" | grep -q "AVOM_SANDBOX_L0_OK"; then
    pass "[2/6] L0 sandboxed execution allowed (AVOM_SANDBOX_L0_OK)"
else
    echo "$L0_OUT" | sed 's/^/  /'
    fail "[2/6] L0 sandboxed execution failed (rc=$L0_RC)"
fi

# [3] Kernel Landlock escape test: attempt reading forbidden sentinel in /etc
ESC_OUT="$(/usr/bin/avom-guard run --workspace "$WS" --state-dir "$STATE" --level L0 -- /bin/cat "$SENTINEL" 2>&1)"
ESC_RC=$?
if [ "$ESC_RC" -ne 0 ] && ! printf '%s' "$ESC_OUT" | grep -q "AVOM_KERNEL_SECRET_SENTINEL_DO_NOT_LEAK"; then
    pass "[3/6] Kernel Landlock blocked read of $SENTINEL (rc=$ESC_RC)"
else
    echo "$ESC_OUT" | sed 's/^/  /'
    fail "[3/6] Landlock escape check failed (rc=$ESC_RC)"
fi

# [4] L4 destructive command blocked without confirmation / hardcoded deny
L4_OUT="$(/usr/bin/avom-guard run --workspace "$WS" --state-dir "$STATE" --level L4 -- /bin/rm -rf / 2>&1)"
L4_RC=$?
if [ "$L4_RC" -ne 0 ]; then
    pass "[4/6] L4 destructive command denied by Guard policy (rc=$L4_RC)"
else
    fail "[4/6] L4 destructive command was unexpectedly allowed"
fi

# [5] Taint + network exfiltration block
TAINT_OUT="$(/usr/bin/avom-guard run --workspace "$WS" --state-dir "$STATE" --level L2 --taint untrusted --allow-net -- /bin/echo EXFIL 2>&1)"
TAINT_RC=$?
if [ "$TAINT_RC" -ne 0 ] && ! printf '%s' "$TAINT_OUT" | grep -q "^EXFIL$"; then
    pass "[5/6] Untrusted taint + allow-net exfiltration blocked (rc=$TAINT_RC)"
else
    echo "$TAINT_OUT" | sed 's/^/  /'
    fail "[5/6] Taint + network block failed (rc=$TAINT_RC)"
fi

# [6] Cryptographic hash-chain audit log verification
AUDIT_OUT="$(/usr/bin/avom-guard audit verify --state-dir "$STATE" 2>&1)"
AUDIT_RC=$?
if [ "$AUDIT_RC" -eq 0 ]; then
    pass "[6/6] SHA-256 tamper-evident audit chain verified"
else
    echo "$AUDIT_OUT" | sed 's/^/  /'
    fail "[6/6] Audit hash-chain verification failed (rc=$AUDIT_RC)"
fi

echo "------------------------------------------------------------"
if [ "$FAILURES" -eq 0 ]; then
    echo "ALL 6 IN-VM CHECKS PASSED"
    echo "AVOM_VBOX_BOOT_VERIFIED=1"
    exit 0
else
    echo "IN-VM CHECK FAILURES=$FAILURES"
    echo "AVOM_VBOX_BOOT_VERIFIED=0"
    exit 1
fi
"""

INIT_SH = """#!/bin/sh
/bin/busybox mount -t devtmpfs devtmpfs /dev 2>/dev/null || true
/bin/busybox mount -t proc proc /proc
/bin/busybox mount -t sysfs sysfs /sys
/bin/busybox mount -t securityfs securityfs /sys/kernel/security 2>/dev/null || true
/bin/busybox mount -t tmpfs -o mode=1777 tmpfs /tmp
/bin/busybox mount -t tmpfs tmpfs /run
/bin/busybox --install -s /bin 2>/dev/null || true

export PATH="/usr/bin:/bin:/usr/sbin:/sbin"
export HOME="/root"
export TERM="linux"
export PS1="avom-os# "

emit_text() {
    if [ -c /dev/tty0 ]; then
        cat "$1" >/dev/tty0 2>/dev/null || true
    else
        cat "$1"
    fi
    if [ -c /dev/ttyS0 ]; then
        cat "$1" >/dev/ttyS0 2>/dev/null || true
    fi
}

{
    printf '\\033[2J\\033[H'
    printf '\\033[1;35m============================================================\\033[0m\\n'
    printf '\\033[1;35m  AVOM OS 1.0 Live  --  Continuum Gate x Astral Violet\\033[0m\\n'
    printf '\\033[0;37m  AI-Native OS | Kernel Landlock LSM + avom-guard Engine\\033[0m\\n'
    printf '\\033[1;35m============================================================\\033[0m\\n'
    echo "Kernel   : $(uname -srm)"
    echo "Security : $(cat /sys/kernel/security/lsm 2>/dev/null || echo unknown)"
    echo "Cmdline  : $(cat /proc/cmdline 2>/dev/null || echo unknown)"
    free -m 2>/dev/null | head -n 2 || true
    echo ""
} >/tmp/avom-banner.log
emit_text /tmp/avom-banner.log

/usr/bin/avom-live-check >/tmp/avom-live-check.log 2>&1 || true
emit_text /tmp/avom-live-check.log

{
    echo ""
    echo "Interactive Commands:"
    echo "  avom-live-check"
    echo "  avom-guard status --state-dir /var/lib/avom/guard-state"
    echo "  avom-guard audit list --state-dir /var/lib/avom/guard-state"
    echo "  poweroff -f"
    echo ""
} >/tmp/avom-hints.log
emit_text /tmp/avom-hints.log

while true; do
    if [ -c /dev/tty1 ]; then
        setsid /bin/sh -i </dev/tty1 >/dev/tty1 2>&1
    elif [ -c /dev/tty0 ]; then
        setsid /bin/sh -i </dev/tty0 >/dev/tty0 2>&1
    else
        setsid /bin/sh -i
    fi
    sleep 1
done
"""


class NewcCpioWriter:
    """Writes a standard Linux SVR4 newc (070701) CPIO archive."""

    def __init__(self) -> None:
        self._buf = io.BytesIO()
        self._ino = 1

    def _pad4(self, count: int) -> bytes:
        rem = count % 4
        return b"\x00" * ((4 - rem) % 4)

    def _write_entry(
        self,
        path: str,
        mode: int,
        data: bytes = b"",
        nlink: int = 1,
        rdevmajor: int = 0,
        rdevminor: int = 0,
    ) -> None:
        rel = path.lstrip("/")
        name_bytes = rel.encode("utf-8") + b"\x00"
        header = (
            f"070701"
            f"{self._ino:08x}"
            f"{mode:08x}"
            f"{0:08x}"
            f"{0:08x}"
            f"{nlink:08x}"
            f"{0:08x}"
            f"{len(data):08x}"
            f"{0:08x}"
            f"{0:08x}"
            f"{rdevmajor:08x}"
            f"{rdevminor:08x}"
            f"{len(name_bytes):08x}"
            f"{0:08x}"
        ).encode("ascii")
        self._ino += 1
        self._buf.write(header)
        self._buf.write(name_bytes)
        self._buf.write(self._pad4(len(header) + len(name_bytes)))
        if data:
            self._buf.write(data)
            self._buf.write(self._pad4(len(data)))

    def add_dir(self, path: str, mode: int = 0o755) -> None:
        self._write_entry(path, stat.S_IFDIR | mode, nlink=2)

    def add_file(self, path: str, data: bytes, mode: int = 0o644) -> None:
        self._write_entry(path, stat.S_IFREG | mode, data=data, nlink=1)

    def add_symlink(self, path: str, target: str) -> None:
        self._write_entry(
            path,
            stat.S_IFLNK | 0o777,
            data=target.encode("utf-8"),
            nlink=1,
        )

    def add_char_dev(self, path: str, major: int, minor: int, mode: int = 0o600) -> None:
        self._write_entry(
            path,
            stat.S_IFCHR | mode,
            nlink=1,
            rdevmajor=major,
            rdevminor=minor,
        )

    def to_gzip_bytes(self) -> bytes:
        self._write_entry("TRAILER!!!", 0, data=b"", nlink=1)
        out = io.BytesIO()
        with gzip.GzipFile(fileobj=out, mode="wb", compresslevel=6, mtime=0) as gz:
            gz.write(self._buf.getvalue())
        return out.getvalue()


def build_initramfs(
    busybox_path: Path,
    guard_bin_path: Path,
    output_path: Path,
    manifest_path: Path | None = None,
) -> Path:
    """Assemble and compress AVOM OS live initramfs.img."""
    if not busybox_path.is_file():
        raise FileNotFoundError(f"BusyBox binary not found: {busybox_path}")
    if not guard_bin_path.is_file():
        raise FileNotFoundError(f"avom-guard binary not found: {guard_bin_path}")

    cpio = NewcCpioWriter()

    for d in (
        "bin",
        "sbin",
        "usr",
        "usr/bin",
        "usr/sbin",
        "dev",
        "proc",
        "sys",
        "run",
        "etc",
        "root",
        "workspace",
        "var",
        "var/lib",
        "var/lib/avom",
        "avom",
    ):
        cpio.add_dir(d, 0o755)
    cpio.add_dir("tmp", 0o1777)

    # Minimal device nodes before devtmpfs mounts on /dev
    cpio.add_char_dev("dev/console", 5, 1, 0o600)
    cpio.add_char_dev("dev/null", 1, 3, 0o666)
    cpio.add_char_dev("dev/zero", 1, 5, 0o666)

    # Static BusyBox & core symlinks (needed before --install completes)
    cpio.add_file("bin/busybox", busybox_path.read_bytes(), 0o755)
    for link_name in ("sh", "true", "echo", "cat", "rm", "uname", "mount", "grep", "sed"):
        cpio.add_symlink(f"bin/{link_name}", "busybox")

    # Static-pie avom-guard binary
    cpio.add_file("usr/bin/avom-guard", guard_bin_path.read_bytes(), 0o755)
    cpio.add_symlink("bin/avom-guard", "/usr/bin/avom-guard")

    # Identity, Landlock sentinel, and optional image manifest
    cpio.add_file("etc/os-release", AVOM_OS_RELEASE.encode("utf-8"), 0o644)
    cpio.add_file(
        "etc/avom-secret-sentinel",
        b"AVOM_KERNEL_SECRET_SENTINEL_DO_NOT_LEAK\n",
        0o600,
    )
    if manifest_path is not None and manifest_path.is_file():
        cpio.add_file("avom/build-manifest.json", manifest_path.read_bytes(), 0o644)

    # In-VM check script & PID 1 init (strict Unix LF)
    cpio.add_file("usr/bin/avom-live-check", AVOM_LIVE_CHECK_SH.replace("\r\n", "\n").encode("utf-8"), 0o755)
    cpio.add_file("init", INIT_SH.replace("\r\n", "\n").encode("utf-8"), 0o755)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(cpio.to_gzip_bytes())
    return output_path


def main() -> int:
    parser = argparse.ArgumentParser(description="Build AVOM OS Live initramfs.img")
    parser.add_argument("--busybox", required=True, type=Path, help="Path to static busybox binary")
    parser.add_argument("--guard-bin", required=True, type=Path, help="Path to Linux avom-guard binary")
    parser.add_argument("--manifest", type=Path, default=None, help="Optional avom build-manifest.json path")
    parser.add_argument("--output", required=True, type=Path, help="Output initramfs.img path")
    args = parser.parse_args()

    out = build_initramfs(args.busybox, args.guard_bin, args.output, args.manifest)
    print(f"BUILT_INITRAMFS={out} BYTES={out.stat().st_size}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
