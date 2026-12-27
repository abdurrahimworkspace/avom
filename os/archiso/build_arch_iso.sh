#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="/repo"
OUT_DIR="/out"
WORK_DIR="/tmp/archiso-work"
PROFILE_DIR="/tmp/archiso-profile"

if [[ ! -d "$REPO_ROOT/os/archiso" ]]; then
  REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
fi
mkdir -p "$OUT_DIR" /var/cache/pacman/pkg

GUARD_SRC="${AVOM_GUARD_BIN:-$REPO_ROOT/guard/target/x86_64-unknown-linux-musl/release/avom-guard}"
if [[ ! -f "$GUARD_SRC" ]]; then
  echo "ERROR: Linux avom-guard binary not found at $GUARD_SRC" >&2
  exit 1
fi

echo "[1/6] Configuring resilient Arch mirrors, timeout resilience & installing archiso..."
cat > /etc/pacman.d/mirrorlist <<'EOF'
Server = https://geo.mirror.pkgbuild.com/$repo/os/$arch
Server = https://mirror.rackspace.com/archlinux/$repo/os/$arch
Server = https://mirrors.kernel.org/archlinux/$repo/os/$arch
Server = https://mirror.sg.gs/archlinux/$repo/os/$arch
Server = https://fastly.mirror.pkgbuild.com/$repo/os/$arch
EOF

if ! grep -q "^DisableDownloadTimeout" /etc/pacman.conf; then
  sed -i '/^\[options\]/a DisableDownloadTimeout' /etc/pacman.conf
fi
sed -i -E 's/^#?ParallelDownloads.*/ParallelDownloads = 5/' /etc/pacman.conf

pacman -Syu --noconfirm --needed archiso python curl tar

echo "[2/6] Cloning official releng archiso profile..."
rm -rf "$WORK_DIR" "$PROFILE_DIR"
cp -a /usr/share/archiso/configs/releng "$PROFILE_DIR"

if ! grep -q "^DisableDownloadTimeout" "$PROFILE_DIR/pacman.conf"; then
  sed -i '/^\[options\]/a DisableDownloadTimeout' "$PROFILE_DIR/pacman.conf"
fi
if ! grep -q "^CacheDir" "$PROFILE_DIR/pacman.conf"; then
  sed -i '/^\[options\]/a CacheDir = /var/cache/pacman/pkg/' "$PROFILE_DIR/pacman.conf"
fi
sed -i -E 's/^#?ParallelDownloads.*/ParallelDownloads = 5/' "$PROFILE_DIR/pacman.conf"

echo "[3/6] Adding Hyprland desktop shell, theming studio, and default apps to packages.x86_64..."
cat >> "$PROFILE_DIR/packages.x86_64" <<'EOF'
hyprland
hyprpaper
swaybg
hyprlock
hypridle
waybar
swaync
nwg-dock-hyprland
rofi
wofi
kitty
wl-clipboard
grim
slurp
xdg-desktop-portal-hyprland
xdg-desktop-portal-gtk
polkit
python
python-gobject
gtk3
gtk4
libadwaita
gtk-layer-shell
librsvg
papirus-icon-theme
adwaita-icon-theme
inter-font
ttf-jetbrains-mono
ttf-nerd-fonts-symbols
ttf-nerd-fonts-symbols-mono
ttf-dejavu
noto-fonts
noto-fonts-emoji
chromium
thunar
thunar-archive-plugin
file-roller
mousepad
galculator
imv
mpv
pavucontrol
btop
fastfetch
bash-completion
desktop-file-utils
libxss
libxtst
libsecret
gnome-keyring
xdg-utils
nss
zram-generator
earlyoom
nftables
scx-scheds
wtype
ydotool
nmap
tcpdump
openbsd-netcat
socat
whois
bind
mtr
strace
ltrace
lynis
libnotify
networkmanager
network-manager-applet
blueman
pipewire
pipewire-pulse
wireplumber
playerctl
brightnessctl
mesa
libglvnd
egl-wayland
dbus
pciutils
jq
psmisc
EOF

echo "[4/6] Overlaying AVOM GUI, brand icons, Python components, & hardened avom-guard..."
cp -a "$REPO_ROOT/os/archiso/airootfs/." "$PROFILE_DIR/airootfs/"
install -Dm0755 "$GUARD_SRC" "$PROFILE_DIR/airootfs/usr/local/bin/avom-guard"
chmod 0755 "$PROFILE_DIR/airootfs/usr/local/bin/avom-welcome-shell.sh"
chmod 0755 "$PROFILE_DIR/airootfs/usr/local/bin/avom-kitty.sh"
chmod 0755 "$PROFILE_DIR/airootfs/usr/local/bin/avom-browser.sh"
chmod 0755 "$PROFILE_DIR/airootfs/usr/local/bin/avom-wallpaper-daemon.sh"
chmod 0755 "$PROFILE_DIR/airootfs/usr/local/bin/avom-waybar-guard.sh"
chmod 0755 "$PROFILE_DIR/airootfs/usr/local/bin/avom-mcp"
chmod 0755 "$PROFILE_DIR/airootfs/usr/local/bin/avom-theme-apply.py"
chmod 0755 "$PROFILE_DIR/airootfs/usr/local/bin/avom-control-center"
chmod 0755 "$PROFILE_DIR/airootfs/usr/local/bin/avom-wallpaper-picker.sh"
chmod 0755 "$PROFILE_DIR/airootfs/usr/local/bin/avom-power-menu.sh"
chmod 0755 "$PROFILE_DIR/airootfs/usr/local/bin/avom-launcher.sh"
chmod 0755 "$PROFILE_DIR/airootfs/usr/local/bin/avom-desktop-probe.sh"
chmod 0755 "$PROFILE_DIR/airootfs/usr/local/bin/avom-diag-dump.sh"
chmod 0755 "$PROFILE_DIR/airootfs/usr/local/bin/avom-perf"
chmod 0755 "$PROFILE_DIR/airootfs/usr/local/bin/avom-pentest"
chmod 0755 "$PROFILE_DIR/airootfs/usr/local/bin/avom-killswitch.sh"
chmod 0755 "$PROFILE_DIR/airootfs/usr/local/bin/avom-desktop-ctl"
chmod 0755 "$PROFILE_DIR/airootfs/usr/local/bin/avom-shortcuts.sh"
chmod 0755 "$PROFILE_DIR/airootfs/usr/local/bin/avom-screenshot.sh"
chmod 0755 "$PROFILE_DIR/airootfs/usr/local/bin/avom-antigravity.sh"
chmod 0750 "$PROFILE_DIR/airootfs/etc/sudoers.d"
chmod 0440 "$PROFILE_DIR/airootfs/etc/sudoers.d/10-avom-live"

echo "[4b/6] Installing cached Google Antigravity App (v2.43.1) & Antigravity CLI (agy)..."
AGY_CACHE_DIR="${AVOM_AGY_CACHE_DIR:-/var/cache/antigravity}"
mkdir -p "$AGY_CACHE_DIR" /tmp/ag-app-extract /tmp/ag-cli-extract
rm -rf /tmp/ag-app-extract/* /tmp/ag-cli-extract/*

APP_URL="https://storage.googleapis.com/antigravity-public/antigravity-hub/2.43.1-4643048328658944/linux-x64/Antigravity.tar.gz"
APP_TGZ="$AGY_CACHE_DIR/Antigravity-2.43.1-linux-x64.tar.gz"
if [[ ! -s "$APP_TGZ" ]]; then
  curl -fsSL -4 --http1.1 --retry 4 --retry-delay 2 --retry-connrefused -o "${APP_TGZ}.tmp" "$APP_URL"
  mv -f "${APP_TGZ}.tmp" "$APP_TGZ"
fi
tar -xzf "$APP_TGZ" -C /tmp/ag-app-extract
APP_BIN_FOUND="$(find /tmp/ag-app-extract -maxdepth 3 -type f -name antigravity-app | head -n 1)"
if [[ -z "$APP_BIN_FOUND" ]]; then
  echo "ERROR: antigravity-app binary missing after extraction" >&2
  exit 1
fi
APP_SRC_DIR="$(dirname "$APP_BIN_FOUND")"
rm -rf "$PROFILE_DIR/airootfs/opt/Antigravity"
mkdir -p "$PROFILE_DIR/airootfs/opt/Antigravity"
cp -a "$APP_SRC_DIR/." "$PROFILE_DIR/airootfs/opt/Antigravity/"
chmod 0755 "$PROFILE_DIR/airootfs/opt/Antigravity/antigravity-app"
if [[ -f "$PROFILE_DIR/airootfs/opt/Antigravity/chrome-sandbox" ]]; then
  chmod 0755 "$PROFILE_DIR/airootfs/opt/Antigravity/chrome-sandbox"
fi
ln -sf /usr/local/bin/avom-antigravity.sh "$PROFILE_DIR/airootfs/usr/local/bin/antigravity-app"

CLI_MANIFEST="$(curl -fsSL -4 --http1.1 --retry 3 "https://antigravity-cli-auto-updater-974169037036.us-central1.run.app/manifests/linux_amd64.json" || true)"
if [[ -n "$CLI_MANIFEST" ]]; then
  read -r CLI_VER CLI_URL CLI_SHA < <(python3 -c 'import json,sys; d=json.loads(sys.argv[1]); print(d["version"], d["url"], d["sha512"])' "$CLI_MANIFEST")
else
  CLI_VER="1.6.4"
  CLI_URL="https://storage.googleapis.com/antigravity-public/antigravity-cli/1.6.4-4620199824064512/linux-x64/cli_linux_x64.tar.gz"
  CLI_SHA="ec5844c3130cd78b9ccdb10ec9bf6f6ec960933b4cc3efe7c23c6a80b4635591d2a4b3cc9d8e25c5afe0b60adddca3452cbea67112bade42f09240ad5e1d3272"
fi
CLI_TGZ="$AGY_CACHE_DIR/cli_linux_x64-${CLI_VER}.tar.gz"
if [[ ! -s "$CLI_TGZ" ]]; then
  curl -fsSL -4 --http1.1 --retry 4 --retry-delay 2 --retry-connrefused -o "${CLI_TGZ}.tmp" "$CLI_URL"
  mv -f "${CLI_TGZ}.tmp" "$CLI_TGZ"
fi
ACTUAL_CLI_SHA="$(sha512sum "$CLI_TGZ" | awk '{print $1}')"
if [[ "$ACTUAL_CLI_SHA" != "$CLI_SHA" ]]; then
  echo "ERROR: SHA-512 mismatch for Antigravity CLI ${CLI_VER}: got $ACTUAL_CLI_SHA expected $CLI_SHA" >&2
  exit 1
fi
tar -xzf "$CLI_TGZ" -C /tmp/ag-cli-extract
rm -rf "$PROFILE_DIR/airootfs/opt/antigravity-cli"
mkdir -p "$PROFILE_DIR/airootfs/opt/antigravity-cli"
cp -a /tmp/ag-cli-extract/. "$PROFILE_DIR/airootfs/opt/antigravity-cli/"
CLI_BIN_FOUND="$(find "$PROFILE_DIR/airootfs/opt/antigravity-cli" -maxdepth 3 -type f \( -name agy -o -name antigravity \) | head -n 1)"
if [[ -z "$CLI_BIN_FOUND" ]]; then
  echo "ERROR: agy/antigravity CLI binary missing after extraction" >&2
  exit 1
fi
chmod 0755 "$CLI_BIN_FOUND"
CLI_TARGET_REL="/opt/antigravity-cli/${CLI_BIN_FOUND#$PROFILE_DIR/airootfs/opt/antigravity-cli/}"
ln -sf "$CLI_TARGET_REL" "$PROFILE_DIR/airootfs/usr/local/bin/agy"
ln -sf "$CLI_TARGET_REL" "$PROFILE_DIR/airootfs/usr/local/bin/antigravity"
echo "Installed Antigravity App (2.43.1) + agy CLI (${CLI_VER}) -> $CLI_TARGET_REL"

# Install canonical AVOM kernel performance, ZRAM, I/O scheduler, firewall, and AI slice configs
install -Dm0644 "$REPO_ROOT/os/kernel/99-avom-performance.conf" "$PROFILE_DIR/airootfs/etc/sysctl.d/99-avom-performance.conf"
install -Dm0644 "$REPO_ROOT/os/kernel/zram-generator.conf" "$PROFILE_DIR/airootfs/etc/systemd/zram-generator.conf"
install -Dm0644 "$REPO_ROOT/os/kernel/60-avom-io-scheduler.rules" "$PROFILE_DIR/airootfs/etc/udev/rules.d/60-avom-io-scheduler.rules"
install -Dm0644 "$REPO_ROOT/os/compat/app-profiles.toml" "$PROFILE_DIR/airootfs/usr/share/avom/compat/app-profiles.toml"

# Install official AVOM Continuum Gate SVG logos and design tokens
mkdir -p "$PROFILE_DIR/airootfs/usr/share/icons/avom" "$PROFILE_DIR/airootfs/opt/avom/design/brand"
cp -a "$REPO_ROOT/design/brand/official/"*.svg "$PROFILE_DIR/airootfs/usr/share/icons/avom/"
install -Dm0644 "$REPO_ROOT/design/brand/avom-tokens.tokens.json" "$PROFILE_DIR/airootfs/opt/avom/design/brand/avom-tokens.tokens.json"

# Install AVOM Python runtime components (MCP proxy, Core, Broker, Shell) into /opt/avom
mkdir -p "$PROFILE_DIR/airootfs/opt/avom/proxy"
install -Dm0644 "$REPO_ROOT/proxy/avom_mcp.py" "$PROFILE_DIR/airootfs/opt/avom/proxy/avom_mcp.py"
for comp_dir in "core/avom_core" "broker/avom_broker" "shell/avom_shell"; do
  if [[ -d "$REPO_ROOT/$comp_dir" ]]; then
    mkdir -p "$PROFILE_DIR/airootfs/opt/avom/$comp_dir"
    cp -a "$REPO_ROOT/$comp_dir/." "$PROFILE_DIR/airootfs/opt/avom/$comp_dir/"
  fi
done
find "$PROFILE_DIR/airootfs/opt/avom" -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
find "$PROFILE_DIR/airootfs/opt/avom" -type f -name "*.pyc" -delete 2>/dev/null || true

# Enable avom-diag.service, NetworkManager, nftables firewall, earlyoom, and mask sshd in multi-user.target
mkdir -p "$PROFILE_DIR/airootfs/etc/systemd/system/multi-user.target.wants"
ln -sf /etc/systemd/system/avom-diag.service \
  "$PROFILE_DIR/airootfs/etc/systemd/system/multi-user.target.wants/avom-diag.service"
ln -sf /usr/lib/systemd/system/NetworkManager.service \
  "$PROFILE_DIR/airootfs/etc/systemd/system/multi-user.target.wants/NetworkManager.service"
ln -sf /usr/lib/systemd/system/nftables.service \
  "$PROFILE_DIR/airootfs/etc/systemd/system/multi-user.target.wants/nftables.service"
ln -sf /usr/lib/systemd/system/earlyoom.service \
  "$PROFILE_DIR/airootfs/etc/systemd/system/multi-user.target.wants/earlyoom.service"
ln -sf /dev/null "$PROFILE_DIR/airootfs/etc/systemd/system/sshd.service"

# Populate /home/avom from /etc/skel inside airootfs
mkdir -p "$PROFILE_DIR/airootfs/home/avom"
cp -a "$PROFILE_DIR/airootfs/etc/skel/." "$PROFILE_DIR/airootfs/home/avom/"

# Update profiledef.sh name, label, zstd SquashFS compression, and explicit 1000:1000 permissions for /home/avom
python3 - <<'PYEOF'
from pathlib import Path

prof_path = Path("/tmp/archiso-profile/profiledef.sh")
prof_lines = prof_path.read_text(encoding="utf-8").splitlines()
new_prof = []
perm_lines = [
    '  ["/usr/local/bin/avom-guard"]="0:0:0755"',
    '  ["/usr/local/bin/avom-welcome-shell.sh"]="0:0:0755"',
    '  ["/usr/local/bin/avom-kitty.sh"]="0:0:0755"',
    '  ["/usr/local/bin/avom-browser.sh"]="0:0:0755"',
    '  ["/usr/local/bin/avom-wallpaper-daemon.sh"]="0:0:0755"',
    '  ["/usr/local/bin/avom-waybar-guard.sh"]="0:0:0755"',
    '  ["/usr/local/bin/avom-mcp"]="0:0:0755"',
    '  ["/usr/local/bin/avom-theme-apply.py"]="0:0:0755"',
    '  ["/usr/local/bin/avom-control-center"]="0:0:0755"',
    '  ["/usr/local/bin/avom-wallpaper-picker.sh"]="0:0:0755"',
    '  ["/usr/local/bin/avom-power-menu.sh"]="0:0:0755"',
    '  ["/usr/local/bin/avom-launcher.sh"]="0:0:0755"',
    '  ["/usr/local/bin/avom-desktop-probe.sh"]="0:0:0755"',
    '  ["/usr/local/bin/avom-diag-dump.sh"]="0:0:0755"',
    '  ["/usr/local/bin/avom-perf"]="0:0:0755"',
    '  ["/usr/local/bin/avom-pentest"]="0:0:0755"',
    '  ["/usr/local/bin/avom-killswitch.sh"]="0:0:0755"',
    '  ["/usr/local/bin/avom-desktop-ctl"]="0:0:0755"',
    '  ["/usr/local/bin/avom-shortcuts.sh"]="0:0:0755"',
    '  ["/usr/local/bin/avom-screenshot.sh"]="0:0:0755"',
    '  ["/usr/local/bin/avom-antigravity.sh"]="0:0:0755"',
    '  ["/etc/sudoers.d"]="0:0:0750"',
    '  ["/etc/sudoers.d/10-avom-live"]="0:0:0440"',
    '  ["/etc/avom/avom.toml"]="0:0:0644"',
    '  ["/etc/avom/pentest-scope.toml"]="0:0:0644"',
    '  ["/etc/nftables.conf"]="0:0:0644"',
    '  ["/etc/systemd/system/nftables.service.d/remain.conf"]="0:0:0644"',
    '  ["/etc/systemd/resolved.conf.d/99-avom-no-llmnr.conf"]="0:0:0644"',
    '  ["/etc/sysctl.d/99-avom-performance.conf"]="0:0:0644"',
    '  ["/etc/systemd/zram-generator.conf"]="0:0:0644"',
    '  ["/etc/udev/rules.d/60-avom-io-scheduler.rules"]="0:0:0644"',
    '  ["/etc/default/earlyoom"]="0:0:0644"',
    '  ["/etc/systemd/journald.conf.d/99-avom-journal.conf"]="0:0:0644"',
    '  ["/etc/systemd/system/avom-ai.slice"]="0:0:0644"',
    '  ["/home/avom"]="1000:1000:0750"',
]
home_root = Path("/tmp/archiso-profile/airootfs/home/avom")
for p in sorted(home_root.rglob("*")):
    rel = "/" + p.relative_to(Path("/tmp/archiso-profile/airootfs")).as_posix()
    mode = "0755" if p.is_dir() else "0644"
    perm_lines.append(f'  ["{rel}"]="1000:1000:{mode}"')

import os, stat
airootfs_root = Path("/tmp/archiso-profile/airootfs")
for opt_dir in ("opt/Antigravity", "opt/antigravity-cli"):
    opt_root = airootfs_root / opt_dir
    if opt_root.is_dir():
        for p in sorted(opt_root.rglob("*")):
            if p.is_file() and not p.is_symlink() and (p.stat().st_mode & stat.S_IXUSR):
                rel = "/" + p.relative_to(airootfs_root).as_posix()
                perm_lines.append(f'  ["{rel}"]="0:0:0755"')

in_img_opts = False
for line in prof_lines:
    if in_img_opts:
        if line.strip().endswith(")"):
            in_img_opts = False
        continue
    if line.startswith("iso_name="):
        new_prof.append('iso_name="avom-arch-hyprland"')
    elif line.startswith("iso_label="):
        new_prof.append('iso_label="AVOM_ARCH_LIVE"')
    elif line.startswith("airootfs_image_tool_options="):
        new_prof.append("airootfs_image_tool_options=('-comp' 'zstd' '-Xcompression-level' '3' '-b' '1M')")
        if not line.strip().endswith(")"):
            in_img_opts = True
    elif line.startswith("file_permissions=("):
        new_prof.append(line)
        new_prof.extend(perm_lines)
    else:
        new_prof.append(line)
prof_path.write_text("\n".join(new_prof) + "\n", encoding="utf-8")
PYEOF

# Ensure kernel command line enables Landlock + dual console (tty0 + ttyS0)
for cfg in "$PROFILE_DIR"/efiboot/loader/entries/*.conf "$PROFILE_DIR"/syslinux/*.cfg "$PROFILE_DIR"/grub/*.cfg; do
  [[ -f "$cfg" ]] || continue
  sed -i -E 's/(options .*|APPEND .*|[[:space:]]+linux[[:space:]]+.*vmlinuz.*)/\1 lsm=landlock,lockdown,yama,integrity,apparmor cow_spacesize=1G console=tty0 console=ttyS0,115200n8/' "$cfg" || true
done
if [[ -f "$PROFILE_DIR/efiboot/loader/loader.conf" ]]; then
  sed -i -E 's/^timeout .*/timeout 3/' "$PROFILE_DIR/efiboot/loader/loader.conf" || true
fi

echo "[5/6] Building Arch Linux ISO via mkarchiso..."
mkarchiso -v -w "$WORK_DIR" -o "$OUT_DIR" "$PROFILE_DIR"

echo "[6/6] Finalizing canonical ISO artifact path..."
BUILT_ISO="$(ls -t "$OUT_DIR"/avom-arch-hyprland-*.iso | head -n 1)"
mv -f "$BUILT_ISO" "$OUT_DIR/avom-arch-hyprland-x86_64.iso"
(cd "$OUT_DIR" && sha256sum avom-arch-hyprland-x86_64.iso > avom-arch-hyprland-x86_64.iso.sha256)
ls -lh "$OUT_DIR/avom-arch-hyprland-x86_64.iso"
echo "ARCHISO_BUILD_SUCCESS=1"
