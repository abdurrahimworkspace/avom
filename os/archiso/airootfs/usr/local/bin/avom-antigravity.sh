#!/usr/bin/env bash
# AVOM OS launcher wrapper for Google Antigravity App (Wayland + VM-safe)
APP_BIN="/opt/Antigravity/antigravity-app"
if [[ ! -x "$APP_BIN" ]]; then
    if command -v notify-send >/dev/null 2>&1; then
        notify-send -u critical "Google Antigravity" "Binary not found at $APP_BIN" >/dev/null 2>&1 || true
    fi
    echo "ERROR: $APP_BIN not found" >&2
    exit 1
fi

EXTRA_FLAGS=(--password-store=basic)
if [[ -n "${WAYLAND_DISPLAY:-}" ]]; then
    export ELECTRON_OZONE_PLATFORM_HINT="wayland"
    EXTRA_FLAGS+=(
        --ozone-platform=wayland
        --enable-features=UseOzonePlatform,WaylandWindowDecorations
    )
fi

if grep -qEs "DRIVER=(vmwgfx|bochs|virtio)" /sys/class/drm/card*/device/uevent 2>/dev/null; then
    EXTRA_FLAGS+=(
        --use-gl=angle
        --use-angle=swiftshader
        --enable-unsafe-swiftshader
        --disable-gpu-sandbox
    )
fi

exec "$APP_BIN" "${EXTRA_FLAGS[@]}" "$@"
