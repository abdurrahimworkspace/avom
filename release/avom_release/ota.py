"""Atomic A/B OTA updater with Ed25519 signature verification, anti-downgrade, and Btrfs auto-rollback."""

from __future__ import annotations

import hashlib
import json
import re
import sys
import tomllib
from dataclasses import asdict, dataclass
from pathlib import Path, PurePosixPath
from typing import Callable

from .signing import sign_manifest_ed25519, verify_manifest_ed25519

REPO_ROOT = Path(__file__).resolve().parents[2]
OS_PKG_DIR = str(REPO_ROOT / "os")
if (REPO_ROOT / "os").is_dir() and OS_PKG_DIR not in sys.path:
    sys.path.insert(0, OS_PKG_DIR)

from avom_os.btrfs import BtrfsSnapshotEngine  # noqa: E402

SEMVER_RE = re.compile(r"^(\d+)\.(\d+)\.(\d+)$")


class OtaSecurityError(PermissionError):
    """Raised when OTA signature, SemVer downgrade check, actor authorization, or payload integrity fails."""


@dataclass(frozen=True)
class OtaChannelSpec:
    channel: str
    min_version: str
    rollout_percentage: int


@dataclass(frozen=True)
class OtaConfig:
    require_ed25519_signature: bool
    block_downgrade: bool
    require_btrfs_pre_update_snapshot: bool
    auto_rollback_on_healthcheck_failure: bool
    ai_can_trigger_ota_without_l3_human: bool
    channels: dict[str, OtaChannelSpec]

    def to_dict(self) -> dict:
        return {
            "require_ed25519_signature": self.require_ed25519_signature,
            "block_downgrade": self.block_downgrade,
            "require_btrfs_pre_update_snapshot": self.require_btrfs_pre_update_snapshot,
            "auto_rollback_on_healthcheck_failure": self.auto_rollback_on_healthcheck_failure,
            "ai_can_trigger_ota_without_l3_human": self.ai_can_trigger_ota_without_l3_human,
            "channels": {k: asdict(v) for k, v in self.channels.items()},
        }


def parse_semver(version: str) -> tuple[int, int, int]:
    m = SEMVER_RE.match(version.strip())
    if not m:
        raise OtaSecurityError(f"Invalid SemVer string: {version!r} (expected MAJOR.MINOR.PATCH).")
    return int(m.group(1)), int(m.group(2)), int(m.group(3))


def load_ota_config(path: Path) -> OtaConfig:
    """Parse and fail-closed validate release/ota-channels.toml."""
    if not path.is_file():
        raise OtaSecurityError(f"Missing OTA channels config: {path}")

    raw = tomllib.loads(path.read_text(encoding="utf-8"))
    pol = raw.get("policy") or {}

    req_sig = bool(pol.get("require_ed25519_signature", False))
    block_down = bool(pol.get("block_downgrade", False))
    req_snap = bool(pol.get("require_btrfs_pre_update_snapshot", False))
    auto_rb = bool(pol.get("auto_rollback_on_healthcheck_failure", False))
    ai_bypass = bool(pol.get("ai_can_trigger_ota_without_l3_human", True))

    if not req_sig or not block_down or not req_snap or not auto_rb or ai_bypass:
        raise OtaSecurityError("Fail-closed violation in ota-channels.toml policy invariants.")

    channels_raw = raw.get("channels") or {}
    if "stable" not in channels_raw:
        raise OtaSecurityError("OTA channels config must define 'stable' channel.")

    channels: dict[str, OtaChannelSpec] = {}
    for cname, entry in channels_raw.items():
        min_v = str(entry.get("min_version", ""))
        parse_semver(min_v)
        pct = int(entry.get("rollout_percentage", 0))
        if pct <= 0 or pct > 100:
            raise OtaSecurityError(f"Channel '{cname}' invalid rollout_percentage: {pct}.")
        channels[cname] = OtaChannelSpec(
            channel=str(entry.get("channel", cname)),
            min_version=min_v,
            rollout_percentage=pct,
        )

    return OtaConfig(
        require_ed25519_signature=req_sig,
        block_downgrade=block_down,
        require_btrfs_pre_update_snapshot=req_snap,
        auto_rollback_on_healthcheck_failure=auto_rb,
        ai_can_trigger_ota_without_l3_human=ai_bypass,
        channels=channels,
    )


def _validate_rel_posix(rel: str) -> PurePosixPath:
    p = PurePosixPath(rel)
    if p.is_absolute() or ".." in p.parts or not rel or rel.startswith("/"):
        raise OtaSecurityError(f"Unsafe OTA payload relative path rejected: {rel!r}.")
    return p


def create_signed_ota_bundle(
    bundle_dir: Path,
    version: str,
    channel: str,
    payload_files: dict[str, bytes],
    private_key: Path,
) -> dict:
    """Create a deterministic OTA bundle directory containing payload, manifest.json, and manifest.json.sig."""
    parse_semver(version)
    bundle_dir.mkdir(parents=True, exist_ok=True)
    payload_root = bundle_dir / "payload"
    payload_root.mkdir(parents=True, exist_ok=True)

    file_hashes: dict[str, str] = {}
    for rel, content in sorted(payload_files.items()):
        clean_rel = _validate_rel_posix(rel)
        dest = payload_root.joinpath(*clean_rel.parts)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(content)
        file_hashes[clean_rel.as_posix()] = hashlib.sha256(content).hexdigest()

    manifest = {
        "schema": "avom-ota-manifest-v1",
        "version": version,
        "channel": channel,
        "files": file_hashes,
    }
    manifest_path = bundle_dir / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    sig_path = bundle_dir / "manifest.json.sig"
    sign_manifest_ed25519(manifest_path, private_key, sig_path)
    return manifest


class AtomicOtaUpdater:
    """Applies signed A/B OTA updates over Btrfs subvolume '@' with anti-downgrade & auto-rollback."""

    def __init__(self, btrfs_engine: BtrfsSnapshotEngine, config: OtaConfig, trusted_pubkey: Path) -> None:
        self.btrfs_engine = btrfs_engine
        self.config = config
        self.trusted_pubkey = trusted_pubkey

    def apply_update(
        self,
        bundle_dir: Path,
        current_version: str,
        actor: str = "human_l3",
        health_check: Callable[[Path], bool] | None = None,
    ) -> dict:
        if actor != "human_l3" and not self.config.ai_can_trigger_ota_without_l3_human:
            raise OtaSecurityError(
                f"Actor {actor!r} cannot trigger OTA update without L3 human physical confirmation."
            )

        manifest_path = bundle_dir / "manifest.json"
        sig_path = bundle_dir / "manifest.json.sig"
        if not manifest_path.is_file() or not sig_path.is_file():
            raise OtaSecurityError("OTA bundle missing manifest.json or detached Ed25519 signature.")

        if self.config.require_ed25519_signature and not verify_manifest_ed25519(
            manifest_path, sig_path, self.trusted_pubkey
        ):
            raise OtaSecurityError("OTA Ed25519 signature verification FAILED; update rejected fail-closed.")

        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        channel = str(manifest.get("channel", ""))
        if channel not in self.config.channels:
            raise OtaSecurityError(f"Unknown OTA channel {channel!r}.")

        target_version = str(manifest.get("version", ""))
        if self.config.block_downgrade and parse_semver(target_version) <= parse_semver(current_version):
            raise OtaSecurityError(
                f"Anti-downgrade blocked OTA update: target {target_version!r} <= current {current_version!r}."
            )

        files_map = manifest.get("files") or {}
        if not files_map:
            raise OtaSecurityError("OTA manifest files map is empty.")

        payload_root = bundle_dir / "payload"
        staged_bytes: dict[PurePosixPath, bytes] = {}
        for rel, expected_sha in files_map.items():
            clean_rel = _validate_rel_posix(rel)
            src = payload_root.joinpath(*clean_rel.parts)
            if not src.is_file():
                raise OtaSecurityError(f"OTA payload file missing: {rel}")
            raw = src.read_bytes()
            actual_sha = hashlib.sha256(raw).hexdigest()
            if actual_sha != expected_sha:
                raise OtaSecurityError(
                    f"OTA payload SHA-256 mismatch for {rel}: expected {expected_sha}, got {actual_sha}."
                )
            staged_bytes[clean_rel] = raw

        snap = self.btrfs_engine.create_pre_mutation_snapshot(
            "@",
            reason=f"ota-{current_version}-to-{target_version}",
        )

        def _write_ota_payload(root_subvol: Path) -> None:
            for clean_rel, raw in staged_bytes.items():
                dest = root_subvol.joinpath(*clean_rel.parts)
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(raw)
            (root_subvol / "etc-avom-version").write_text(f"{target_version}\n", encoding="utf-8")

        self.btrfs_engine.apply_mutation("@", _write_ota_payload, snapshot_id=snap.snapshot_id, tainted=False)

        healthy = True if health_check is None else bool(health_check(self.btrfs_engine.subvol_path("@")))
        if not healthy:
            rb = self.btrfs_engine.rollback_to(snap.snapshot_id)
            return {
                "status": "ROLLED_BACK",
                "active_version": current_version,
                "rejected_version": target_version,
                "snapshot_id": snap.snapshot_id,
                "restored_bit_exact": rb["bit_exact"],
                "restored_sha256": rb["restored_sha256"],
            }

        return {
            "status": "COMMITTED",
            "active_version": target_version,
            "previous_version": current_version,
            "snapshot_id": snap.snapshot_id,
            "files_updated": len(staged_bytes),
        }
