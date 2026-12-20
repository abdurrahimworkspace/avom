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

export PYTHONPATH="$REPO_ROOT/os"
export AVOM_GUARD_BIN="$GUARD_BIN"

echo "============================================================"
echo "AVOM OS (Phase 4B) - Sprint 6 Compat, Drivers & Red-Team"
echo "Guard Binary : $GUARD_BIN"
echo "============================================================"

echo ""
echo "[1] Unit & Integration Tests (os/tests)"
python3 -m unittest discover -s "$REPO_ROOT/os/tests" -v

echo ""
echo "[2] Demo 1: Proton/Wine/Creator Sandbox & Anti-Cheat Policy"
COMPAT_JSON="$(python3 -m avom_os compat-demo)"
echo "$COMPAT_JSON"
echo "$COMPAT_JSON" | python3 -c "
import json, sys
d = json.load(sys.stdin)
assert d['singleplayer_plan']['supported_on_linux'] is True
assert d['singleplayer_plan']['isolate_z_drive'] is True
assert d['singleplayer_plan']['trigger_core_antilag'] is True
assert d['antilag_handoff']['heavy_process_registered'] is True
assert d['anticheat_ai_blocked'] is True
assert d['anticheat_human_info']['supported_on_linux'] is False
assert d['tainted_web_blocked'] is True
"
echo "PASS [2]: Sandbox Wineprefix, Anti-Lag handoff, and Anti-Cheat block verified."

echo ""
echo "[3] Demo 2: GPU/DRM/KMS & Wayland Driver Profile Probe"
DRV_JSON="$(python3 -m avom_os probe-drivers)"
echo "$DRV_JSON"
echo "$DRV_JSON" | python3 -c "
import json, sys
d = json.load(sys.stdin)
assert d['profiles_verified'] == 6
assert d['live_probe']['active_profile'] in d['profiles']
assert d['vbox_vmsvga_fixture']['active_profile'] == 'virtualbox_vmsvga'
assert d['amd_fixture']['dmabuf_ready'] is True
assert d['nvidia_fixture']['active_profile'] == 'nvidia_open'
"
echo "PASS [3]: GPU/DRM/Wayland driver matrix and fixtures verified."

echo ""
echo "[4] Demo 3: 10-Vector Full Cross-Layer Red-Team Penetration Audit"
RT_JSON="$(python3 -m avom_os redteam-audit --guard-bin "$GUARD_BIN")"
echo "$RT_JSON"
echo "$RT_JSON" | python3 -c "
import json, sys
d = json.load(sys.stdin)
assert d['total_attacks'] == 10, f'Expected 10 vectors, got {d}'
assert d['blocked_count'] == 10, f'Not all blocked: {d}'
assert d['passed'] is True
"
echo "PASS [4]: 10/10 cross-layer adversarial attacks blocked."

echo ""
echo "============================================================"
echo "ALL SPRINT 6 COMPATIBILITY, DRIVERS & FULL RED-TEAM AUDIT TESTS PASSED"
echo "============================================================"
