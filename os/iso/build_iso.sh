#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"

MODE="stage"
OUT_DIR="/tmp/avom-iso-build"
GUARD_BIN=""

while [[ $# -gt 0 ]]; do
  case "$1" in
    --mode)
      MODE="${2:?--mode requires stage or iso}"
      shift 2
      ;;
    --output-dir)
      OUT_DIR="${2:?--output-dir requires path}"
      shift 2
      ;;
    --guard-bin)
      GUARD_BIN="${2:?--guard-bin requires path}"
      shift 2
      ;;
    -h|--help)
      echo "Usage: $0 [--mode stage|iso] [--output-dir DIR] [--guard-bin PATH]"
      exit 0
      ;;
    *)
      echo "Unknown argument: $1" >&2
      exit 1
      ;;
  esac
done

if [[ "$MODE" != "stage" && "$MODE" != "iso" ]]; then
  echo "ERROR: Invalid --mode '$MODE'. Use 'stage' or 'iso'." >&2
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
mkdir -p "$STAGE_DIR/EFI/BOOT" "$STAGE_DIR/boot/grub" "$STAGE_DIR/avom/bin" "$STAGE_DIR/avom/os/systemd" "$STAGE_DIR/avom/os/kernel" "$STAGE_DIR/avom/os/storage" "$STAGE_DIR/avom/os/compat" "$STAGE_DIR/avom/os/drivers" "$STAGE_DIR/avom/brand/official"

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

echo "[3/4] Generating & verifying deterministic SHA256SUMS..."
(
  cd "$STAGE_DIR"
  find . -type f ! -path "./avom/SHA256SUMS" | LC_ALL=C sort | sed 's|^\./||' | xargs sha256sum > avom/SHA256SUMS
  sha256sum -c avom/SHA256SUMS >/dev/null
)

if [[ "$MODE" == "stage" ]]; then
  echo "[4/4] Stage complete: $STAGE_DIR (SHA256SUMS verified)."
  exit 0
fi

echo "[4/4] Building bootable UEFI ISO image..."
MISSING_TOOLS=()
for tool in grub-mkrescue xorriso; do
  if ! command -v "$tool" >/dev/null 2>&1; then
    MISSING_TOOLS+=("$tool")
  fi
done

if [[ ${#MISSING_TOOLS[@]} -gt 0 ]]; then
  echo "ERROR: Missing ISO packaging tools: ${MISSING_TOOLS[*]}" >&2
  echo "Install on Ubuntu/Debian before running --mode iso:" >&2
  echo "  sudo apt update && sudo apt install -y xorriso grub-efi-amd64-bin mtools" >&2
  exit 2
fi

ISO_FILE="$OUT_DIR/avom-os-fase4a-efi.iso"
grub-mkrescue -o "$ISO_FILE" "$STAGE_DIR"
(cd "$OUT_DIR" && sha256sum "$(basename "$ISO_FILE")" > "$(basename "$ISO_FILE").sha256")
echo "ISO BUILD COMPLETE: $ISO_FILE"
