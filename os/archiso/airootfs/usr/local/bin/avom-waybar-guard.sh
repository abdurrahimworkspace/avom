#!/usr/bin/env bash
set -u
LOCK_FILE="${HOME}/.local/state/avom-guard/ai-paused.lock"
if [[ -f "$LOCK_FILE" ]]; then
  echo "AI PAUSED | KILLSWITCH"
  exit 0
fi

CFG="/etc/avom/avom.toml"
OUT="$(/usr/local/bin/avom-guard status --config "$CFG" 2>/dev/null || true)"
ABI="$(printf '%s\n' "$OUT" | awk -F': ' '/landlock_abi/{print $2; exit}' | tr -d '[:space:]')"
SECCOMP="$(printf '%s\n' "$OUT" | awk -F': ' '/seccomp_bpf/{print $2; exit}' | tr -d '[:space:]')"
POL="$(printf '%s\n' "$OUT" | awk -F': ' '/^  policy/{print $2; exit}')"
LVL="$(printf '%s' "$POL" | sed -n 's/.*max_level=\([A-Z0-9]*\).*/\1/p')"
NET="$(printf '%s' "$POL" | sed -n 's/.*allow_net=\([a-z]*\).*/\1/p')"
LVL="${LVL:-L1}"
ABI="${ABI:-?}"
if [[ "$NET" == "true" ]]; then
  NET_LABEL="NET ON"
else
  NET_LABEL="NET OFF"
fi
if [[ "$SECCOMP" == "OK" ]]; then
  echo "GUARD ${LVL} | ABI ${ABI}+BPF | ${NET_LABEL}"
else
  echo "GUARD ${LVL} | ABI ${ABI} | ${NET_LABEL}"
fi
