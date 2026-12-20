#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
DEFAULT_BIN="$REPO_ROOT/guard/target/x86_64-unknown-linux-musl/release/avom-guard"
GUARD_BIN="${1:-$DEFAULT_BIN}"

if [[ ! -x "$GUARD_BIN" ]]; then
  echo "ERROR: avom-guard binary not found or not executable at: $GUARD_BIN" >&2
  exit 1
fi

TMP_ISO="$(mktemp -d /tmp/avom-sprint5-iso-XXXXXX)"
cleanup() {
  rm -rf "$TMP_ISO"
}
trap cleanup EXIT

export PYTHONPATH="$REPO_ROOT/os"
export AVOM_GUARD_BIN="$GUARD_BIN"

echo "============================================================"
echo "AVOM OS (Phase 4A) - Sprint 5 Full OS Image & ISO Pipeline"
echo "Guard Binary : $GUARD_BIN"
echo "============================================================"

echo ""
echo "[1] Unit & Integration Tests (os/tests)"
python3 -m unittest discover -s "$REPO_ROOT/os/tests" -v

echo ""
echo "[2] Demo 1: Immutable RootFS Containerfile, Systemd Hardening & Manifest"
IMG_JSON="$(python3 -m avom_os audit-image)"
echo "$IMG_JSON" | python3 -c "
import json, sys
d = json.load(sys.stdin)
assert d['passed'] is True
assert d['immutable_label'] is True
assert d['guard_binary_installed'] is True
assert len(d['manifest_sha256']) == 64
assert len(d['services']) == 3
"
echo "PASS [2]: bootc Containerfile, 3 hardened systemd services, and SHA-256 manifest verified."

echo ""
echo "[3] Demo 2: Kernel Performance Profile & Host/VM Capability Probe"
KRN_JSON="$(python3 -m avom_os audit-kernel)"
echo "$KRN_JSON" | python3 -c "
import json, sys
d = json.load(sys.stdin)
assert d['bundle_audit']['passed'] is True
assert d['bundle_audit']['sysctl']['security_invariants_verified'] is True
assert d['bundle_audit']['zram']['compression_algorithm'] == 'zstd'
assert d['host_probe']['landlock_lsm_active'] is True
"
echo "PASS [3]: Kernel tuning security invariants & Linux Landlock probe verified."

echo ""
echo "[4] Demo 3: Btrfs Atomic Snapshot/Rollback & Guard Boundary"
BTRFS_JSON="$(python3 -m avom_os btrfs-demo --guard-bin "$GUARD_BIN")"
echo "$BTRFS_JSON"
echo "$BTRFS_JSON" | python3 -c "
import json, sys
d = json.load(sys.stdin)
for k in ('rollback_bit_exact', 'ai_snapshot_delete_blocked', 'blocked_snapshot_delete', 'blocked_snapshot_write', 'snapshot_intact', 'guard_audit_valid'):
    assert d[k] is True, f'{k} was False'
"
echo "PASS [4]: Atomic Btrfs rollback & kernel Guard snapshot isolation verified."

echo ""
echo "[5] Demo 4: UEFI ISO Staging Pipeline & SHA256SUMS Verification"
bash "$REPO_ROOT/os/iso/build_iso.sh" --mode stage --guard-bin "$GUARD_BIN" --output-dir "$TMP_ISO"
STAGE_ROOT="$TMP_ISO/iso-root"
test -f "$STAGE_ROOT/EFI/BOOT/grub.cfg"
test -f "$STAGE_ROOT/avom/build-manifest.json"
test -f "$STAGE_ROOT/avom/SHA256SUMS"
test -x "$STAGE_ROOT/avom/bin/avom-guard"
(cd "$STAGE_ROOT" && sha256sum -c avom/SHA256SUMS)
echo "PASS [5]: UEFI ISO staging tree and deterministic SHA256SUMS verified."

echo ""
echo "============================================================"
echo "ALL SPRINT 5 OS IMAGE, KERNEL, BTRFS & ISO PIPELINE TESTS PASSED"
echo "============================================================"
