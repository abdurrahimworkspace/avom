-- AVOM OS GUI — Native Hyprland 0.57+ Lua Configuration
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

local mainMod    = "SUPER"
local antigravity = "/usr/local/bin/avom-antigravity.sh"
local terminal   = "/usr/local/bin/avom-kitty.sh"
local browser    = "/usr/local/bin/avom-browser.sh"
local launcher   = "rofi -show drun"
local controlApp = "/usr/local/bin/avom-control-center"
local wpPicker   = "/usr/local/bin/avom-wallpaper-picker.sh"
local powerMenu  = "/usr/local/bin/avom-power-menu.sh"
local shortcuts  = "/usr/local/bin/avom-shortcuts.sh"
local shotScript = "/usr/local/bin/avom-screenshot.sh"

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
            enabled      = not is_vm,
            range        = 12,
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
    hl.exec_cmd("sh -c 'sleep 1 && nwg-dock-hyprland -x -p bottom -mb 8 -i 36 -lp start -c /usr/local/bin/avom-launcher.sh -ico /usr/share/icons/avom/apps/avom-launcher.svg -s style.css >/tmp/dock.log 2>&1'")
    hl.exec_cmd("sh -c '/usr/local/bin/avom-kitty.sh --title \"AVOM Guard Terminal\" -e /usr/local/bin/avom-welcome-shell.sh >/tmp/kitty.log 2>&1'")
    hl.exec_cmd("sh -c 'sleep 1 && /usr/local/bin/avom-control-center >/tmp/control-center.log 2>&1'")
    hl.exec_cmd([[sh -c 'sleep 2.5 && hyprctl dispatch "hl.dsp.focus({ direction = '\''left'\'' })" >/dev/null 2>&1']])
    hl.exec_cmd("/usr/local/bin/avom-desktop-probe.sh")
end)

-- Application Launchers & Quick Utilities
hl.bind(mainMod .. " + A",        hl.dsp.exec_cmd(antigravity))
hl.bind("CTRL + ALT + A",         hl.dsp.exec_cmd(antigravity))
hl.bind(mainMod .. " + Return",   hl.dsp.exec_cmd(terminal))
hl.bind("CTRL + ALT + T",         hl.dsp.exec_cmd(terminal))
hl.bind(mainMod .. " + D",        hl.dsp.exec_cmd(launcher))
hl.bind("ALT + space",            hl.dsp.exec_cmd(launcher))
hl.bind(mainMod .. " + B",        hl.dsp.exec_cmd(browser))
hl.bind(mainMod .. " + E",        hl.dsp.exec_cmd("thunar"))
hl.bind(mainMod .. " + S",        hl.dsp.exec_cmd(controlApp))
hl.bind(mainMod .. " + W",        hl.dsp.exec_cmd(wpPicker))
hl.bind(mainMod .. " + N",        hl.dsp.exec_cmd("swaync-client -t -sw"))
hl.bind(mainMod .. " + L",        hl.dsp.exec_cmd("hyprlock"))
hl.bind(mainMod .. " + X",        hl.dsp.exec_cmd(powerMenu))
hl.bind(mainMod .. " + ESCAPE",   hl.dsp.exec_cmd("/usr/local/bin/avom-killswitch.sh toggle"))
hl.bind(mainMod .. " + slash",    hl.dsp.exec_cmd(shortcuts))
hl.bind(mainMod .. " + F1",       hl.dsp.exec_cmd(shortcuts))
hl.bind("CTRL + ALT + H",         hl.dsp.exec_cmd(shortcuts))
hl.bind("Print",                  hl.dsp.exec_cmd(shotScript .. " region"))
hl.bind(mainMod .. " + SHIFT + S",hl.dsp.exec_cmd(shotScript .. " region"))
hl.bind("SHIFT + Print",          hl.dsp.exec_cmd(shotScript .. " full"))
hl.bind(mainMod .. " + M",        hl.dsp.exit())

-- Window Close & Force-Kill
hl.bind(mainMod .. " + Q",         hl.dsp.window.close())
hl.bind(mainMod .. " + C",         hl.dsp.window.close())
hl.bind("ALT + F4",                hl.dsp.window.close())
hl.bind(mainMod .. " + SHIFT + Q", hl.dsp.window.kill())
hl.bind("CTRL + ALT + K",          hl.dsp.window.kill())

-- Window State & Layout Controls
hl.bind(mainMod .. " + F",         hl.dsp.window.fullscreen({ mode = "fullscreen", action = "toggle" }))
hl.bind(mainMod .. " + SHIFT + F", hl.dsp.window.fullscreen({ mode = "maximized", action = "toggle" }))
hl.bind(mainMod .. " + V",         hl.dsp.window.float({ action = "toggle" }))
hl.bind(mainMod .. " + space",     hl.dsp.window.float({ action = "toggle" }))
hl.bind(mainMod .. " + SHIFT + C", hl.dsp.window.center())
hl.bind(mainMod .. " + P",         hl.dsp.window.pseudo())
hl.bind(mainMod .. " + J",         hl.dsp.layout("togglesplit"))
hl.bind(mainMod .. " + G",         hl.dsp.group.toggle())
hl.bind(mainMod .. " + Tab",       hl.dsp.group.next())
hl.bind("ALT + Tab",               hl.dsp.window.cycle_next())

-- Focus, Swap & Resize
hl.bind(mainMod .. " + left",          hl.dsp.focus({ direction = "left" }))
hl.bind(mainMod .. " + right",         hl.dsp.focus({ direction = "right" }))
hl.bind(mainMod .. " + up",            hl.dsp.focus({ direction = "up" }))
hl.bind(mainMod .. " + down",          hl.dsp.focus({ direction = "down" }))
hl.bind(mainMod .. " + SHIFT + left",  hl.dsp.window.swap({ direction = "left" }))
hl.bind(mainMod .. " + SHIFT + right", hl.dsp.window.swap({ direction = "right" }))
hl.bind(mainMod .. " + SHIFT + up",    hl.dsp.window.swap({ direction = "up" }))
hl.bind(mainMod .. " + SHIFT + down",  hl.dsp.window.swap({ direction = "down" }))
hl.bind(mainMod .. " + CTRL + left",   hl.dsp.window.resize({ x = -40, y = 0, relative = true }), { repeating = true })
hl.bind(mainMod .. " + CTRL + right",  hl.dsp.window.resize({ x = 40,  y = 0, relative = true }), { repeating = true })
hl.bind(mainMod .. " + CTRL + up",     hl.dsp.window.resize({ x = 0, y = -40, relative = true }), { repeating = true })
hl.bind(mainMod .. " + CTRL + down",   hl.dsp.window.resize({ x = 0, y = 40,  relative = true }), { repeating = true })

-- Mouse Drag & Resize
hl.bind(mainMod .. " + mouse:272",  hl.dsp.window.drag(),   { mouse = true })
hl.bind(mainMod .. " + mouse:273",  hl.dsp.window.resize(), { mouse = true })
hl.bind(mainMod .. " + mouse_down", hl.dsp.focus({ workspace = "e+1" }))
hl.bind(mainMod .. " + mouse_up",   hl.dsp.focus({ workspace = "e-1" }))

-- Workspaces & Scratchpad
hl.bind(mainMod .. " + grave",         hl.dsp.workspace.toggle_special("magic"))
hl.bind(mainMod .. " + SHIFT + grave", hl.dsp.window.move({ workspace = "special:magic" }))

for i = 1, 9 do
    hl.bind(mainMod .. " + " .. i,         hl.dsp.focus({ workspace = i }))
    hl.bind(mainMod .. " + SHIFT + " .. i, hl.dsp.window.move({ workspace = i }))
end

-- Media & Brightness Controls
hl.bind("XF86AudioRaiseVolume",  hl.dsp.exec_cmd("wpctl set-volume -l 1 @DEFAULT_AUDIO_SINK@ 5%+"),  { locked = true, repeating = true })
hl.bind("XF86AudioLowerVolume",  hl.dsp.exec_cmd("wpctl set-volume @DEFAULT_AUDIO_SINK@ 5%-"),       { locked = true, repeating = true })
hl.bind("XF86AudioMute",         hl.dsp.exec_cmd("wpctl set-mute @DEFAULT_AUDIO_SINK@ toggle"),      { locked = true, repeating = true })
hl.bind("XF86AudioMicMute",      hl.dsp.exec_cmd("wpctl set-mute @DEFAULT_AUDIO_SOURCE@ toggle"),    { locked = true, repeating = true })
hl.bind("XF86MonBrightnessUp",   hl.dsp.exec_cmd("brightnessctl -e4 -n2 set 5%+"),                   { locked = true, repeating = true })
hl.bind("XF86MonBrightnessDown", hl.dsp.exec_cmd("brightnessctl -e4 -n2 set 5%-"),                   { locked = true, repeating = true })
hl.bind("XF86AudioNext",         hl.dsp.exec_cmd("playerctl next"),                                  { locked = true })
hl.bind("XF86AudioPrev",         hl.dsp.exec_cmd("playerctl previous"),                              { locked = true })
hl.bind("XF86AudioPlay",         hl.dsp.exec_cmd("playerctl play-pause"),                            { locked = true })
hl.bind("XF86AudioPause",        hl.dsp.exec_cmd("playerctl play-pause"),                            { locked = true })
