#!/usr/bin/env bash
set -u

WP="/usr/share/backgrounds/avom/01-astral-horizon.png"
THEME_JSON="$HOME/.config/avom/theme.json"
if [[ -f "$THEME_JSON" ]] && command -v jq >/dev/null 2>&1; then
  CAND="$(jq -r '.wallpaper // empty' "$THEME_JSON" 2>/dev/null || true)"
  if [[ -n "$CAND" && -f "$CAND" ]]; then
    WP="$CAND"
  fi
fi

# hyprpaper 0.8+ (hyprtoolkit) requires GBM DMABUF, which fails wl_surface.attach on VirtualBox vmwgfx/SVGA3D.
# Use pure wl_shm swaybg on vmwgfx while keeping hyprpaper native on bare-metal GPUs and QEMU.
if grep -qs "DRIVER=vmwgfx" /sys/class/drm/card*/device/uevent 2>/dev/null && command -v swaybg >/dev/null 2>&1; then
  exec /usr/bin/swaybg -i "$WP" -m fill
fi

exec /usr/bin/hyprpaper
