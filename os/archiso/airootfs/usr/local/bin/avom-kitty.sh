#!/usr/bin/env bash
# On vmwgfx/SVGA3D virtualized GPUs (VirtualBox/VMware), Mesa DMABUF import with
# Hyprland/Aquamarine fails wl_surface.attach for GLFW/OpenGL clients like kitty.
# Fall back to software EGL ONLY on vmwgfx while keeping bare-metal GPUs hardware-accelerated
# and disabling vsync-to-monitor wait so typing remains responsive under software EGL.
export COLORTERM="truecolor"
if [[ "${PWD:-/}" == "/" && -n "${HOME:-}" && -d "$HOME" ]]; then
    cd "$HOME" 2>/dev/null || true
fi

EXTRA_OPTS=()
if grep -qs "DRIVER=vmwgfx" /sys/class/drm/card*/device/uevent 2>/dev/null; then
    export LIBGL_ALWAYS_SOFTWARE=1
    EXTRA_OPTS+=(-o sync_to_monitor=no)
fi
exec /usr/bin/kitty "${EXTRA_OPTS[@]}" "$@"
