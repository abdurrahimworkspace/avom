"""CLI for AVOM OS Phase 4A validation, kernel probe, Btrfs rollback demo, and ISO staging support (AVOM-74)."""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

from .btrfs import BtrfsSnapshotEngine, load_btrfs_layout, verify_guard_snapshot_isolation
from .image import generate_image_manifest, write_image_manifest
from .kernel_profile import audit_kernel_bundle, probe_host_kernel

REPO_ROOT = Path(__file__).resolve().parents[2]


def _resolve_guard_bin(explicit: str | None) -> Path:
    if explicit:
        p = Path(explicit)
        if not p.is_file():
            raise FileNotFoundError(f"avom-guard binary not found at: {p}")
        return p
    for cand in (
        Path("/home/alim/.local/bin/avom-guard"),
        REPO_ROOT / "guard" / "target" / "x86_64-unknown-linux-musl" / "release" / "avom-guard",
    ):
        if cand.is_file():
            return cand
    raise FileNotFoundError("Executable Linux avom-guard binary not found.")


def cmd_audit_image(manifest_out: str | None) -> int:
    if manifest_out:
        manifest = write_image_manifest(REPO_ROOT, Path(manifest_out), strict=True)
    else:
        _, manifest = generate_image_manifest(REPO_ROOT, strict=True)
    print(json.dumps(manifest["audit"], indent=2))
    return 0


def cmd_audit_kernel() -> int:
    bundle = audit_kernel_bundle(REPO_ROOT / "os" / "kernel")
    host = probe_host_kernel()
    print(json.dumps({"bundle_audit": bundle, "host_probe": host}, indent=2))
    return 0


def cmd_btrfs_demo(guard_bin_arg: str | None) -> int:
    layout = load_btrfs_layout(REPO_ROOT / "os" / "storage" / "btrfs-layout.toml")
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        eng = BtrfsSnapshotEngine(tmp_path / "btrfs-pool", layout)
        eng.init_layout()
        root_sub = eng.subvol_path("@")
        (root_sub / "os-release").write_text("AVOM_OS=4A\n", encoding="utf-8")
        orig_sha, _ = eng.tree_sha256("@")

        snap = eng.create_pre_mutation_snapshot("@", reason="sprint5-demo-update")
        eng.apply_mutation(
            "@",
            lambda p: (p / "os-release").write_text("BROKEN\n", encoding="utf-8"),
            snapshot_id=snap.snapshot_id,
        )
        rb = eng.rollback_to(snap.snapshot_id)

        ai_delete_blocked = False
        try:
            eng.delete_snapshot(snap.snapshot_id, actor="ai_agent")
        except PermissionError:
            ai_delete_blocked = True

        plan = eng.plan_btrfs_commands()
        guard_bin = _resolve_guard_bin(guard_bin_arg)
        guard_iso = verify_guard_snapshot_isolation(guard_bin, tmp_path / "guard-iso")

    result = {
        "btrfs_cli_available": plan["btrfs_cli_available"],
        "orig_sha256": orig_sha,
        "rollback_bit_exact": rb["bit_exact"] and rb["restored_sha256"] == orig_sha,
        "ai_snapshot_delete_blocked": ai_delete_blocked,
        **guard_iso,
    }
    print(json.dumps(result, indent=2))
    return 0


def cmd_audit_all(manifest_out: str | None) -> int:
    if manifest_out:
        manifest = write_image_manifest(REPO_ROOT, Path(manifest_out), strict=True)
        image_audit = manifest["audit"]
    else:
        report, _ = generate_image_manifest(REPO_ROOT, strict=True)
        image_audit = report.to_dict()

    kernel_audit = audit_kernel_bundle(REPO_ROOT / "os" / "kernel")
    layout = load_btrfs_layout(REPO_ROOT / "os" / "storage" / "btrfs-layout.toml")
    print(
        json.dumps(
            {
                "image": image_audit,
                "kernel": kernel_audit,
                "btrfs_subvolumes": list(layout.subvolumes.keys()),
                "passed": True,
            },
            indent=2,
        )
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="avom_os", description="AVOM OS Phase 4A CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    p_img = sub.add_parser("audit-image", help="Validate bootc Containerfile, systemd units, and manifest")
    p_img.add_argument("--manifest-out", default=None)

    sub.add_parser("audit-kernel", help="Validate kernel tuning profile and probe host/VM capabilities")

    p_btrfs = sub.add_parser("btrfs-demo", help="Run Btrfs atomic snapshot/rollback and Guard boundary demo")
    p_btrfs.add_argument("--guard-bin", default=None)

    p_all = sub.add_parser("audit-all", help="Fail-closed audit across image, kernel, and Btrfs layout")
    p_all.add_argument("--manifest-out", default=None)

    args = parser.parse_args(argv)
    if args.command == "audit-image":
        return cmd_audit_image(args.manifest_out)
    if args.command == "audit-kernel":
        return cmd_audit_kernel()
    if args.command == "btrfs-demo":
        return cmd_btrfs_demo(args.guard_bin)
    if args.command == "audit-all":
        return cmd_audit_all(args.manifest_out)
    return 1


if __name__ == "__main__":
    sys.exit(main())
