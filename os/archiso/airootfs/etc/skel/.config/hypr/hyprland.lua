-- AVOM OS GUI v1.0 — Native Hyprland 0.57+ Lua Configuration
-- CachyOS + Hyprland inspired layout with Astral Violet (#A78BFA) on Obsidian (#0A0B12)

local is_vm = false
local uf = io.open("/sys/class/drm/card0/device/uevent", "r")
if uf then
    local content = uf:read("*a") or ""
    uf:close()
    if content:match("DRIVER=vmwgfx") or content:match("DRIVER=bochs") or content:match("DRIVER=virtio") then
        is_vm = true
    end
end

hl.monitor({
    output   = "",
    mode     = "preferred",
    position = "auto",
    scale    = 1,
})

local mainMod      = "SUPER"
local terminal     = "/usr/local/bin/avom-kitty.sh"
local browser      = "/usr/local/bin/avom-browser.sh"
local launcher     = "rofi -show drun"
local controlApp   = "/usr/local/bin/avom-control-center"
local wpPicker     = "/usr/local/bin/avom-wallpaper-picker.sh"
local powerMenu    = "/usr/local/bin/avom-power-menu.sh"

hl.env("XCURSOR_SIZE", "24")
hl.env("HYPRCURSOR_SIZE", "24")
hl.env("WLR_NO_HARDWARE_CURSORS", "1")
hl.env("GTK_THEME", "Adwaita:dark")
hl.env("XDG_CURRENT_DESKTOP", "Hyprland")
hl.env("XDG_SESSION_TYPE", "wayland")
hl.env("XDG_SESSION_DESKTOP", "Hyprland")

hl.config({
    general = {
        gaps_in     = 8,
        gaps_out    = 12,
        border_size = 2,
        col = {
            active_border   = "rgba(A78BFAee)",
            inactive_border = "rgba(242830aa)",
        },
        resize_on_border = true,
        allow_tearing    = false,
        layout           = "dwindle",
    },

    decoration = {
        rounding         = 12,
        rounding_power   = 2,
        active_opacity   = 1.0,
        inactive_opacity = 0.96,
        shadow = {
            enabled = not is_vm,
            range   = 12,
            render_power = 3,
        },
        blur = {
            enabled = not is_vm,
            size    = 5,
            passes  = 2,
        },
    },

    animations = {
        enabled = not is_vm,
    },

    dwindle = {
        preserve_split = true,
    },

    misc = {
        background_color                = "rgb(0A0B12)",
        force_default_wallpaper         = 0,
        disable_hyprland_logo           = true,
        disable_splash_rendering        = true,
        disable_watchdog_warning        = true,
        disable_hyprland_guiutils_check = true,
    },

    cursor = {
        no_hardware_cursors = 1,
    },

    ecosystem = {
        no_update_news  = true,
        no_donation_nag = true,
    },

    input = {
        kb_layout    = "us",
        follow_mouse = 1,
    },
})

hl.on("hyprland.start", function ()
    hl.exec_cmd("sh -c '/usr/local/bin/avom-wallpaper-daemon.sh >/tmp/hyprpaper.log 2>&1'")
    hl.exec_cmd("sh -c 'swaync >/tmp/swaync.log 2>&1'")
    hl.exec_cmd("sh -c 'waybar >/tmp/waybar.log 2>&1'")
    hl.exec_cmd("sh -c 'sleep 1 && nwg-dock-hyprland -x -p bottom -mb 8 -i 32 -lp start -c /usr/local/bin/avom-launcher.sh -ico /usr/share/icons/avom/avom-continuum-micro-dark.svg -s style.css >/tmp/dock.log 2>&1'")
    hl.exec_cmd("sh -c '/usr/local/bin/avom-kitty.sh --title \"AVOM Guard Terminal\" -e /usr/local/bin/avom-welcome-shell.sh >/tmp/kitty.log 2>&1'")
    hl.exec_cmd("sh -c 'sleep 1 && /usr/local/bin/avom-control-center >/tmp/control-center.log 2>&1'")
    hl.exec_cmd("/usr/local/bin/avom-desktop-probe.sh")
end)

hl.bind(mainMod .. " + Return", hl.dsp.exec_cmd(terminal))
hl.bind(mainMod .. " + D",      hl.dsp.exec_cmd(launcher))
hl.bind(mainMod .. " + B",      hl.dsp.exec_cmd(browser))
hl.bind(mainMod .. " + E",      hl.dsp.exec_cmd("thunar"))
hl.bind(mainMod .. " + S",      hl.dsp.exec_cmd(controlApp))
hl.bind(mainMod .. " + W",      hl.dsp.exec_cmd(wpPicker))
hl.bind(mainMod .. " + N",      hl.dsp.exec_cmd("swaync-client -t -sw"))
hl.bind(mainMod .. " + L",      hl.dsp.exec_cmd("hyprlock"))
hl.bind(mainMod .. " + X",      hl.dsp.exec_cmd(powerMenu))
hl.bind(mainMod .. " + ESCAPE", hl.dsp.exec_cmd("/usr/local/bin/avom-killswitch.sh toggle"))
hl.bind(mainMod .. " + Q",      hl.dsp.window.close())
hl.bind(mainMod .. " + V",      hl.dsp.window.float({ action = "toggle" }))
hl.bind(mainMod .. " + M",      hl.dsp.exec_cmd("hyprctl dispatch 'hl.dsp.exit()'"))

hl.bind(mainMod .. " + left",   hl.dsp.focus({ direction = "left" }))
hl.bind(mainMod .. " + right",  hl.dsp.focus({ direction = "right" }))
hl.bind(mainMod .. " + up",     hl.dsp.focus({ direction = "up" }))
hl.bind(mainMod .. " + down",   hl.dsp.focus({ direction = "down" }))

for i = 1, 9 do
    hl.bind(mainMod .. " + " .. i,         hl.dsp.focus({ workspace = i }))
    hl.bind(mainMod .. " + SHIFT + " .. i, hl.dsp.window.move({ workspace = i }))
end
