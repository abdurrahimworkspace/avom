#!/usr/bin/env bash
# On vmwgfx/SVGA3D virtualized GPUs (VirtualBox/VMware), Mesa DMABUF import with
# Hyprland/Aquamarine fails wl_surface.attach for GLFW/OpenGL clients like kitty.
# Fall back to software EGL ONLY on vmwgfx while keeping bare-metal GPUs hardware-accelerated
# and keeping Hyprland compositor itself on SVGA3D hardware 3D.
if grep -qs "DRIVER=vmwgfx" /sys/class/drm/card*/device/uevent 2>/dev/null; then
    export LIBGL_ALWAYS_SOFTWARE=1
fi
exec /usr/bin/kitty "$@"
