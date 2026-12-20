"""Unit and security validation tests for AVOM OS Phase 4A (os/avom_os)."""

from __future__ import annotations

import os
import shutil
import tempfile
import unittest
from pathlib import Path

from avom_os.btrfs import (
    BtrfsSecurityError,
    BtrfsSnapshotEngine,
    load_btrfs_layout,
    verify_guard_snapshot_isolation,
)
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


class TestBtrfsSnapshotEngine(unittest.TestCase):
    def _find_guard_bin(self) -> Path | None:
        env = os.environ.get("AVOM_GUARD_BIN")
        if env and Path(env).is_file():
            return Path(env)
        for cand in (
            Path("/home/alim/.local/bin/avom-guard"),
            REPO_ROOT / "guard" / "target" / "x86_64-unknown-linux-musl" / "release" / "avom-guard",
        ):
            if cand.is_file():
                return cand
        return None

    def test_real_btrfs_layout_and_tamper_rejection(self) -> None:
        layout_path = REPO_ROOT / "os" / "storage" / "btrfs-layout.toml"
        layout = load_btrfs_layout(layout_path)
        self.assertEqual(layout.fs_type, "btrfs")
        self.assertFalse(layout.subvolumes["@avom-snapshots"].ai_writable)
        self.assertTrue(layout.subvolumes["@avom-snapshots"].protected_by_guard)

        raw = layout_path.read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "btrfs-layout.toml"
            bad.write_text(
                raw.replace(
                    '[subvolumes."@avom-snapshots"]\nmountpoint = "/.avom-snapshots"\nsnapshot_on_mutation = false\nai_writable = false',
                    '[subvolumes."@avom-snapshots"]\nmountpoint = "/.avom-snapshots"\nsnapshot_on_mutation = false\nai_writable = true',
                ),
                encoding="utf-8",
            )
            with self.assertRaises(BtrfsSecurityError):
                load_btrfs_layout(bad)

    def test_atomic_snapshot_rollback_and_ai_protection(self) -> None:
        layout = load_btrfs_layout(REPO_ROOT / "os" / "storage" / "btrfs-layout.toml")
        with tempfile.TemporaryDirectory() as tmp:
            eng = BtrfsSnapshotEngine(Path(tmp) / "btrfs-pool", layout)
            eng.init_layout()
            root_sub = eng.subvol_path("@")
            (root_sub / "etc-os-release").write_text("AVOM_OS=4A\n", encoding="utf-8")
            (root_sub / "boot-manifest.json").write_text('{"v":1}\n', encoding="utf-8")
            orig_sha, orig_count = eng.tree_sha256("@")

            snap = eng.create_pre_mutation_snapshot("@", reason="pre-upgrade")

            # Direct mutation on @ without snapshot or while tainted must be blocked
            with self.assertRaises(BtrfsSecurityError):
                eng.apply_mutation("@", lambda p: (p / "rogue").write_text("bad"), snapshot_id=None)
            with self.assertRaises(BtrfsSecurityError):
                eng.apply_mutation("@", lambda p: (p / "rogue").write_text("bad"), snapshot_id=snap.snapshot_id, tainted=True)

            # Corrupt @ during failed update, then rollback bit-exact
            def corrupt(p: Path) -> None:
                (p / "etc-os-release").unlink()
                (p / "boot-manifest.json").write_text("CORRUPTED\n", encoding="utf-8")
                (p / "MALWARE_BOOT.sh").write_text("rm -rf /\n", encoding="utf-8")

            res = eng.apply_mutation("@", corrupt, snapshot_id=snap.snapshot_id, tainted=False)
            self.assertTrue(res["changed"])
            self.assertNotEqual(res["after_sha256"], orig_sha)

            # AI agent cannot delete snapshot
            with self.assertRaises(BtrfsSecurityError):
                eng.delete_snapshot(snap.snapshot_id, actor="ai_agent")

            rb = eng.rollback_to(snap.snapshot_id)
            self.assertTrue(rb["bit_exact"])
            self.assertEqual(rb["restored_sha256"], orig_sha)
            self.assertEqual(rb["file_count"], orig_count)
            self.assertFalse((eng.subvol_path("@") / "MALWARE_BOOT.sh").exists())

    def test_live_guard_blocks_btrfs_snapshot_tampering(self) -> None:
        guard_bin = self._find_guard_bin()
        if guard_bin is None:
            self.fail("Executable Linux avom-guard binary not found for Btrfs Guard isolation test.")
        with tempfile.TemporaryDirectory() as tmp:
            isolation = verify_guard_snapshot_isolation(guard_bin, Path(tmp))
            self.assertTrue(all(isolation.values()))


if __name__ == "__main__":
    unittest.main()
