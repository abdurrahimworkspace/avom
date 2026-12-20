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


if __name__ == "__main__":
    unittest.main()
