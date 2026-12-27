#!/usr/bin/env bash
set -u

render_list() {
  cat <<'EOF'
[CLOSE & KILL]       SUPER + Q  or  ALT + F4           Close active window gracefully
[CLOSE & KILL]       Waybar Top-Left [ ✕ ]             1-click close (Right-click: Force Kill)
[CLOSE & KILL]       SUPER + SHIFT + Q  or  CTRL+ALT+K Force-kill hung application immediately
[APPS]               SUPER + A  or  CTRL + ALT + A     Open Google Antigravity App
[APPS]               SUPER + Return  or  CTRL + ALT + T Open AVOM Terminal (Kitty)
[APPS]               SUPER + D  or  ALT + Space        Open Application Launcher (Rofi)
[APPS]               SUPER + B                         Open Chromium Browser
[APPS]               SUPER + E                         Open File Manager (Thunar)
[APPS]               SUPER + S                         Open AVOM Control Center
[APPS]               SUPER + W                         Open Live Wallpaper Picker
[APPS]               SUPER + N                         Toggle Notification Center (SwayNC)
[SYSTEM]             SUPER + /  or  SUPER+F1 / CTRL+ALT+H Open this Shortcuts Cheatsheet
[SYSTEM]             SUPER + L                         Lock Screen (Hyprlock)
[SYSTEM]             SUPER + X                         Open Power / Session Menu
[SYSTEM]             SUPER + M                         Exit Hyprland Session
[SECURITY]           SUPER + ESCAPE                    Toggle AI Automation Kill-Switch
[WINDOW LAYOUT]      SUPER + F                         Toggle True Fullscreen
[WINDOW LAYOUT]      SUPER + SHIFT + F                 Toggle Maximize (Keep Top Bar & Dock)
[WINDOW LAYOUT]      SUPER + V  or  SUPER + Space      Toggle Floating Window
[WINDOW LAYOUT]      SUPER + SHIFT + C                 Center Floating Window
[WINDOW LAYOUT]      SUPER + P / SUPER + J             Pseudo-Tile / Toggle Split Orientation
[WINDOW LAYOUT]      SUPER + G / SUPER + Tab           Toggle Tabbed Group / Next Tab in Group
[WINDOW FOCUS]       ALT + Tab                         Cycle Next Window
[WINDOW FOCUS]       SUPER + Arrow Keys                Focus Left / Right / Up / Down Window
[WINDOW MOVE]        SUPER + SHIFT + Arrow Keys        Swap / Move Active Window Directionally
[WINDOW RESIZE]      SUPER + CTRL + Arrow Keys         Resize Active Window (Hold to Repeat)
[MOUSE]              SUPER + Left-Drag / Right-Drag    Move Floating / Resize Any Window
[WORKSPACES]         SUPER + 1..9                      Switch to Workspace 1..9
[WORKSPACES]         SUPER + SHIFT + 1..9              Move Active Window to Workspace 1..9
[WORKSPACES]         SUPER + `  /  SUPER + SHIFT + `   Toggle Scratchpad / Move to Scratchpad
[SCREENSHOT]         Print  or  SUPER + SHIFT + S      Capture Region to ~/Pictures/Screenshots
[SCREENSHOT]         SHIFT + Print                     Capture Full Screen to Clipboard + File
[TERMINAL KITTY]     CTRL+SHIFT+C / CTRL+SHIFT+V       Copy Selection / Paste Clipboard
[TERMINAL KITTY]     CTRL+SHIFT+T / CTRL+SHIFT+W       New Tab / Close Tab in Terminal
[TERMINAL KITTY]     CTRL+SHIFT+= / CTRL+SHIFT+-       Increase / Decrease Terminal Font Size
[AI CLI]             agy                               Launch Antigravity CLI (pre-wired to avom-guard)
EOF
}

if [[ "${1:-}" == "--list" ]]; then
  render_list
  exit 0
fi

if command -v rofi >/dev/null 2>&1; then
  render_list | rofi -dmenu -i -p "AVOM Shortcuts" \
    -mesg "Tip: Use ALT+F4, SUPER+Q, or Top-Bar [✕] to close any window" \
    -theme-str 'window { width: 760px; } listview { lines: 14; }' >/dev/null 2>&1 || true
else
  render_list
fi
