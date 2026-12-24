#!/usr/bin/env bash
set -u

OUT_SERIAL="/dev/ttyS0"
OUT_FILE="/tmp/avom-diag-serial.log"

# Wait for autologin + Hyprland + desktop probe (up to 75s)
for _ in $(seq 1 75); do
  if grep -q "AVOM_HYPRLAND_DESKTOP_OK=" /tmp/avom-desktop-probe.log 2>/dev/null; then
    sleep 1
    break
  fi
  sleep 1
done

{
  echo ""
  echo "==================== AVOM ARCH LIVE DIAGNOSTICS ===================="
  echo "UNAME    : $(uname -a)"
  echo "LSM      : $(cat /sys/kernel/security/lsm 2>/dev/null || echo unavailable)"
  echo "--- LSPCI VGA/3D ---"
  lspci -nnk 2>&1 | grep -A 3 -iE "vga|display|3d|virtio|vmware|svga" || lspci -nnk 2>&1
  echo "--- /dev/dri ---"
  ls -la /dev/dri 2>&1 || true
  echo "--- LOGINCTL ---"
  loginctl list-sessions --no-legend 2>&1 || true
  echo "--- PROCESSES ---"
  ps aux | grep -iE "hyprland|waybar|kitty|wofi|agetty|login" | grep -v grep || true
  echo "--- /tmp/hyprland.log ---"
  cat /tmp/hyprland.log 2>&1 | tail -n 100 || echo "NO_TMP_HYPRLAND_LOG"
  echo "--- HYPRLAND INTERNAL LOGS (/run/user/*/hypr) ---"
  find /run/user -name "*.log" -type f 2>/dev/null | while read -r f; do
    echo ">>> $f (ERR/WARN/lua) <<<"
    grep -iE "err|warn|lua" "$f" 2>&1 | tail -n 60 || true
    echo ">>> $f (tail) <<<"
    tail -n 80 "$f" 2>&1 || true
  done
  echo "--- /tmp/waybar.log ---"
  cat /tmp/waybar.log 2>&1 | tail -n 40 || echo "NO_WAYBAR_LOG"
  echo "--- /tmp/mako.log ---"
  cat /tmp/mako.log 2>&1 | tail -n 40 || echo "NO_MAKO_LOG"
  echo "--- /tmp/kitty.log ---"
  cat /tmp/kitty.log 2>&1 | tail -n 40 || echo "NO_KITTY_LOG"
  echo "--- /tmp/wofi-probe.log ---"
  cat /tmp/wofi-probe.log 2>&1 | tail -n 40 || echo "NO_WOFI_PROBE_LOG"
  echo "--- /tmp/avom-desktop-probe.log ---"
  cat /tmp/avom-desktop-probe.log 2>&1 || echo "NO_DESKTOP_PROBE_LOG"
  echo "--- JOURNAL ERRORS ---"
  journalctl -b --no-pager -p err..emerg 2>&1 | tail -n 40 || true
  echo "--- AVOM-GUARD STATUS ---"
  /usr/local/bin/avom-guard status --config /etc/avom/avom.toml 2>&1 || true
  echo "AVOM_ARCH_DIAG_COMPLETE=1"
  echo "===================================================================="
} >"$OUT_FILE" 2>&1

if [[ -c "$OUT_SERIAL" ]]; then
  cat "$OUT_FILE" >"$OUT_SERIAL" 2>/dev/null || true
fi
cat "$OUT_FILE" >/dev/null 2>&1 || true
