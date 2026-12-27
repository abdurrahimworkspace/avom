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
  PROBE_BASE="$(mktemp -d /tmp/avom-probe-XXXXXX)"
  mkdir -p "$PROBE_BASE/ws" "$PROBE_BASE/state"
  chmod 700 "$PROBE_BASE/state"
  /usr/local/bin/avom-guard init --workspace "$PROBE_BASE/ws" --state-dir "$PROBE_BASE/state" 2>&1 || true
  GUARD_OUT="$(/usr/local/bin/avom-guard status --state-dir "$PROBE_BASE/state" --config /etc/avom/avom.toml 2>&1 || true)"
  echo "$GUARD_OUT"

  echo "--- SECCOMP, ZRAM, NFTABLES, SYSCTL, PENTEST & DESKTOP-CTL CHECKS ---"
  SECCOMP_OK=0
  if /usr/local/bin/avom-guard run --workspace "$PROBE_BASE/ws" --state-dir "$PROBE_BASE/state" --config /etc/avom/avom.toml --level L0 -- /usr/bin/python3 -c "import ctypes, errno, os; os.setsid()" 2>/dev/null; then
    echo "SECCOMP_SETSID_FAIL=allowed"
  else
    if /usr/local/bin/avom-guard run --workspace "$PROBE_BASE/ws" --state-dir "$PROBE_BASE/state" --config /etc/avom/avom.toml --level L0 -- /usr/bin/python3 -c "
import ctypes, errno, os
try:
    os.setsid()
    raise SystemExit(1)
except PermissionError as e:
    assert e.errno == errno.EPERM
libc = ctypes.CDLL(None, use_errno=True)
assert libc.ptrace(0, 1, 0, 0) == -1 and ctypes.get_errno() == errno.EPERM
print('SECCOMP_PROBES_OK=1')
" 2>&1; then
      SECCOMP_OK=1
    fi
  fi

  ZRAM_OK=0
  grep -q "zram0" /proc/swaps 2>/dev/null && ZRAM_OK=1
  NFT_OK=0
  systemctl is-active --quiet nftables.service && NFT_OK=1
  EARLYOOM_OK=0
  systemctl is-active --quiet earlyoom.service && EARLYOOM_OK=1
  SYSCTL_OK=0
  PTRACE_VAL="$(cat /proc/sys/kernel/yama/ptrace_scope 2>/dev/null || echo 0)"
  BBR_VAL="$(cat /proc/sys/net/ipv4/tcp_congestion_control 2>/dev/null || echo none)"
  SWAP_VAL="$(cat /proc/sys/vm/swappiness 2>/dev/null || echo 0)"
  if [[ "$PTRACE_VAL" == "2" && "$BBR_VAL" == "bbr" && "$SWAP_VAL" == "180" ]]; then
    SYSCTL_OK=1
  fi
  PENTEST_OK=0
  if /usr/local/bin/avom-pentest status >/dev/null 2>&1 && command -v nmap >/dev/null 2>&1; then
    PENTEST_OK=1
  fi
  DESKTOP_CTL_OK=0
  if /usr/local/bin/avom-desktop-ctl status >/dev/null 2>&1 && /usr/local/bin/avom-killswitch.sh status >/dev/null 2>&1; then
    DESKTOP_CTL_OK=1
  fi
  echo "SECURITY_PERF_SUMMARY: seccomp=$SECCOMP_OK zram=$ZRAM_OK nft=$NFT_OK earlyoom=$EARLYOOM_OK sysctl=$SYSCTL_OK pentest=$PENTEST_OK desktop_ctl=$DESKTOP_CTL_OK"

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
  if [[ "$HYPR_OK" -eq 1 && "$PAPER_OK" -eq 1 && "$WAYBAR_OK" -eq 1 && "$DOCK_OK" -eq 1 && "$SWAYNC_OK" -eq 1 && "$KITTY_OK" -eq 1 && "$KITTY_WIN_OK" -eq 1 && "$CC_WIN_OK" -eq 1 && "$ROFI_OK" -eq 1 && "$APPS_OK" -eq 1 && "$THEME_OK" -eq 1 && "$GUARD_OK" -eq 1 && "$MCP_OK" -eq 1 && "$SECCOMP_OK" -eq 1 && "$ZRAM_OK" -eq 1 && "$NFT_OK" -eq 1 && "$EARLYOOM_OK" -eq 1 && "$SYSCTL_OK" -eq 1 && "$PENTEST_OK" -eq 1 && "$DESKTOP_CTL_OK" -eq 1 ]]; then
    echo "AVOM_HYPRLAND_DESKTOP_OK=1"
  else
    echo "AVOM_HYPRLAND_DESKTOP_OK=0"
  fi
} >"$TMP_LOG" 2>&1

mv -f "$TMP_LOG" "$LOG"
