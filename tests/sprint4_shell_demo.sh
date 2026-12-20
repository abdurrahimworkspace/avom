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

export PYTHONPATH="$REPO_ROOT/shell:$REPO_ROOT/core:$REPO_ROOT/broker"
export AVOM_GUARD_BIN="$GUARD_BIN"

echo "============================================================"
echo "AVOM Shell v0.1 - Sprint 4 Full 4-Pillar Prototype Demo"
echo "Guard Binary : $GUARD_BIN"
echo "============================================================"

echo ""
echo "[1] Unit & Integration Tests (shell/tests)"
python3 -m unittest discover -s "$REPO_ROOT/shell/tests" -v

echo ""
echo "[2] Demo 1: Official Astral Violet Branding & User Custom Theme"
DEFAULT_THEME="$(python3 -m avom_shell theme show)"
echo "$DEFAULT_THEME" | python3 -c "
import json, sys
d = json.load(sys.stdin)
assert d['palette']['name'] == 'astral-violet'
assert d['palette']['accent'] == '#A78BFA'
assert d['logo_arch_valid_xml'] and d['logo_micro_valid_xml']
"
CUSTOM_THEME="$(python3 -m avom_shell theme custom --accent '#10B981' --surface '#08120E')"
echo "$CUSTOM_THEME" | python3 -c "
import json, sys
d = json.load(sys.stdin)
assert d['palette']['custom'] is True and d['palette']['accent'] == '#10B981'
"
echo "PASS [2]: Official Astral Violet default and custom hex colors verified."

echo ""
echo "[3] Demo 2: Adaptive Layout Controller (ai_flow)"
LAYOUT_JSON="$(python3 -m avom_shell layout-demo --mode ai_flow)"
echo "$LAYOUT_JSON" | python3 -c "
import json, sys
d = json.load(sys.stdin)
assert d['mode'] == 'ai_flow'
assert d['has_overlap'] is False
assert d['window_count'] == 3
assert d['svg_bytes'] > 500
"
echo "PASS [3]: Non-overlapping AI Flow desktop layout & SVG render verified."

echo ""
echo "[4] Demo 3: Full 4-Pillar Integration (Shell + Core + Broker + Guard .avomignore)"
PROTO_JSON="$(python3 -m avom_shell prototype-demo --guard-bin "$GUARD_BIN")"
echo "$PROTO_JSON"
echo "$PROTO_JSON" | python3 -c "
import json, sys
d = json.load(sys.stdin)
for k, v in d.items():
    if isinstance(v, bool):
        assert v is True, f'{k} was False'
"
echo "PASS [4]: 4-Pillar AVOM OS Prototype integration & .avomignore verified."

echo ""
echo "============================================================"
echo "ALL SPRINT 4 SHELL & PROTOTYPE DEMO TESTS PASSED"
echo "============================================================"
