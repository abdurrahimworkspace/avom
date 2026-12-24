#!/usr/bin/env bash
set -u

LOG="/tmp/avom-desktop-probe.log"
TMP_LOG="/tmp/avom-desktop-probe.log.tmp"

for _ in $(seq 1 20); do
  CLIENTS_POLL="$(hyprctl clients 2>/dev/null || true)"
  if pgrep -x waybar >/dev/null 2>&1 \
     && pgrep -x nwg-dock-hyprla >/dev/null 2>&1 \
     && pgrep -x swaync >/dev/null 2>&1 \
     && (pgrep -x hyprpaper >/dev/null 2>&1 || pgrep -x swaybg >/dev/null 2>&1) \
     && pgrep -x kitty >/dev/null 2>&1 \
     && printf '%s' "$CLIENTS_POLL" | grep -qi "kitty" \
     && printf '%s' "$CLIENTS_POLL" | grep -qiE "ControlCenter|AVOM Control Center"; then
    break
  fi
  sleep 1
done

{
  echo "=== AVOM HYPRLAND DESKTOP PROBE ==="
  date
  echo "USER=$(id -un) UID=$(id -u) HOSTNAME=$(hostname 2>/dev/null || cat /etc/hostname 2>/dev/null || echo unknown)"
  echo "WAYLAND_DISPLAY=${WAYLAND_DISPLAY:-NONE}"
  echo "HYPRLAND_INSTANCE_SIGNATURE=${HYPRLAND_INSTANCE_SIGNATURE:-NONE}"

  pgrep -iax hyprland || echo "NO_HYPRLAND_PROC"
  pgrep -a hyprpaper || pgrep -a swaybg || echo "NO_WALLPAPER_PROC"
  pgrep -a waybar || echo "NO_WAYBAR_PROC"
  pgrep -a nwg-dock-hypr || echo "NO_DOCK_PROC"
  pgrep -a swaync || echo "NO_SWAYNC_PROC"
  pgrep -a kitty || echo "NO_KITTY_PROC"
  pgrep -af avom-control-center || echo "NO_CONTROL_CENTER_PROC"

  echo "--- HYPRCTL MONITORS ---"
  hyprctl monitors 2>&1 || true

  echo "--- HYPRCTL CLIENTS ---"
  CLIENTS_OUT="$(hyprctl clients 2>&1 || true)"
  echo "$CLIENTS_OUT"

  echo "--- TEST ROFI LAUNCHER ---"
  ROFI_OK=0
  if command -v rofi >/dev/null 2>&1; then
    rofi -show drun >/tmp/rofi-probe.log 2>&1 &
    RPID=$!
    sleep 2
    if pgrep -x rofi >/dev/null 2>&1; then
      ROFI_OK=1
      echo "ROFI_RUNNING_OK pid=$RPID"
    fi
    hyprctl layers 2>&1 || true
    kill "$RPID" 2>/dev/null || true
    wait "$RPID" 2>/dev/null || true
  fi
  echo "ROFI_OK=$ROFI_OK"

  echo "--- CHECK DEFAULT APPS ---"
  APPS_OK=1
  for bin_name in chromium thunar btop fastfetch mousepad galculator imv mpv pavucontrol hyprlock; do
    if command -v "$bin_name" >/dev/null 2>&1; then
      echo "APP_OK=$bin_name"
    else
      echo "APP_MISSING=$bin_name"
      APPS_OK=0
    fi
  done

  echo "--- TEST LIVE THEME ENGINE (--dry-run) ---"
  THEME_OK=0
  if /usr/bin/python3 /usr/local/bin/avom-theme-apply.py --preset champagne-titanium --dry-run >/tmp/avom-theme-probe.json 2>&1; then
    cat /tmp/avom-theme-probe.json
    if grep -q '"ok": true' /tmp/avom-theme-probe.json; then
      THEME_OK=1
    fi
  else
    cat /tmp/avom-theme-probe.json 2>&1 || true
  fi
  echo "THEME_OK=$THEME_OK"

  echo "--- TEST AVOM-MCP CLI ---"
  MCP_OK=0
  if /usr/local/bin/avom-mcp --help >/dev/null 2>&1; then
    MCP_OK=1
  fi
  echo "MCP_OK=$MCP_OK"

  echo "--- AVOM-GUARD IN-DESKTOP CHECK ---"
  mkdir -p /tmp/avom-probe-ws /tmp/avom-probe-state
  /usr/local/bin/avom-guard init --workspace /tmp/avom-probe-ws --state-dir /tmp/avom-probe-state 2>&1 || true
  GUARD_OUT="$(/usr/local/bin/avom-guard status --state-dir /tmp/avom-probe-state --config /etc/avom/avom.toml 2>&1 || true)"
  echo "$GUARD_OUT"

  HYPR_OK=0
  PAPER_OK=0
  WAYBAR_OK=0
  DOCK_OK=0
  SWAYNC_OK=0
  KITTY_OK=0
  KITTY_WIN_OK=0
  CC_WIN_OK=0
  GUARD_OK=0

  pgrep -ix hyprland >/dev/null 2>&1 && HYPR_OK=1
  (pgrep -x hyprpaper >/dev/null 2>&1 || pgrep -x swaybg >/dev/null 2>&1) && PAPER_OK=1
  pgrep -x waybar >/dev/null 2>&1 && WAYBAR_OK=1
  pgrep -f nwg-dock-hyprland >/dev/null 2>&1 && DOCK_OK=1
  pgrep -x swaync >/dev/null 2>&1 && SWAYNC_OK=1
  pgrep -x kitty >/dev/null 2>&1 && KITTY_OK=1
  printf '%s' "$CLIENTS_OUT" | grep -qi "kitty" && KITTY_WIN_OK=1
  printf '%s' "$CLIENTS_OUT" | grep -qiE "ControlCenter|AVOM Control Center" && CC_WIN_OK=1
  printf '%s' "$GUARD_OUT" | grep -qE "landlock_abi\s*:\s*[1-9]" && GUARD_OK=1

  echo "SUMMARY: hypr=$HYPR_OK paper=$PAPER_OK waybar=$WAYBAR_OK dock=$DOCK_OK swaync=$SWAYNC_OK kitty=$KITTY_OK kitty_win=$KITTY_WIN_OK cc_win=$CC_WIN_OK rofi=$ROFI_OK apps=$APPS_OK theme=$THEME_OK guard=$GUARD_OK mcp=$MCP_OK"
  if [[ "$HYPR_OK" -eq 1 && "$PAPER_OK" -eq 1 && "$WAYBAR_OK" -eq 1 && "$DOCK_OK" -eq 1 && "$SWAYNC_OK" -eq 1 && "$KITTY_OK" -eq 1 && "$KITTY_WIN_OK" -eq 1 && "$CC_WIN_OK" -eq 1 && "$ROFI_OK" -eq 1 && "$APPS_OK" -eq 1 && "$THEME_OK" -eq 1 && "$GUARD_OK" -eq 1 && "$MCP_OK" -eq 1 ]]; then
    echo "AVOM_HYPRLAND_DESKTOP_OK=1"
  else
    echo "AVOM_HYPRLAND_DESKTOP_OK=0"
  fi
} >"$TMP_LOG" 2>&1

mv -f "$TMP_LOG" "$LOG"
