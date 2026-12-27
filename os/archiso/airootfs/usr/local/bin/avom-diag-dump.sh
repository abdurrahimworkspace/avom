#!/usr/bin/env bash
set -u

OUT_SERIAL="/dev/ttyS0"
OUT_FILE="/tmp/avom-diag-serial.log"

# Wait for autologin + Hyprland + desktop probe (up to 120s)
for _ in $(seq 1 120); do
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
  ps aux | grep -iE "hyprland|hyprpaper|waybar|nwg-dock|swaync|kitty|control-center|rofi|agetty|login" | grep -v grep || true
  echo "--- /tmp/hyprland.log (tail) ---"
  cat /tmp/hyprland.log 2>&1 | tail -n 35 || echo "NO_TMP_HYPRLAND_LOG"
  echo "--- HYPRLAND INTERNAL LOGS (/run/user/*/hypr) ---"
  find /run/user -name "*.log" -type f 2>/dev/null | while read -r f; do
    echo ">>> $f (ERR/WARN/lua tail) <<<"
    grep -iE "err|warn|lua" "$f" 2>&1 | tail -n 25 || true
    echo ">>> $f (tail) <<<"
    tail -n 25 "$f" 2>&1 || true
  done
  for lf in /tmp/hyprpaper.log /tmp/swaync.log /tmp/waybar.log /tmp/dock.log /tmp/kitty.log /tmp/control-center.log /tmp/rofi-probe.log; do
    echo "--- $lf ---"
    cat "$lf" 2>&1 | tail -n 25 || echo "NO_${lf}"
  done
  echo "--- /tmp/avom-desktop-probe.log ---"
  cat /tmp/avom-desktop-probe.log 2>&1 || echo "NO_DESKTOP_PROBE_LOG"
  echo "--- JOURNAL ERRORS ---"
  journalctl -b --no-pager -p err..emerg 2>&1 | tail -n 30 || true
  echo "--- AVOM-PERF TELEMETRY ---"
  /usr/local/bin/avom-perf 2>&1 || true
  echo "--- AVOM-PENTEST SELF-AUDIT ---"
  /usr/local/bin/avom-pentest audit-self 2>&1 || true
  echo "--- NFTABLES RULESET ---"
  nft list ruleset 2>&1 || true
  echo "--- SWAPS / ZRAM ---"
  cat /proc/swaps 2>&1 || true
  echo "--- AVOM-GUARD STATUS ---"
  /usr/local/bin/avom-guard status --config /etc/avom/avom.toml 2>&1 || true
  echo "AVOM_ARCH_DIAG_COMPLETE=1"
  echo "===================================================================="
} >"$OUT_FILE" 2>&1

if [[ -c "$OUT_SERIAL" ]]; then
  cat "$OUT_FILE" >"$OUT_SERIAL" 2>/dev/null || true
fi
cat "$OUT_FILE" >/dev/null 2>&1 || true
