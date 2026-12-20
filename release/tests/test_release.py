"""Unit and integration tests for AVOM OS Phase 5 release infrastructure (signing, OTA, compliance)."""

from __future__ import annotations

import shutil
import sys
import tempfile
import unittest
from pathlib import Path

from avom_release.compliance import ComplianceError, audit_release_readiness
from avom_release.ota import (
    AtomicOtaUpdater,
    OtaSecurityError,
    create_signed_ota_bundle,
    load_ota_config,
)
from avom_release.signing import (
    SigningError,
    audit_repo_key_hygiene,
    generate_ed25519_keypair,
    generate_mok_certificate,
    load_signing_policy,
    sign_manifest_ed25519,
    verify_manifest_ed25519,
)

REPO_ROOT = Path(__file__).resolve().parents[2]


class TestCodeSigningAndSecureBoot(unittest.TestCase):
    def test_real_ed25519_sign_verify_and_tamper_detection(self) -> None:
        policy = load_signing_policy(REPO_ROOT / "release" / "signing-policy.toml")
        self.assertEqual(policy.algorithm, "ED25519")
        self.assertGreaterEqual(policy.min_rsa_mok_bits, 4096)

        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            priv1, pub1 = generate_ed25519_keypair(tdir / "keys1")
            _, pub2 = generate_ed25519_keypair(tdir / "keys2")

            manifest = tdir / "manifest.json"
            manifest.write_bytes(b'{"version":"0.2.0","sha256":"abc123"}\n')
            sig = sign_manifest_ed25519(manifest, priv1, tdir / "manifest.json.sig")

            self.assertTrue(verify_manifest_ed25519(manifest, sig, pub1))
            # Wrong public key MUST fail
            self.assertFalse(verify_manifest_ed25519(manifest, sig, pub2))

            # 1-byte modification MUST fail verification
            tampered = tdir / "manifest-tampered.json"
            tampered.write_bytes(b'{"version":"0.2.1","sha256":"abc123"}\n')
            self.assertFalse(verify_manifest_ed25519(tampered, sig, pub1))

            # Real RSA-4096 MOK certificate + DER export
            mok = generate_mok_certificate(tdir / "mok", policy)
            self.assertGreaterEqual(mok["rsa_bits"], 4096)
            self.assertGreater(mok["mok_der_bytes"], 500)
            self.assertTrue(Path(mok["mok_crt"]).is_file())
            self.assertTrue(Path(mok["mok_der"]).is_file())

    def test_signing_policy_tamper_and_repo_key_hygiene(self) -> None:
        clean = audit_repo_key_hygiene(REPO_ROOT)
        self.assertTrue(clean["passed"])
        self.assertEqual(clean["violations"], 0)
        self.assertGreater(clean["files_scanned"], 20)

        # Temp directory containing a real generated private key MUST fail key hygiene
        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            generate_ed25519_keypair(tdir / "leaked")
            with self.assertRaises(SigningError):
                audit_repo_key_hygiene(tdir)

            # Embedded key without .key extension also MUST fail
            emb_dir = Path(tmp) / "emb"
            emb_dir.mkdir()
            priv_src = tdir / "leaked" / "avom-release-ed25519.key"
            (emb_dir / "config.txt").write_text(priv_src.read_text(encoding="utf-8"), encoding="utf-8")
            with self.assertRaises(SigningError):
                audit_repo_key_hygiene(emb_dir)

            # Weakened signing-policy.toml rejected fail-closed
            raw_pol = (REPO_ROOT / "release" / "signing-policy.toml").read_text(encoding="utf-8")
            bad_pol = tdir / "signing-policy.toml"
            bad_pol.write_text(raw_pol.replace("min_rsa_mok_bits = 4096", "min_rsa_mok_bits = 2048"), encoding="utf-8")
            with self.assertRaises(SigningError):
                load_signing_policy(bad_pol)


class TestAtomicOtaUpdater(unittest.TestCase):
    def test_ota_upgrade_security_blocks_and_auto_rollback(self) -> None:
        os_dir = str(REPO_ROOT / "os")
        if os_dir not in sys.path:
            sys.path.insert(0, os_dir)
        from avom_os.btrfs import BtrfsSnapshotEngine, load_btrfs_layout

        ota_cfg = load_ota_config(REPO_ROOT / "release" / "ota-channels.toml")
        layout = load_btrfs_layout(REPO_ROOT / "os" / "storage" / "btrfs-layout.toml")

        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            priv, pub = generate_ed25519_keypair(tdir / "ota-keys")
            eng = BtrfsSnapshotEngine(tdir / "btrfs-pool", layout)
            eng.init_layout()
            root_sub = eng.subvol_path("@")
            (root_sub / "etc-avom-version").write_text("0.1.0\n", encoding="utf-8")
            (root_sub / "kernel.img").write_bytes(b"AVOM_KERNEL_V010")

            updater = AtomicOtaUpdater(eng, ota_cfg, trusted_pubkey=pub)

            # (a) Valid signed upgrade 0.1.0 -> 0.2.0
            b_020 = tdir / "bundle-0.2.0"
            create_signed_ota_bundle(
                b_020,
                version="0.2.0",
                channel="stable",
                payload_files={"kernel.img": b"AVOM_KERNEL_V020"},
                private_key=priv,
            )
            res_ok = updater.apply_update(b_020, current_version="0.1.0", actor="human_l3", health_check=lambda p: True)
            self.assertEqual(res_ok["status"], "COMMITTED")
            self.assertEqual(res_ok["active_version"], "0.2.0")
            sha_v020, _ = eng.tree_sha256("@")

            # (b) AI without L3 human rejected
            b_030 = tdir / "bundle-0.3.0"
            create_signed_ota_bundle(
                b_030,
                version="0.3.0",
                channel="stable",
                payload_files={"kernel.img": b"AVOM_KERNEL_V030_BAD"},
                private_key=priv,
            )
            with self.assertRaises(OtaSecurityError):
                updater.apply_update(b_030, current_version="0.2.0", actor="ai_agent")

            # (c1) Tampered manifest rejected
            b_tamper_m = tdir / "bundle-tamper-manifest"
            shutil.copytree(b_030, b_tamper_m)
            (b_tamper_m / "manifest.json").write_text(
                (b_tamper_m / "manifest.json").read_text(encoding="utf-8").replace("0.3.0", "0.3.1"),
                encoding="utf-8",
            )
            with self.assertRaises(OtaSecurityError):
                updater.apply_update(b_tamper_m, current_version="0.2.0", actor="human_l3")

            # (c2) Tampered payload rejected
            b_tamper_p = tdir / "bundle-tamper-payload"
            shutil.copytree(b_030, b_tamper_p)
            (b_tamper_p / "payload" / "kernel.img").write_bytes(b"EVIL_KERNEL")
            with self.assertRaises(OtaSecurityError):
                updater.apply_update(b_tamper_p, current_version="0.2.0", actor="human_l3")

            # (d) Downgrade 0.1.0 over 0.2.0 rejected
            b_down = tdir / "bundle-0.1.0"
            create_signed_ota_bundle(
                b_down,
                version="0.1.0",
                channel="stable",
                payload_files={"kernel.img": b"AVOM_KERNEL_V010"},
                private_key=priv,
            )
            with self.assertRaises(OtaSecurityError):
                updater.apply_update(b_down, current_version="0.2.0", actor="human_l3")

            # (e) Failed health check on 0.3.0 automatically rolls back bit-exact to 0.2.0
            res_rb = updater.apply_update(b_030, current_version="0.2.0", actor="human_l3", health_check=lambda p: False)
            self.assertEqual(res_rb["status"], "ROLLED_BACK")
            self.assertEqual(res_rb["active_version"], "0.2.0")
            self.assertTrue(res_rb["restored_bit_exact"])
            self.assertEqual(res_rb["restored_sha256"], sha_v020)
            self.assertEqual((root_sub / "etc-avom-version").read_text(encoding="utf-8").strip(), "0.2.0")
            self.assertEqual((root_sub / "kernel.img").read_bytes(), b"AVOM_KERNEL_V020")


class TestReleaseComplianceReadiness(unittest.TestCase):
    def test_real_repo_release_readiness_passes(self) -> None:
        report = audit_release_readiness(REPO_ROOT)
        self.assertTrue(report["passed"])
        self.assertEqual(report["license"], "Apache-2.0")
        self.assertTrue(report["containerfile_license_match"])
        self.assertTrue(report["key_hygiene"]["passed"])

    def test_missing_or_wrong_license_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            with self.assertRaises(ComplianceError):
                audit_release_readiness(tdir)


if __name__ == "__main__":
    unittest.main()
