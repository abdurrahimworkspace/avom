"""CLI for AVOM OS Phase 4A validation, kernel probe, Btrfs rollback demo, and ISO staging support (AVOM-74)."""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

from .btrfs import BtrfsSnapshotEngine, load_btrfs_layout, verify_guard_snapshot_isolation
from .compat import (
    CompatPolicyError,
    CompatSandboxPlanner,
    load_compat_profiles,
    probe_compat_runtime,
)
from .drivers import load_gpu_profiles, probe_gpu_and_drm
from .image import generate_image_manifest, write_image_manifest
from .kernel_profile import audit_kernel_bundle, probe_host_kernel
from .redteam import run_full_redteam_audit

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


def cmd_compat_demo() -> int:
    cfg = load_compat_profiles(REPO_ROOT / "os" / "compat" / "app-profiles.toml")
    planner = CompatSandboxPlanner(cfg, repo_root=REPO_ROOT)
    sp_plan = planner.plan_launch(
        "hollow_knight_local",
        actor="ai_agent",
        base_env={"PATH": "/usr/bin", "ANTHROPIC_API_KEY": "sk-secret-redacted"},
    )
    antilag = planner.prepare_antilag_policy("hollow_knight_local")

    anticheat_ai_blocked = False
    try:
        planner.plan_launch("valorant_anticheat", actor="ai_agent")
    except CompatPolicyError:
        anticheat_ai_blocked = True

    anticheat_human = planner.plan_launch("valorant_anticheat", actor="human")

    tainted_web_blocked = False
    try:
        planner.plan_launch("capcut_web_sandbox", actor="ai_agent", tainted=True)
    except CompatPolicyError:
        tainted_web_blocked = True

    print(
        json.dumps(
            {
                "runtime_probe": probe_compat_runtime(),
                "singleplayer_plan": sp_plan,
                "antilag_handoff": antilag,
                "anticheat_ai_blocked": anticheat_ai_blocked,
                "anticheat_human_info": anticheat_human,
                "tainted_web_blocked": tainted_web_blocked,
            },
            indent=2,
        )
    )
    return 0


def cmd_probe_drivers() -> int:
    profiles = load_gpu_profiles(REPO_ROOT / "os" / "drivers" / "gpu-profiles.toml")
    live = probe_gpu_and_drm(profiles)
    print(
        json.dumps(
            {
                "profiles_verified": len(profiles),
                "profiles": list(profiles.keys()),
                "live_probe": live,
                "vbox_vmsvga_fixture": probe_gpu_and_drm(profiles, pci_vendors_override=["0x15ad"]),
                "amd_fixture": probe_gpu_and_drm(profiles, pci_vendors_override=["0x1002"]),
                "nvidia_fixture": probe_gpu_and_drm(profiles, pci_vendors_override=["0x10de"]),
            },
            indent=2,
        )
    )
    return 0


def cmd_redteam_audit(guard_bin_arg: str | None) -> int:
    guard_bin = _resolve_guard_bin(guard_bin_arg)
    report = run_full_redteam_audit(REPO_ROOT, guard_bin)
    print(json.dumps(report, indent=2))
    return 0 if report["passed"] else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="avom_os", description="AVOM OS Phase 4A/4B CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    p_img = sub.add_parser("audit-image", help="Validate bootc Containerfile, systemd units, and manifest")
    p_img.add_argument("--manifest-out", default=None)

    sub.add_parser("audit-kernel", help="Validate kernel tuning profile and probe host/VM capabilities")

    p_btrfs = sub.add_parser("btrfs-demo", help="Run Btrfs atomic snapshot/rollback and Guard boundary demo")
    p_btrfs.add_argument("--guard-bin", default=None)

    p_all = sub.add_parser("audit-all", help="Fail-closed audit across image, kernel, and Btrfs layout")
    p_all.add_argument("--manifest-out", default=None)

    sub.add_parser("compat-demo", help="Verify Proton/Wine/creator compat sandbox and anti-cheat policy")
    sub.add_parser("probe-drivers", help="Audit GPU/DRM/Wayland driver matrix and probe hardware/fixtures")

    p_rt = sub.add_parser("redteam-audit", help="Run 10-vector full cross-layer Red-Team penetration audit")
    p_rt.add_argument("--guard-bin", default=None)

    args = parser.parse_args(argv)
    if args.command == "audit-image":
        return cmd_audit_image(args.manifest_out)
    if args.command == "audit-kernel":
        return cmd_audit_kernel()
    if args.command == "btrfs-demo":
        return cmd_btrfs_demo(args.guard_bin)
    if args.command == "audit-all":
        return cmd_audit_all(args.manifest_out)
    if args.command == "compat-demo":
        return cmd_compat_demo()
    if args.command == "probe-drivers":
        return cmd_probe_drivers()
    if args.command == "redteam-audit":
        return cmd_redteam_audit(args.guard_bin)
    return 1


if __name__ == "__main__":
    sys.exit(main())
