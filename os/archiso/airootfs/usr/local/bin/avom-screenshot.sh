#!/usr/bin/env bash
set -euo pipefail

MODE="${1:-region}"
OUT_DIR="${HOME}/Pictures/Screenshots"
mkdir -p "$OUT_DIR"
FILE="${OUT_DIR}/avom-$(date +%Y%m%d-%H%M%S).png"

if [[ "$MODE" == "full" ]]; then
  grim "$FILE"
else
  GEOM="$(slurp)" || exit 0
  [[ -z "$GEOM" ]] && exit 0
  grim -g "$GEOM" "$FILE"
fi

if command -v wl-copy >/dev/null 2>&1; then
  wl-copy < "$FILE" 2>/dev/null || true
fi

if command -v notify-send >/dev/null 2>&1; then
  notify-send "AVOM Screenshot" "Saved & copied: $(basename "$FILE")" >/dev/null 2>&1 || true
fi
