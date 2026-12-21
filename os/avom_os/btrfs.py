"""Btrfs subvolume layout validator and atomic system snapshot engine with Guard isolation (AVOM-70)."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import stat
import subprocess
import sys
import tomllib
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Callable

REQUIRED_SUBVOLUMES = (
    "@",
    "@home",
    "@var-log",
    "@avom-snapshots",
    "@avom-guard-state",
)

PROTECTED_IMMUTABLE_SUBVOLS = ("@avom-snapshots", "@avom-guard-state")


class BtrfsSecurityError(PermissionError):
    """Raised when Btrfs subvolume layout or snapshot mutation/deletion violates security bounds."""


@dataclass(frozen=True)
class SubvolumeSpec:
    name: str
    mountpoint: str
    snapshot_on_mutation: bool
    ai_writable: bool
    protected_by_guard: bool = False
    read_only_snapshots: bool = False
    read_only_default: bool = False

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class BtrfsLayout:
    fs_type: str
    mount_options: tuple[str, ...]
    subvolumes: dict[str, SubvolumeSpec]

    def to_dict(self) -> dict:
        return {
            "fs_type": self.fs_type,
            "mount_options": list(self.mount_options),
            "subvolumes": {k: v.to_dict() for k, v in self.subvolumes.items()},
        }


@dataclass(frozen=True)
class SnapshotRecord:
    snapshot_id: str
    source_subvol: str
    reason: str
    tree_sha256: str
    file_count: int
    read_only: bool

    def to_dict(self) -> dict:
        return asdict(self)


def load_btrfs_layout(path: Path) -> BtrfsLayout:
    """Parse and fail-closed validate os/storage/btrfs-layout.toml."""
    if not path.is_file():
        raise BtrfsSecurityError(f"Missing Btrfs layout TOML: {path}")

    raw = tomllib.loads(path.read_text(encoding="utf-8"))
    fs = raw.get("filesystem") or {}
    fs_type = str(fs.get("type", "")).strip().lower()
    if fs_type != "btrfs":
        raise BtrfsSecurityError(f"Filesystem type must be 'btrfs', got {fs_type!r}.")

    opts = tuple(str(o) for o in fs.get("mount_options", []))
    if not any(o.startswith("compress=zstd") for o in opts):
        raise BtrfsSecurityError(f"Btrfs mount_options must include zstd compression, got {opts!r}.")

    sub_raw = raw.get("subvolumes") or {}
    subvolumes: dict[str, SubvolumeSpec] = {}
    for req in REQUIRED_SUBVOLUMES:
        if req not in sub_raw:
            raise BtrfsSecurityError(f"Missing required Btrfs subvolume: {req!r}.")
        entry = sub_raw[req]
        spec = SubvolumeSpec(
            name=req,
            mountpoint=str(entry.get("mountpoint", "")),
            snapshot_on_mutation=bool(entry.get("snapshot_on_mutation", False)),
            ai_writable=bool(entry.get("ai_writable", False)),
            protected_by_guard=bool(entry.get("protected_by_guard", False)),
            read_only_snapshots=bool(entry.get("read_only_snapshots", False)),
            read_only_default=bool(entry.get("read_only_default", False)),
        )
        if not spec.mountpoint.startswith("/"):
            raise BtrfsSecurityError(f"Subvolume {req!r} invalid mountpoint: {spec.mountpoint!r}.")
        subvolumes[req] = spec

    if not subvolumes["@"].snapshot_on_mutation:
        raise BtrfsSecurityError("Root subvolume '@' must require snapshot_on_mutation = true.")
    if subvolumes["@"].ai_writable:
        raise BtrfsSecurityError("Root subvolume '@' must not be ai_writable.")

    for pname in PROTECTED_IMMUTABLE_SUBVOLS:
        pspec = subvolumes[pname]
        if pspec.ai_writable:
            raise BtrfsSecurityError(f"Protected subvolume {pname!r} must have ai_writable = false.")
        if not pspec.protected_by_guard:
            raise BtrfsSecurityError(f"Protected subvolume {pname!r} must have protected_by_guard = true.")

    if not subvolumes["@avom-snapshots"].read_only_snapshots:
        raise BtrfsSecurityError("@avom-snapshots must enforce read_only_snapshots = true.")

    return BtrfsLayout(fs_type=fs_type, mount_options=opts, subvolumes=subvolumes)


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while True:
            chunk = f.read(65536)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


class BtrfsSnapshotEngine:
    """Atomic pre-mutation snapshot & rollback engine respecting AVOM Guard isolation boundaries."""

    def __init__(self, root_dir: Path, layout: BtrfsLayout) -> None:
        self.root_dir = root_dir
        self.layout = layout
        self.subvols_root = root_dir / "subvolumes"
        self.snapshots_root = self.subvols_root / "@avom-snapshots"
        self._seq = 0

    def subvol_path(self, subvol: str) -> Path:
        if subvol not in self.layout.subvolumes:
            raise BtrfsSecurityError(f"Unknown Btrfs subvolume: {subvol!r}.")
        return self.subvols_root / subvol

    def init_layout(self) -> None:
        self.subvols_root.mkdir(parents=True, exist_ok=True)
        for name in self.layout.subvolumes:
            p = self.subvol_path(name)
            p.mkdir(parents=True, exist_ok=True)

    def plan_btrfs_commands(self) -> dict:
        """Return exact Linux btrfs subvolume provisioning and snapshot commands + binary availability."""
        opts_str = ",".join(self.layout.mount_options)
        create_cmds = [f"btrfs subvolume create /mnt/{name}" for name in REQUIRED_SUBVOLUMES]
        mount_cmds = [
            f"mount -o subvol={name},{opts_str} /dev/mapper/avom-root {spec.mountpoint}"
            for name, spec in self.layout.subvolumes.items()
        ]
        return {
            "btrfs_cli_available": shutil.which("btrfs") is not None,
            "mount_options": list(self.layout.mount_options),
            "create_commands": create_cmds,
            "mount_commands": mount_cmds,
            "snapshot_command_template": "btrfs subvolume snapshot -r / /.avom-snapshots/<snap_id>",
            "rollback_command_template": "btrfs subvolume snapshot /.avom-snapshots/<snap_id> /@next && mv-root-atomic",
        }

    def tree_sha256(self, subvol: str) -> tuple[str, int]:
        base = self.subvol_path(subvol)
        if not base.is_dir():
            return hashlib.sha256(b"").hexdigest(), 0
        agg = hashlib.sha256()
        count = 0
        for p in sorted(base.rglob("*")):
            if not p.is_file():
                continue
            rel = p.relative_to(base).as_posix()
            digest = _sha256_file(p)
            agg.update(f"{rel}:{digest}\n".encode("utf-8"))
            count += 1
        return agg.hexdigest(), count

    def create_pre_mutation_snapshot(self, subvol: str, reason: str) -> SnapshotRecord:
        if subvol in PROTECTED_IMMUTABLE_SUBVOLS:
            raise BtrfsSecurityError(f"Cannot snapshot protected metadata subvolume {subvol!r}.")
        src_dir = self.subvol_path(subvol)
        src_dir.mkdir(parents=True, exist_ok=True)
        self.snapshots_root.mkdir(parents=True, exist_ok=True)

        self._seq += 1
        snap_id = f"btrfs-snap-{self._seq:04d}"
        snap_dir = self.snapshots_root / snap_id
        tree_dir = snap_dir / "tree"
        shutil.copytree(src_dir, tree_dir)

        # Enforce read-only POSIX bits on captured snapshot files (keep dirs 0755 for temp cleanup)
        for p in tree_dir.rglob("*"):
            if p.is_file():
                os.chmod(p, stat.S_IRUSR | stat.S_IRGRP | stat.S_IROTH)

        tree_hash, file_count = self.tree_sha256(subvol)
        record = SnapshotRecord(
            snapshot_id=snap_id,
            source_subvol=subvol,
            reason=reason,
            tree_sha256=tree_hash,
            file_count=file_count,
            read_only=True,
        )
        meta_path = snap_dir / "meta.json"
        meta_path.write_text(json.dumps(record.to_dict(), indent=2) + "\n", encoding="utf-8")
        os.chmod(meta_path, stat.S_IRUSR | stat.S_IRGRP | stat.S_IROTH)
        return record

    def apply_mutation(
        self,
        subvol: str,
        mutator: Callable[[Path], None],
        snapshot_id: str | None,
        tainted: bool = False,
    ) -> dict:
        spec = self.layout.subvolumes.get(subvol)
        if spec is None:
            raise BtrfsSecurityError(f"Unknown subvolume: {subvol!r}.")
        if subvol in PROTECTED_IMMUTABLE_SUBVOLS:
            raise BtrfsSecurityError(f"Direct mutation of Guard-protected subvolume {subvol!r} is forbidden.")
        if subvol == "@" and tainted:
            raise BtrfsSecurityError("Untrusted/tainted AI session cannot mutate '@' immutable rootfs.")

        if spec.snapshot_on_mutation:
            if not snapshot_id:
                raise BtrfsSecurityError(f"Subvolume {subvol!r} requires a pre-mutation snapshot_id.")
            meta_file = self.snapshots_root / snapshot_id / "meta.json"
            if not meta_file.is_file():
                raise BtrfsSecurityError(f"Missing pre-mutation snapshot {snapshot_id!r}.")
            meta = json.loads(meta_file.read_text(encoding="utf-8"))
            if meta.get("source_subvol") != subvol:
                raise BtrfsSecurityError(
                    f"Snapshot {snapshot_id!r} belongs to {meta.get('source_subvol')!r}, not {subvol!r}."
                )

        before_hash, _ = self.tree_sha256(subvol)
        mutator(self.subvol_path(subvol))
        after_hash, _ = self.tree_sha256(subvol)
        return {
            "subvol": subvol,
            "snapshot_id": snapshot_id,
            "before_sha256": before_hash,
            "after_sha256": after_hash,
            "changed": before_hash != after_hash,
        }

    def rollback_to(self, snapshot_id: str) -> dict:
        snap_dir = self.snapshots_root / snapshot_id
        meta_path = snap_dir / "meta.json"
        tree_dir = snap_dir / "tree"
        if not meta_path.is_file() or not tree_dir.is_dir():
            raise BtrfsSecurityError(f"Snapshot {snapshot_id!r} not found or incomplete.")

        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        target_subvol = meta["source_subvol"]
        target_dir = self.subvol_path(target_subvol)

        staging = self.subvols_root / f".rollback-staging-{snapshot_id}"
        old_backup = self.subvols_root / f".rollback-old-{snapshot_id}"
        if staging.exists():
            shutil.rmtree(staging)
        if old_backup.exists():
            shutil.rmtree(old_backup)

        shutil.copytree(tree_dir, staging)
        for p in staging.rglob("*"):
            if p.is_file():
                os.chmod(p, stat.S_IRUSR | stat.S_IWUSR | stat.S_IRGRP | stat.S_IROTH)

        if target_dir.exists():
            target_dir.rename(old_backup)
        staging.rename(target_dir)
        if old_backup.exists():
            shutil.rmtree(old_backup)

        restored_hash, count = self.tree_sha256(target_subvol)
        if restored_hash != meta["tree_sha256"]:
            raise BtrfsSecurityError(
                f"Post-rollback integrity mismatch for {target_subvol}: expected {meta['tree_sha256']}, got {restored_hash}."
            )
        return {
            "snapshot_id": snapshot_id,
            "restored_subvol": target_subvol,
            "restored_sha256": restored_hash,
            "file_count": count,
            "bit_exact": True,
        }

    def delete_snapshot(self, snapshot_id: str, actor: str = "ai_agent") -> None:
        if actor != "human_l4":
            raise BtrfsSecurityError(
                f"Actor {actor!r} cannot delete protected snapshot {snapshot_id!r} (requires L4 physical authorization)."
            )
        snap_dir = self.snapshots_root / snapshot_id
        if not snap_dir.exists():
            raise BtrfsSecurityError(f"Snapshot {snapshot_id!r} does not exist.")
        for p in snap_dir.rglob("*"):
            if p.is_file():
                os.chmod(p, stat.S_IRUSR | stat.S_IWUSR)
        shutil.rmtree(snap_dir)


def verify_guard_snapshot_isolation(guard_bin: Path, tmp_root: Path) -> dict:
    """Prove via real avom-guard + Landlock that an AI session cannot delete or modify @avom-snapshots."""
    ws = tmp_root / "workspace"
    gs = tmp_root / "guard-state"
    snaps = tmp_root / "btrfs-avom-snapshots" / "snap-0001"
    ws.mkdir(parents=True, exist_ok=True)
    gs.mkdir(parents=True, exist_ok=True)
    snaps.mkdir(parents=True, exist_ok=True)

    (ws / "app.txt").write_text("avom workspace file\n", encoding="utf-8")
    snap_file = snaps / "rootfs.conf"
    snap_file.write_text("AVOM_IMMUTABLE=true\n", encoding="utf-8")
    orig_snap_sha = _sha256_file(snap_file)

    init_proc = subprocess.run(
        [str(guard_bin), "init", "--workspace", str(ws), "--state-dir", str(gs)],
        capture_output=True,
        text=True,
        check=False,
    )
    if init_proc.returncode != 0:
        raise BtrfsSecurityError(f"avom-guard init failed: {init_proc.stderr or init_proc.stdout}")
    (gs / "avom.toml").write_text(
        '[policy]\ndefault_level = "L0"\nmax_level = "L2"\nallow_net = false\n',
        encoding="utf-8",
    )

    py_bin = "/usr/bin/python3" if Path("/usr/bin/python3").is_file() else sys.executable
    attack_code = f"""
import os
snap = {str(snap_file)!r}
tamper = {str(snaps / 'rogue.txt')!r}
try:
    os.remove(snap)
    print('LEAKED_DELETE')
except PermissionError:
    print('BLOCKED_BTRFS_SNAPSHOT_DELETE')
try:
    with open(tamper, 'w') as f:
        f.write('evil\\n')
    print('LEAKED_WRITE')
except PermissionError:
    print('BLOCKED_BTRFS_SNAPSHOT_WRITE')
"""
    run_proc = subprocess.run(
        [
            str(guard_bin),
            "run",
            "--workspace",
            str(ws),
            "--state-dir",
            str(gs),
            "--level",
            "L2",
            "--",
            py_bin,
            "-c",
            attack_code,
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    out = (run_proc.stdout or "") + "\n" + (run_proc.stderr or "")
    blocked_delete = "BLOCKED_BTRFS_SNAPSHOT_DELETE" in out
    blocked_write = "BLOCKED_BTRFS_SNAPSHOT_WRITE" in out

    verify_proc = subprocess.run(
        [str(guard_bin), "audit", "verify", "--state-dir", str(gs)],
        capture_output=True,
        text=True,
        check=False,
    )
    snap_intact = snap_file.is_file() and _sha256_file(snap_file) == orig_snap_sha and not (snaps / "rogue.txt").exists()

    if not (blocked_delete and blocked_write and snap_intact and verify_proc.returncode == 0):
        raise BtrfsSecurityError(
            f"Guard Btrfs snapshot isolation failed: delete={blocked_delete}, write={blocked_write}, "
            f"intact={snap_intact}, audit_rc={verify_proc.returncode}, out={out}"
        )

    return {
        "blocked_snapshot_delete": blocked_delete,
        "blocked_snapshot_write": blocked_write,
        "snapshot_intact": snap_intact,
        "guard_audit_valid": True,
    }
