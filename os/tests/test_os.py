"""Unit and security validation tests for AVOM OS Phase 4A (os/avom_os)."""

from __future__ import annotations

import shutil
import tempfile
import unittest
from pathlib import Path

from avom_os.image import (
    REQUIRED_SERVICES,
    ImageValidationError,
    audit_containerfile,
    audit_systemd_unit,
    generate_image_manifest,
)
from avom_os.kernel_profile import (
    KernelProfileError,
    audit_kernel_bundle,
    audit_sysctl_profile,
    audit_udev_io_rules,
    probe_host_kernel,
)

REPO_ROOT = Path(__file__).resolve().parents[2]


class TestImmutableImageAndSystemd(unittest.TestCase):
    def test_real_containerfile_systemd_units_and_manifest_pass(self) -> None:
        cf_info = audit_containerfile(REPO_ROOT / "os" / "Containerfile")
        self.assertIn("bootc", cf_info["base_image"].lower())
        self.assertEqual(cf_info["unprivileged_user"], "avom-agent")

        for svc in REQUIRED_SERVICES:
            audit = audit_systemd_unit(REPO_ROOT / "os" / "systemd" / svc)
            self.assertTrue(audit.passed)
            self.assertEqual(audit.protect_system, "strict")

        report, manifest = generate_image_manifest(REPO_ROOT, strict=True)
        self.assertTrue(report.passed)
        self.assertEqual(len(report.manifest_sha256), 64)
        self.assertGreaterEqual(report.tracked_file_count, 10)
        self.assertEqual(manifest["audit"]["manifest_sha256"], report.manifest_sha256)

    def test_tampered_systemd_unit_rejected_fail_closed(self) -> None:
        base_unit = (REPO_ROOT / "os" / "systemd" / "avom-core.service").read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "avom-core.service"

            p.write_text(base_unit.replace("User=avom-agent", "User=root"), encoding="utf-8")
            with self.assertRaises(ImageValidationError):
                audit_systemd_unit(p)

            p.write_text(base_unit.replace("NoNewPrivileges=yes", "# removed"), encoding="utf-8")
            with self.assertRaises(ImageValidationError):
                audit_systemd_unit(p)

            p.write_text(base_unit.replace("CapabilityBoundingSet=", "CapabilityBoundingSet=CAP_SYS_ADMIN"), encoding="utf-8")
            with self.assertRaises(ImageValidationError):
                audit_systemd_unit(p)

            p.write_text(base_unit.replace("ReadWritePaths=/var/lib/avom/core", "ReadWritePaths=/etc"), encoding="utf-8")
            with self.assertRaises(ImageValidationError):
                audit_systemd_unit(p)

    def test_tampered_containerfile_rejected_fail_closed(self) -> None:
        base_cf = (REPO_ROOT / "os" / "Containerfile").read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "Containerfile"

            p.write_text(base_cf + "\nRUN echo 'avom-agent ALL=(ALL) NOPASSWD:ALL' >> /etc/sudoers\n", encoding="utf-8")
            with self.assertRaises(ImageValidationError):
                audit_containerfile(p)

            p.write_text(base_cf + "\nRUN chmod 777 /var/lib/avom\n", encoding="utf-8")
            with self.assertRaises(ImageValidationError):
                audit_containerfile(p)


class TestKernelPerformanceProfile(unittest.TestCase):
    def test_real_kernel_bundle_and_live_probe(self) -> None:
        audit = audit_kernel_bundle(REPO_ROOT / "os" / "kernel")
        self.assertTrue(audit["passed"])
        self.assertEqual(audit["zram"]["compression_algorithm"], "zstd")

        live = probe_host_kernel()
        self.assertIn("kernel_release", live)
        self.assertIn("x86_64_v3_supported", live)

        v3_ok = probe_host_kernel(
            proc_cpuinfo="flags : fpu avx avx2 bmi1 bmi2 f16c fma movbe xsave abm sse4_2"
        )
        self.assertTrue(v3_ok["x86_64_v3_supported"])
        self.assertEqual(v3_ok["missing_v3_flags"], [])

        v3_missing = probe_host_kernel(
            proc_cpuinfo="flags : fpu avx bmi1 bmi2 f16c fma movbe xsave abm"
        )
        self.assertFalse(v3_missing["x86_64_v3_supported"])
        self.assertIn("avx2", v3_missing["missing_v3_flags"])

    def test_insecure_sysctl_and_udev_hook_rejected(self) -> None:
        base_sysctl = (REPO_ROOT / "os" / "kernel" / "99-avom-performance.conf").read_text(encoding="utf-8")
        base_udev = (REPO_ROOT / "os" / "kernel" / "60-avom-io-scheduler.rules").read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory() as tmp:
            sp = Path(tmp) / "99-avom-performance.conf"
            sp.write_text(
                base_sysctl.replace("kernel.randomize_va_space = 2", "kernel.randomize_va_space = 0"),
                encoding="utf-8",
            )
            with self.assertRaises(KernelProfileError):
                audit_sysctl_profile(sp)

            sp.write_text(
                base_sysctl + "\nkernel.unprivileged_bpf_disabled = 0\n",
                encoding="utf-8",
            )
            with self.assertRaises(KernelProfileError):
                audit_sysctl_profile(sp)

            up = Path(tmp) / "60-avom-io-scheduler.rules"
            up.write_text(base_udev + '\nACTION=="add", RUN+="/tmp/pwn.sh"\n', encoding="utf-8")
            with self.assertRaises(KernelProfileError):
                audit_udev_io_rules(up)


if __name__ == "__main__":
    unittest.main()
