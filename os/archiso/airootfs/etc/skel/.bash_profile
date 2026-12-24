# AVOM OS Arch Live auto-start Hyprland on tty1
[ -f ~/.bashrc ] && . ~/.bashrc

if [ -z "${DISPLAY:-}" ] && [ -z "${WAYLAND_DISPLAY:-}" ] && [ "$(tty 2>/dev/null || true)" = "/dev/tty1" ]; then
    export XDG_CURRENT_DESKTOP="Hyprland"
    export XDG_SESSION_TYPE="wayland"
    export XDG_SESSION_DESKTOP="Hyprland"
    export QT_QPA_PLATFORM="wayland"
    export MOZ_ENABLE_WAYLAND=1
    if grep -qs "DRIVER=vmwgfx" /sys/class/drm/card*/device/uevent 2>/dev/null; then
        export GSK_RENDERER="cairo"
    fi
    if [ -z "${XDG_RUNTIME_DIR:-}" ]; then
        export XDG_RUNTIME_DIR="/run/user/$(id -u)"
    fi
    if command -v start-hyprland >/dev/null 2>&1; then
        exec start-hyprland >/tmp/hyprland.log 2>&1
    else
        exec Hyprland >/tmp/hyprland.log 2>&1
    fi
fi
