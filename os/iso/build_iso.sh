#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"

MODE="stage"
OUT_DIR="/tmp/avom-iso-build"
CACHE_DIR="/tmp/avom-iso-cache"
GUARD_BIN=""

while [[ $# -gt 0 ]]; do
  case "$1" in
    --mode)
      MODE="${2:?--mode requires stage, iso, or live-iso}"
      shift 2
      ;;
    --output-dir)
      OUT_DIR="${2:?--output-dir requires path}"
      shift 2
      ;;
    --cache-dir)
      CACHE_DIR="${2:?--cache-dir requires path}"
      shift 2
      ;;
    --guard-bin)
      GUARD_BIN="${2:?--guard-bin requires path}"
      shift 2
      ;;
    -h|--help)
      echo "Usage: $0 [--mode stage|iso|live-iso] [--output-dir DIR] [--cache-dir DIR] [--guard-bin PATH]"
      exit 0
      ;;
    *)
      echo "Unknown argument: $1" >&2
      exit 1
      ;;
  esac
done

if [[ "$MODE" != "stage" && "$MODE" != "iso" && "$MODE" != "live-iso" ]]; then
  echo "ERROR: Invalid --mode '$MODE'. Use 'stage', 'iso', or 'live-iso'." >&2
  exit 1
fi

if [[ -z "$GUARD_BIN" ]]; then
  for cand in \
    "$REPO_ROOT/guard/target/x86_64-unknown-linux-musl/release/avom-guard" \
    "/home/alim/.local/bin/avom-guard"; do
    if [[ -x "$cand" ]]; then
      GUARD_BIN="$cand"
      break
    fi
  done
fi

STAGE_DIR="$OUT_DIR/iso-root"
rm -rf "$STAGE_DIR"
mkdir -p \
  "$STAGE_DIR/EFI/BOOT" \
  "$STAGE_DIR/boot/grub" \
  "$STAGE_DIR/avom/boot" \
  "$STAGE_DIR/avom/bin" \
  "$STAGE_DIR/avom/os/systemd" \
  "$STAGE_DIR/avom/os/kernel" \
  "$STAGE_DIR/avom/os/storage" \
  "$STAGE_DIR/avom/os/compat" \
  "$STAGE_DIR/avom/os/drivers" \
  "$STAGE_DIR/avom/brand/official"

echo "[1/4] Auditing Containerfile, systemd, kernel, and Btrfs layout (fail-closed)..."
PYTHONPATH="$REPO_ROOT/os" python3 -m avom_os audit-all --manifest-out "$STAGE_DIR/avom/build-manifest.json"

echo "[2/4] Staging UEFI bootloader & AVOM OS immutable artifacts..."
cp "$REPO_ROOT/os/iso/grub.cfg" "$STAGE_DIR/EFI/BOOT/grub.cfg"
cp "$REPO_ROOT/os/iso/grub.cfg" "$STAGE_DIR/boot/grub/grub.cfg"
cp "$REPO_ROOT/os/Containerfile" "$STAGE_DIR/avom/os/Containerfile"
cp "$REPO_ROOT/os/systemd/"*.service "$STAGE_DIR/avom/os/systemd/"
cp "$REPO_ROOT/os/kernel/"* "$STAGE_DIR/avom/os/kernel/"
cp "$REPO_ROOT/os/storage/btrfs-layout.toml" "$STAGE_DIR/avom/os/storage/btrfs-layout.toml"
cp "$REPO_ROOT/os/compat/"* "$STAGE_DIR/avom/os/compat/"
cp "$REPO_ROOT/os/drivers/"* "$STAGE_DIR/avom/os/drivers/"
cp "$REPO_ROOT/design/brand/avom-tokens.tokens.json" "$STAGE_DIR/avom/brand/avom-tokens.tokens.json"
cp "$REPO_ROOT/design/brand/official/avom-continuum-architectural-dark.svg" "$STAGE_DIR/avom/brand/official/"
cp "$REPO_ROOT/design/brand/official/avom-continuum-micro-dark.svg" "$STAGE_DIR/avom/brand/official/"

if [[ -n "$GUARD_BIN" && -x "$GUARD_BIN" ]]; then
  cp "$GUARD_BIN" "$STAGE_DIR/avom/bin/avom-guard"
  chmod 0755 "$STAGE_DIR/avom/bin/avom-guard"
fi

write_and_verify_checksums() {
  (
    cd "$STAGE_DIR"
    find . -type f ! -path "./avom/SHA256SUMS" | LC_ALL=C sort | sed 's|^\./||' | xargs sha256sum > avom/SHA256SUMS
    sha256sum -c avom/SHA256SUMS >/dev/null
  )
}

echo "[3/4] Generating & verifying deterministic SHA256SUMS..."
write_and_verify_checksums

if [[ "$MODE" == "stage" ]]; then
  echo "[4/4] Stage complete: $STAGE_DIR (SHA256SUMS verified)."
  exit 0
fi

if [[ "$MODE" == "iso" ]]; then
  echo "[4/4] Building bootable UEFI ISO image..."
  MISSING_TOOLS=()
  for tool in grub-mkrescue xorriso; do
    if ! command -v "$tool" >/dev/null 2>&1; then
      MISSING_TOOLS+=("$tool")
    fi
  done

  if [[ ${#MISSING_TOOLS[@]} -gt 0 ]]; then
    echo "ERROR: Missing ISO packaging tools: ${MISSING_TOOLS[*]}" >&2
    echo "Install on Ubuntu/Debian or use '--mode live-iso' (userspace cache):" >&2
    echo "  sudo apt update && sudo apt install -y xorriso grub-efi-amd64-bin mtools" >&2
    exit 2
  fi

  ISO_FILE="$OUT_DIR/avom-os-fase4a-efi.iso"
  grub-mkrescue -o "$ISO_FILE" "$STAGE_DIR"
  (cd "$OUT_DIR" && sha256sum "$(basename "$ISO_FILE")" > "$(basename "$ISO_FILE").sha256")
  echo "ISO BUILD COMPLETE: $ISO_FILE"
  exit 0
fi

# ---------------------------------------------------------------------------
# --mode live-iso: self-contained userspace UEFI Live ISO (no sudo needed)
# ---------------------------------------------------------------------------
if [[ -z "$GUARD_BIN" || ! -x "$GUARD_BIN" ]]; then
  echo "ERROR: Executable Linux avom-guard binary is required for --mode live-iso." >&2
  exit 2
fi

DEBS_DIR="$CACHE_DIR/debs"
SYSROOT="$CACHE_DIR/sysroot"
mkdir -p "$DEBS_DIR" "$SYSROOT"

KERNEL_PKG="$(apt-cache depends linux-image-generic 2>/dev/null | awk '/Depends: linux-image-[0-9]/{print $2; exit}')"
if [[ -z "$KERNEL_PKG" ]]; then
  KERNEL_PKG="linux-image-generic"
fi

REQUIRED_PKGS=(
  "$KERNEL_PKG"
  "busybox-static"
  "xorriso"
  "libisoburn1t64"
  "libburn4t64"
  "libisofs6t64"
  "mtools"
  "grub-efi-amd64-signed"
  "grub-efi-amd64-bin"
  "grub-common"
  "grub2-common"
  "libefivar1t64"
  "libefiboot1t64"
)

echo "[4/7] Fetching & unpacking userspace Ubuntu packages into $SYSROOT..."
STAMP_FILE="$SYSROOT/.avom-cache-stamp-v2-${KERNEL_PKG}"
if [[ ! -f "$STAMP_FILE" ]]; then
  (
    cd "$DEBS_DIR"
    apt-get download "${REQUIRED_PKGS[@]}" >/dev/null
    for deb in *.deb; do
      dpkg-deb -x "$deb" "$SYSROOT"
    done
  )
  touch "$STAMP_FILE"
fi

export PATH="$SYSROOT/usr/bin:$SYSROOT/bin:$PATH"
export LD_LIBRARY_PATH="$SYSROOT/usr/lib/x86_64-linux-gnu:$SYSROOT/lib/x86_64-linux-gnu:${LD_LIBRARY_PATH:-}"

VMLINUZ_SRC="$(find "$SYSROOT/boot" -maxdepth 1 -type f -name 'vmlinuz-*' | LC_ALL=C sort | tail -n 1)"
BUSYBOX_BIN=""
for cand_bb in "$SYSROOT/usr/bin/busybox" "$SYSROOT/bin/busybox"; do
  if [[ -x "$cand_bb" ]]; then
    BUSYBOX_BIN="$cand_bb"
    break
  fi
done
if [[ -z "$VMLINUZ_SRC" || ! -f "$VMLINUZ_SRC" ]]; then
  echo "ERROR: Could not locate extracted vmlinuz kernel in $SYSROOT/boot" >&2
  exit 2
fi
if [[ -z "$BUSYBOX_BIN" || ! -x "$BUSYBOX_BIN" ]]; then
  echo "ERROR: Could not locate static busybox binary in $SYSROOT" >&2
  exit 2
fi

echo "[5/7] Installing Linux kernel ($(basename "$VMLINUZ_SRC")) & building Live Initramfs..."
cp "$VMLINUZ_SRC" "$STAGE_DIR/avom/boot/vmlinuz"
chmod 0644 "$STAGE_DIR/avom/boot/vmlinuz"

python3 "$REPO_ROOT/os/iso/build_live_initramfs.py" \
  --busybox "$BUSYBOX_BIN" \
  --guard-bin "$GUARD_BIN" \
  --manifest "$STAGE_DIR/avom/build-manifest.json" \
  --output "$STAGE_DIR/avom/boot/initramfs.img"

mkdir -p "$STAGE_DIR/.disk"
printf 'AVOM OS 1.0 Live EFI (Continuum Gate x Astral Violet)\n' > "$STAGE_DIR/.disk/info"

BOOTX64_OUT="$STAGE_DIR/EFI/BOOT/BOOTX64.EFI"
GRUB_MOD_DIR="$SYSROOT/usr/lib/grub/x86_64-efi"
GRUB_BUILT=0

if command -v grub-mkstandalone >/dev/null 2>&1 && [[ -d "$GRUB_MOD_DIR" ]]; then
  EMBED_CFG="$OUT_DIR/grub-embed.cfg"
  cat > "$EMBED_CFG" <<'EOF'
search --no-floppy --file --set=root /avom/boot/vmlinuz
configfile ($root)/boot/grub/grub.cfg
EOF
  if grub-mkstandalone \
    -d "$GRUB_MOD_DIR" \
    -O x86_64-efi \
    -o "$BOOTX64_OUT" \
    --modules="iso9660 part_gpt part_msdos fat normal boot linux configfile search search_fs_file echo test all_video efi_gop efi_uga btrfs gzio" \
    "boot/grub/grub.cfg=$EMBED_CFG" >/dev/null 2>&1; then
    GRUB_BUILT=1
    echo "Built standalone UEFI bootloader via grub-mkstandalone."
  fi
fi

if [[ "$GRUB_BUILT" -eq 0 ]]; then
  SIGNED_GCD="$SYSROOT/usr/lib/grub/x86_64-efi-signed/gcdx64.efi.signed"
  if [[ -f "$SIGNED_GCD" ]]; then
    cp "$SIGNED_GCD" "$BOOTX64_OUT"
    echo "Installed signed UEFI GRUB bootloader (gcdx64.efi.signed)."
  else
    echo "ERROR: Neither grub-mkstandalone nor gcdx64.efi.signed is available." >&2
    exit 2
  fi
fi
chmod 0644 "$BOOTX64_OUT"

echo "[6/7] Building 16 MB FAT16 EFI System Partition image (efiboot.img)..."
EFI_IMG="$STAGE_DIR/EFI/efiboot.img"
truncate -s 16M "$EFI_IMG"
mformat -i "$EFI_IMG" ::
mmd -i "$EFI_IMG" ::/EFI ::/EFI/BOOT
mcopy -i "$EFI_IMG" "$BOOTX64_OUT" ::/EFI/BOOT/BOOTX64.EFI
mcopy -i "$EFI_IMG" "$STAGE_DIR/boot/grub/grub.cfg" ::/EFI/BOOT/grub.cfg

write_and_verify_checksums

echo "[7/7] Packaging UEFI El Torito ISO via xorriso..."
ISO_FILE="$OUT_DIR/avom-os-live-efi.iso"
xorriso -as mkisofs \
  -R -J -joliet-long \
  -V "AVOM_OS_EFI" \
  -e EFI/efiboot.img \
  -no-emul-boot \
  -o "$ISO_FILE" \
  "$STAGE_DIR"

xorriso -indev "$ISO_FILE" -report_el_torito plain 2>&1 | tee "$OUT_DIR/el-torito-report.txt"
grep -qi "EFI" "$OUT_DIR/el-torito-report.txt"

(cd "$OUT_DIR" && sha256sum "$(basename "$ISO_FILE")" > "$(basename "$ISO_FILE").sha256")
echo "LIVE ISO BUILD COMPLETE: $ISO_FILE"
