#!/usr/bin/env bash
set -u

LOG="/tmp/avom-desktop-probe.log"
TMP_LOG="/tmp/avom-desktop-probe.log.tmp"

for _ in $(seq 1 25); do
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

# Give startup focus handoff (2.5s) a moment to complete cleanly
sleep 2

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

  echo "--- CHECK KEYBINDS (hyprctl binds -j) & LUA LOGS ---"
  BINDS_OK=0
  if /usr/bin/python3 - <<'PY'; then
import glob, json, subprocess
from pathlib import Path

out = subprocess.check_output(["hyprctl", "binds", "-j"], text=True, timeout=4)
binds = json.loads(out)
keys = {str(b.get("key", "")).lower() for b in binds}
print(f"REGISTERED_BINDS={len(binds)} SAMPLE_KEYS={sorted(keys)[:20]}")
required = {"a", "return", "q", "f4", "f", "d", "escape", "slash"}
missing = [k for k in required if k not in keys]
lua_errs = []
for lf in glob.glob("/run/user/*/hypr/*/hyprland.log"):
    for line in Path(lf).read_text(encoding="utf-8", errors="ignore").splitlines():
        if "hl.bind: failed" in line or "lua error" in line.lower():
            lua_errs.append(line)
print(f"MISSING_REQUIRED_KEYS={missing} LUA_BIND_ERRORS={len(lua_errs)}")
if lua_errs:
    print("\n".join(lua_errs[:10]))
if len(binds) >= 25 and not missing and not lua_errs:
    raise SystemExit(0)
raise SystemExit(1)
PY
    BINDS_OK=1
  fi
  echo "BINDS_OK=$BINDS_OK"

  echo "--- CHECK CUSTOM AVOM APP ICONS & DESKTOP OVERRIDES ---"
  ICONS_OK=1
  for icon_name in avom-launcher avom-antigravity avom-browser avom-files avom-terminal avom-control-center avom-monitor avom-editor avom-calculator avom-audio avom-wallpapers avom-guard avom-shortcuts; do
    if [[ ! -s "/usr/share/icons/avom/apps/${icon_name}.svg" ]]; then
      echo "ICON_MISSING=${icon_name}.svg"
      ICONS_OK=0
    fi
  done
  if [[ ! -f "/usr/share/applications/org.avom.ControlCenter.desktop" ]] \
     || [[ ! -f "/usr/share/applications/antigravity-app.desktop" ]] \
     || [[ ! -f "${HOME}/.local/share/applications/kitty.desktop" ]]; then
    echo "DESKTOP_OVERRIDE_MISSING=1"
    ICONS_OK=0
  fi
  echo "ICONS_OK=$ICONS_OK"

  echo "--- CHECK SHORTCUTS CHEATSHEET ---"
  SHORTCUTS_OK=0
  SHORT_COUNT="$(/usr/local/bin/avom-shortcuts.sh --list 2>/dev/null | wc -l || echo 0)"
  echo "SHORTCUTS_COUNT=$SHORT_COUNT"
  if [[ "$SHORT_COUNT" -ge 15 ]]; then
    SHORTCUTS_OK=1
  fi
  echo "SHORTCUTS_OK=$SHORTCUTS_OK"

  echo "--- CHECK TERMINAL INTERACTIVITY, BASHRC, SUDO & WINDOW CLOSE ---"
  TERM_OK=0
  BASH_CHECK=0
  if bash -ic 'test "$AVOM_STATE_DIR" = "$HOME/.local/state/avom-guard" && /usr/local/bin/avom-guard status --state-dir "$AVOM_STATE_DIR" --config "$AVOM_CONFIG" >/dev/null' >/tmp/avom-bashrc-probe.log 2>&1; then
    BASH_CHECK=1
  else
    cat /tmp/avom-bashrc-probe.log 2>&1 || true
  fi
  SUDO_CHECK=0
  if sudo -n true >/dev/null 2>&1; then
    SUDO_CHECK=1
  fi
  SPAWN_CLOSE_CHECK=0
  if /usr/bin/python3 - <<'PY'; then
import json, subprocess, time

def get_clients():
    out = subprocess.check_output(["hyprctl", "clients", "-j"], text=True, timeout=4)
    return json.loads(out)

subprocess.run(
    ["hyprctl", "dispatch", 'hl.dsp.exec_cmd("/usr/local/bin/avom-kitty.sh --class avom-probe-term --title ProbeTerm -e sleep 25")'],
    check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
)

appeared = False
for _ in range(16):
    time.sleep(0.5)
    if any(c.get("class") == "avom-probe-term" for c in get_clients()):
        appeared = True
        break

if not appeared:
    print("PROBE_TERM_DID_NOT_APPEAR")
    raise SystemExit(1)

subprocess.run(
    ["hyprctl", "dispatch", 'hl.dsp.focus({ window = "class:avom-probe-term" })'],
    check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
)
time.sleep(0.3)
active = json.loads(subprocess.check_output(["hyprctl", "activewindow", "-j"], text=True, timeout=4))
if active.get("class") != "avom-probe-term":
    print(f"PROBE_TERM_FOCUS_MISMATCH={active.get('class')}")
    raise SystemExit(1)

subprocess.run(
    ["hyprctl", "dispatch", "hl.dsp.window.close()"],
    check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
)

closed = False
for _ in range(12):
    time.sleep(0.5)
    if not any(c.get("class") == "avom-probe-term" for c in get_clients()):
        closed = True
        break

# Restore focus to primary terminal
subprocess.run(
    ["hyprctl", "dispatch", 'hl.dsp.focus({ window = "class:kitty" })'],
    check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
)

print(f"PROBE_TERM_SPAWN_AND_CLOSE_OK={int(appeared and closed)}")
if not closed:
    raise SystemExit(1)
PY
    SPAWN_CLOSE_CHECK=1
  else
    pkill -f "avom-probe-term" 2>/dev/null || true
  fi
  echo "TERM_CHECKS: bashrc=$BASH_CHECK sudo=$SUDO_CHECK spawn_close=$SPAWN_CLOSE_CHECK"
  if [[ "$BASH_CHECK" -eq 1 && "$SUDO_CHECK" -eq 1 && "$SPAWN_CLOSE_CHECK" -eq 1 ]]; then
    TERM_OK=1
  fi
  echo "TERM_OK=$TERM_OK"

  echo "--- CHECK GOOGLE ANTIGRAVITY APP, CLI (agy), & MCP CONFIG ---"
  ANTIGRAVITY_OK=0
  AGY_LDD_OK=0
  if [[ -x "/opt/Antigravity/antigravity-app" ]]; then
    MISSING_LIBS="$(cd /opt/Antigravity && ldd ./antigravity-app 2>&1 | grep -i "not found" || true)"
    if [[ -z "$MISSING_LIBS" ]]; then
      AGY_LDD_OK=1
      echo "AGY_APP_LDD_OK=1"
    else
      echo "AGY_APP_MISSING_LIBS:"
      echo "$MISSING_LIBS"
    fi
  else
    echo "AGY_APP_BIN_MISSING=1"
  fi
  AGY_CLI_OK=0
  AGY_VER_OUT="$(/usr/local/bin/agy --version 2>&1 || true)"
  echo "AGY_CLI_VER=$AGY_VER_OUT"
  if [[ -x "/usr/local/bin/agy" && -n "$AGY_VER_OUT" ]]; then
    AGY_CLI_OK=1
  fi
  AGY_MCP_OK=0
  if grep -q '"avom-guard"' "${HOME}/.gemini/config/mcp_config.json" 2>/dev/null \
     && grep -q '/usr/local/bin/avom-mcp' "${HOME}/.gemini/config/mcp_config.json" 2>/dev/null \
     && [[ ! -d "${HOME}/.gemini/antigravity" ]]; then
    AGY_MCP_OK=1
  fi
  AGY_GUI_OK=0
  if [[ "$AGY_LDD_OK" -eq 1 ]] && /usr/bin/python3 - <<'PY'; then
import json, subprocess, time

def get_clients():
    out = subprocess.check_output(["hyprctl", "clients", "-j"], text=True, timeout=4)
    return json.loads(out)

subprocess.run(
    ["hyprctl", "dispatch", 'hl.dsp.exec_cmd("sh -c \'/usr/local/bin/avom-antigravity.sh >/tmp/avom-antigravity-probe.log 2>&1\'")'],
    check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
)

found = None
for _ in range(44):
    time.sleep(0.5)
    for c in get_clients():
        cls = str(c.get("class") or c.get("initialClass") or "").lower()
        title = str(c.get("title") or c.get("initialTitle") or "").lower()
        if "antigravity" in cls or "antigravity" in title:
            found = c
            break
    if found:
        break

if not found:
    print("AGY_GUI_DID_NOT_APPEAR=1")
    raise SystemExit(1)

print(
    f"AGY_WINDOW_FOUND class={found.get('class')!r} "
    f"initialClass={found.get('initialClass')!r} "
    f"title={found.get('title')!r}"
)
time.sleep(2.0)

addr = found.get("address")
if addr:
    subprocess.run(
        ["hyprctl", "dispatch", f'hl.dsp.focus({{ window = "address:{addr}" }})'],
        check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    time.sleep(0.2)
    subprocess.run(
        ["hyprctl", "dispatch", "hl.dsp.window.close()"],
        check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )

closed = False
for _ in range(12):
    time.sleep(0.5)
    if not any(c.get("address") == addr for c in get_clients()):
        closed = True
        break

if not closed:
    subprocess.run(["pkill", "-f", "/opt/Antigravity/antigravity-app"], check=False)
    time.sleep(0.5)

subprocess.run(
    ["hyprctl", "dispatch", 'hl.dsp.focus({ window = "class:kitty" })'],
    check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
)
print(f"AGY_GUI_LAUNCH_AND_CLOSE_OK=1 closed={int(closed)}")
PY
    AGY_GUI_OK=1
  else
    pkill -f "/opt/Antigravity/antigravity-app" 2>/dev/null || true
    cat /tmp/avom-antigravity-probe.log 2>/dev/null | tail -n 30 || true
  fi
  echo "ANTIGRAVITY_CHECKS: ldd=$AGY_LDD_OK cli=$AGY_CLI_OK mcp=$AGY_MCP_OK gui=$AGY_GUI_OK"
  if [[ "$AGY_LDD_OK" -eq 1 && "$AGY_CLI_OK" -eq 1 && "$AGY_MCP_OK" -eq 1 && "$AGY_GUI_OK" -eq 1 ]]; then
    ANTIGRAVITY_OK=1
  fi
  echo "ANTIGRAVITY_OK=$ANTIGRAVITY_OK"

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

  echo "SUMMARY: hypr=$HYPR_OK paper=$PAPER_OK waybar=$WAYBAR_OK dock=$DOCK_OK swaync=$SWAYNC_OK kitty=$KITTY_OK kitty_win=$KITTY_WIN_OK cc_win=$CC_WIN_OK rofi=$ROFI_OK apps=$APPS_OK theme=$THEME_OK guard=$GUARD_OK mcp=$MCP_OK binds=$BINDS_OK icons=$ICONS_OK shortcuts=$SHORTCUTS_OK term=$TERM_OK antigravity=$ANTIGRAVITY_OK"
  if [[ "$HYPR_OK" -eq 1 && "$PAPER_OK" -eq 1 && "$WAYBAR_OK" -eq 1 && "$DOCK_OK" -eq 1 && "$SWAYNC_OK" -eq 1 && "$KITTY_OK" -eq 1 && "$KITTY_WIN_OK" -eq 1 && "$CC_WIN_OK" -eq 1 && "$ROFI_OK" -eq 1 && "$APPS_OK" -eq 1 && "$THEME_OK" -eq 1 && "$GUARD_OK" -eq 1 && "$MCP_OK" -eq 1 && "$SECCOMP_OK" -eq 1 && "$ZRAM_OK" -eq 1 && "$NFT_OK" -eq 1 && "$EARLYOOM_OK" -eq 1 && "$SYSCTL_OK" -eq 1 && "$PENTEST_OK" -eq 1 && "$DESKTOP_CTL_OK" -eq 1 && "$BINDS_OK" -eq 1 && "$ICONS_OK" -eq 1 && "$SHORTCUTS_OK" -eq 1 && "$TERM_OK" -eq 1 && "$ANTIGRAVITY_OK" -eq 1 ]]; then
    echo "AVOM_HYPRLAND_DESKTOP_OK=1"
  else
    echo "AVOM_HYPRLAND_DESKTOP_OK=0"
  fi
} >"$TMP_LOG" 2>&1

mv -f "$TMP_LOG" "$LOG"
