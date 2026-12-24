#!/usr/bin/env bash
EXTRA_FLAGS=()
if grep -qs "DRIVER=vmwgfx" /sys/class/drm/card*/device/uevent 2>/dev/null; then
    EXTRA_FLAGS+=(--use-gl=angle --use-angle=swiftshader --disable-gpu-sandbox)
fi
exec /usr/bin/chromium --ozone-platform-hint=auto --no-first-run --disable-default-apps "${EXTRA_FLAGS[@]}" "$@"
