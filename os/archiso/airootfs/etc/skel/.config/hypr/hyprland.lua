-- AVOM OS Arch Live — Native Hyprland 0.57+ Lua Configuration
-- Theme: Astral Violet (#A78BFA) on Obsidian (#0A0B12)

hl.monitor({
    output   = "",
    mode     = "preferred",
    position = "auto",
    scale    = 1,
})

local mainMod  = "SUPER"
local terminal = "/usr/local/bin/avom-kitty.sh"
local launcher = "wofi --show drun"

hl.env("XCURSOR_SIZE", "24")
hl.env("HYPRCURSOR_SIZE", "24")
hl.env("WLR_NO_HARDWARE_CURSORS", "1")

hl.config({
    general = {
        gaps_in     = 6,
        gaps_out    = 10,
        border_size = 2,
        col = {
            active_border   = "rgba(A78BFAee)",
            inactive_border = "rgba(2D2E42aa)",
        },
        resize_on_border = false,
        allow_tearing    = false,
        layout           = "dwindle",
    },

    decoration = {
        rounding         = 10,
        rounding_power   = 2,
        active_opacity   = 1.0,
        inactive_opacity = 1.0,
        shadow = {
            enabled = false,
        },
        blur = {
            enabled = false,
        },
    },

    animations = {
        enabled = false,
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
    hl.exec_cmd("sh -c 'mako >/tmp/mako.log 2>&1'")
    hl.exec_cmd("sh -c 'waybar >/tmp/waybar.log 2>&1'")
    hl.exec_cmd("sh -c '/usr/local/bin/avom-kitty.sh --title \"AVOM Guard Terminal\" -e /usr/local/bin/avom-welcome-shell.sh >/tmp/kitty.log 2>&1'")
    hl.exec_cmd("/usr/local/bin/avom-desktop-probe.sh")
end)

hl.bind(mainMod .. " + Return", hl.dsp.exec_cmd(terminal))
hl.bind(mainMod .. " + D",      hl.dsp.exec_cmd(launcher))
hl.bind(mainMod .. " + Q",      hl.dsp.window.close())
hl.bind(mainMod .. " + V",      hl.dsp.window.float({ action = "toggle" }))
hl.bind(mainMod .. " + M",      hl.dsp.exec_cmd("hyprctl dispatch 'hl.dsp.exit()'"))

hl.bind(mainMod .. " + left",  hl.dsp.focus({ direction = "left" }))
hl.bind(mainMod .. " + right", hl.dsp.focus({ direction = "right" }))
hl.bind(mainMod .. " + up",    hl.dsp.focus({ direction = "up" }))
hl.bind(mainMod .. " + down",  hl.dsp.focus({ direction = "down" }))

for i = 1, 9 do
    hl.bind(mainMod .. " + " .. i,           hl.dsp.focus({ workspace = i }))
    hl.bind(mainMod .. " + SHIFT + " .. i,   hl.dsp.window.move({ workspace = i }))
end
