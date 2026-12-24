#!/usr/bin/env bash
set -u

LOG="/tmp/avom-desktop-probe.log"
TMP_LOG="/tmp/avom-desktop-probe.log.tmp"

for _ in $(seq 1 15); do
  if pgrep -x waybar >/dev/null 2>&1 \
     && pgrep -x kitty >/dev/null 2>&1 \
     && hyprctl clients 2>/dev/null | grep -qi "kitty"; then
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
  pgrep -a waybar || echo "NO_WAYBAR_PROC"
  pgrep -a kitty || echo "NO_KITTY_PROC"
  pgrep -a mako || echo "NO_MAKO_PROC"

  echo "--- HYPRCTL MONITORS ---"
  hyprctl monitors 2>&1 || true

  echo "--- HYPRCTL CLIENTS ---"
  CLIENTS_OUT="$(hyprctl clients 2>&1 || true)"
  echo "$CLIENTS_OUT"

  echo "--- TEST WOFI LAUNCHER ---"
  WOFI_OK=0
  if command -v wofi >/dev/null 2>&1; then
    wofi --show drun >/tmp/wofi-probe.log 2>&1 &
    WPID=$!
    sleep 2
    if pgrep -x wofi >/dev/null 2>&1; then
      WOFI_OK=1
      echo "WOFI_RUNNING_OK pid=$WPID"
    fi
    hyprctl layers 2>&1 || true
    kill "$WPID" 2>/dev/null || true
    wait "$WPID" 2>/dev/null || true
  fi
  echo "WOFI_OK=$WOFI_OK"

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
  WAYBAR_OK=0
  KITTY_OK=0
  KITTY_WIN_OK=0
  MAKO_OK=0
  GUARD_OK=0
  pgrep -ix hyprland >/dev/null 2>&1 && HYPR_OK=1
  pgrep -x waybar >/dev/null 2>&1 && WAYBAR_OK=1
  pgrep -x kitty >/dev/null 2>&1 && KITTY_OK=1
  printf '%s' "$CLIENTS_OUT" | grep -qi "kitty" && KITTY_WIN_OK=1
  pgrep -x mako >/dev/null 2>&1 && MAKO_OK=1
  printf '%s' "$GUARD_OUT" | grep -qE "landlock_abi\s*:\s*[1-9]" && GUARD_OK=1

  echo "SUMMARY: hypr=$HYPR_OK waybar=$WAYBAR_OK kitty=$KITTY_OK kitty_win=$KITTY_WIN_OK wofi=$WOFI_OK guard=$GUARD_OK mako=$MAKO_OK mcp=$MCP_OK"
  if [[ "$HYPR_OK" -eq 1 && "$WAYBAR_OK" -eq 1 && "$KITTY_OK" -eq 1 && "$KITTY_WIN_OK" -eq 1 && "$WOFI_OK" -eq 1 && "$GUARD_OK" -eq 1 && "$MAKO_OK" -eq 1 && "$MCP_OK" -eq 1 ]]; then
    echo "AVOM_HYPRLAND_DESKTOP_OK=1"
  else
    echo "AVOM_HYPRLAND_DESKTOP_OK=0"
  fi
} >"$TMP_LOG" 2>&1

mv -f "$TMP_LOG" "$LOG"
