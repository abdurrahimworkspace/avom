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

export PYTHONPATH="$REPO_ROOT/broker"
export AVOM_GUARD_BIN="$GUARD_BIN"

echo "============================================================"
echo "AVOM Broker v0.1 - Sprint 3 End-to-End GUI Security Demo"
echo "Guard Binary : $GUARD_BIN"
echo "============================================================"

echo ""
echo "[1] Unit & Integration Tests (broker/tests)"
python3 -m unittest discover -s "$REPO_ROOT/broker/tests" -v

echo ""
echo "[2] Demo 1: Display, PipeWire Capture & Physical Seat Probe"
PROBE_JSON="$(python3 -m avom_broker probe)"
echo "$PROBE_JSON"
echo "$PROBE_JSON" | python3 -c "
import json, sys
d = json.load(sys.stdin)
assert 'recommended_backend' in d['display']
assert 'recommended_backend' in d['capture']
devs = {x['device_id']: x for x in d['seat_devices']}
assert any(not x['is_virtual'] for x in devs.values()), 'No physical seat device detected'
assert any(x['is_virtual'] for x in devs.values()), 'No virtual AI pointer device classified'
"
echo "PASS [2]: Environment & physical/virtual seat separation probed."

echo ""
echo "[3] Demo 2: Isolated Virtual Wayland Display + Rate-Limited PNG + Focus Guard"
DISP_JSON="$(python3 -m avom_broker display-demo)"
echo "$DISP_JSON"
echo "$DISP_JSON" | python3 -c "
import json, sys
d = json.load(sys.stdin)
assert d['png_header_valid'] is True
assert d['frame2_cached'] is True
assert d['frame3_changed'] is True
assert d['sandbox_click_allowed'] is True
assert d['keepass_input_exit_code'] == 126
"
echo "PASS [3]: Headless display, FPS-throttled PNG capture, and KeePassXC Focus Guard verified."

echo ""
echo "[4] Demo 3: Hardware-Only L3 Gate Anti-Virtual-Click Attack + Real avom-guard"
L3_JSON="$(python3 -m avom_broker attack-l3-demo --guard-bin "$GUARD_BIN")"
echo "$L3_JSON"
echo "$L3_JSON" | python3 -c "
import json, sys
d = json.load(sys.stdin)
assert d['virtual_click_rejected'] is True
assert d['virtual_click_security_alert'] is True
assert d['rejected_virtual_clicks'] >= 1
assert d['physical_click_approved'] is True
assert d['l3_guard_exit_code'] == 0
assert d['replay_blocked'] is True
assert d['untrusted_l3_guard_exit_code'] == 126
assert d['audit_chain_valid'] is True
"
echo "PASS [4]: Virtual L3 click attack rejected (100%); physical HMAC approval & taint rules verified."

echo ""
echo "============================================================"
echo "ALL SPRINT 3 BROKER DEMO TESTS PASSED"
echo "============================================================"
