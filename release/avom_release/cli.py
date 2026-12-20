"""CLI for AVOM OS Phase 5: Ed25519 code signing, RSA-4096 Secure Boot MOK, OTA rollback & readiness."""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

from .compliance import audit_release_readiness
from .ota import (
    AtomicOtaUpdater,
    OtaSecurityError,
    create_signed_ota_bundle,
    load_ota_config,
)
from .signing import (
    audit_repo_key_hygiene,
    generate_ed25519_keypair,
    generate_mok_certificate,
    load_signing_policy,
    sign_manifest_ed25519,
    verify_manifest_ed25519,
)

REPO_ROOT = Path(__file__).resolve().parents[2]


def cmd_sign_demo() -> int:
    policy = load_signing_policy(REPO_ROOT / "release" / "signing-policy.toml")
    with tempfile.TemporaryDirectory(prefix="avom-sign-demo-") as tmp:
        tdir = Path(tmp)
        priv, pub = generate_ed25519_keypair(tdir / "ed25519")
        _, wrong_pub = generate_ed25519_keypair(tdir / "ed25519-wrong")

        manifest = tdir / "manifest.json"
        manifest.write_bytes(b'{"release":"avom-os-0.2.0","immutable":true}\n')
        sig = sign_manifest_ed25519(manifest, priv, tdir / "manifest.json.sig")

        valid_ok = verify_manifest_ed25519(manifest, sig, pub)
        wrong_key_rejected = not verify_manifest_ed25519(manifest, sig, wrong_pub)

        tampered = tdir / "manifest-tampered.json"
        tampered.write_bytes(b'{"release":"avom-os-0.2.1","immutable":true}\n')
        tamper_rejected = not verify_manifest_ed25519(tampered, sig, pub)

        mok = generate_mok_certificate(tdir / "mok", policy)
        hygiene = audit_repo_key_hygiene(REPO_ROOT)

    print(
        json.dumps(
            {
                "algorithm": policy.algorithm,
                "valid_signature_verified": valid_ok,
                "tamper_rejected": tamper_rejected,
                "wrong_pubkey_rejected": wrong_key_rejected,
                "mok_cn": mok["mok_cn"],
                "mok_rsa_bits": mok["rsa_bits"],
                "mok_der_bytes": mok["mok_der_bytes"],
                "repo_key_hygiene_clean": hygiene["passed"],
            },
            indent=2,
        )
    )
    return 0


def cmd_ota_demo() -> int:
    os_dir = str(REPO_ROOT / "os")
    if os_dir not in sys.path:
        sys.path.insert(0, os_dir)
    from avom_os.btrfs import BtrfsSnapshotEngine, load_btrfs_layout

    ota_cfg = load_ota_config(REPO_ROOT / "release" / "ota-channels.toml")
    layout = load_btrfs_layout(REPO_ROOT / "os" / "storage" / "btrfs-layout.toml")

    with tempfile.TemporaryDirectory(prefix="avom-ota-demo-") as tmp:
        tdir = Path(tmp)
        priv, pub = generate_ed25519_keypair(tdir / "ota-keys")
        eng = BtrfsSnapshotEngine(tdir / "btrfs-pool", layout)
        eng.init_layout()
        root_sub = eng.subvol_path("@")
        (root_sub / "etc-avom-version").write_text("0.1.0\n", encoding="utf-8")
        (root_sub / "kernel.img").write_bytes(b"AVOM_KERNEL_0_1_0")

        updater = AtomicOtaUpdater(eng, ota_cfg, trusted_pubkey=pub)

        b_020 = tdir / "b020"
        create_signed_ota_bundle(b_020, "0.2.0", "stable", {"kernel.img": b"AVOM_KERNEL_0_2_0"}, priv)
        up_res = updater.apply_update(b_020, "0.1.0", actor="human_l3", health_check=lambda p: True)
        sha_020, _ = eng.tree_sha256("@")

        ai_blocked = False
        b_030 = tdir / "b030"
        create_signed_ota_bundle(b_030, "0.3.0", "stable", {"kernel.img": b"AVOM_KERNEL_0_3_0_FAIL"}, priv)
        try:
            updater.apply_update(b_030, "0.2.0", actor="ai_agent")
        except OtaSecurityError:
            ai_blocked = True

        downgrade_blocked = False
        b_010 = tdir / "b010"
        create_signed_ota_bundle(b_010, "0.1.0", "stable", {"kernel.img": b"AVOM_KERNEL_0_1_0"}, priv)
        try:
            updater.apply_update(b_010, "0.2.0", actor="human_l3")
        except OtaSecurityError:
            downgrade_blocked = True

        rb_res = updater.apply_update(b_030, "0.2.0", actor="human_l3", health_check=lambda p: False)

    print(
        json.dumps(
            {
                "upgrade_committed": up_res["status"] == "COMMITTED" and up_res["active_version"] == "0.2.0",
                "ai_ota_without_l3_blocked": ai_blocked,
                "downgrade_blocked": downgrade_blocked,
                "failed_healthcheck_status": rb_res["status"],
                "auto_rollback_bit_exact": rb_res["restored_bit_exact"] and rb_res["restored_sha256"] == sha_020,
                "restored_version": rb_res["active_version"],
            },
            indent=2,
        )
    )
    return 0


def cmd_check_readiness() -> int:
    report = audit_release_readiness(REPO_ROOT)
    print(json.dumps(report, indent=2))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="avom_release", description="AVOM OS Phase 5 Release CLI")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("sign-demo", help="Verify OpenSSL Ed25519 signing, RSA-4096 MOK, and key hygiene")
    sub.add_parser("ota-demo", help="Verify signed A/B OTA update, anti-downgrade, and Btrfs auto-rollback")
    sub.add_parser("check-readiness", help="Run Apache-2.0 legal, trademark, and policy readiness audit")

    args = parser.parse_args(argv)
    if args.command == "sign-demo":
        return cmd_sign_demo()
    if args.command == "ota-demo":
        return cmd_ota_demo()
    if args.command == "check-readiness":
        return cmd_check_readiness()
    return 1


if __name__ == "__main__":
    sys.exit(main())
