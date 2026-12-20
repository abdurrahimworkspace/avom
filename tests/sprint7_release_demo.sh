#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

export PYTHONPATH="$REPO_ROOT/release:$REPO_ROOT/os"

echo "============================================================"
echo "AVOM OS (Phase 5) - Sprint 7 OTA, Code Signing & Legal Audit"
echo "OpenSSL      : $(openssl version)"
echo "============================================================"

echo ""
echo "[1] Unit & Integration Tests (release/tests)"
python3 -m unittest discover -s "$REPO_ROOT/release/tests" -v

echo ""
echo "[2] Demo 1: OpenSSL Ed25519 Signing, RSA-4096 Secure Boot MOK & Key Hygiene"
SIGN_JSON="$(python3 -m avom_release sign-demo)"
echo "$SIGN_JSON"
echo "$SIGN_JSON" | python3 -c "
import json, sys
d = json.load(sys.stdin)
for k in ('valid_signature_verified', 'tamper_rejected', 'wrong_pubkey_rejected', 'repo_key_hygiene_clean'):
    assert d[k] is True, f'{k} was False'
assert d['mok_rsa_bits'] >= 4096
"
echo "PASS [2]: Ed25519 signing, tamper rejection, RSA-4096 MOK & key hygiene verified."

echo ""
echo "[3] Demo 2: Atomic A/B OTA Upgrade, Anti-Downgrade & Btrfs Auto-Rollback"
OTA_JSON="$(python3 -m avom_release ota-demo)"
echo "$OTA_JSON"
echo "$OTA_JSON" | python3 -c "
import json, sys
d = json.load(sys.stdin)
assert d['upgrade_committed'] is True
assert d['ai_ota_without_l3_blocked'] is True
assert d['downgrade_blocked'] is True
assert d['failed_healthcheck_status'] == 'ROLLED_BACK'
assert d['auto_rollback_bit_exact'] is True
assert d['restored_version'] == '0.2.0'
"
echo "PASS [3]: Signed OTA upgrade, anti-downgrade, AI block & Btrfs auto-rollback verified."

echo ""
echo "[4] Demo 3: Open-Core Apache-2.0 License, Trademark & Release Readiness"
READY_JSON="$(python3 -m avom_release check-readiness)"
echo "$READY_JSON"
echo "$READY_JSON" | python3 -c "
import json, sys
d = json.load(sys.stdin)
assert d['passed'] is True
assert d['license'] == 'Apache-2.0'
assert d['containerfile_license_match'] is True
assert d['key_hygiene']['passed'] is True
"
echo "PASS [4]: Legal, license, trademark, and commercial readiness audit verified."

echo ""
echo "============================================================"
echo "ALL SPRINT 7 RELEASE, SIGNING, OTA & COMMERCIAL READINESS TESTS PASSED"
echo "============================================================"
