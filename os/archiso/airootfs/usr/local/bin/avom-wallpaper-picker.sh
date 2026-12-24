#!/usr/bin/env bash
set -u
WP_DIR="/usr/share/backgrounds/avom"
PICK=$(
  for f in "$WP_DIR"/*.png; do
    [[ -f "$f" ]] || continue
    printf '%s\0icon\x1f%s\n' "$(basename "$f")" "$f"
  done | rofi -dmenu -i -show-icons -p "AVOM Wallpaper"
)
if [[ -n "${PICK:-}" && -f "$WP_DIR/$PICK" ]]; then
  /usr/bin/python3 /usr/local/bin/avom-theme-apply.py --wallpaper "$WP_DIR/$PICK" >/dev/null 2>&1 || true
fi
