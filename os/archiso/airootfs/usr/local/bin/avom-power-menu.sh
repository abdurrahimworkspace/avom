#!/usr/bin/env bash
set -u
CHOICE=$(printf "󰌾  Lock Screen\n󰒓  AVOM Control Center\n󰗽  Logout Hyprland\n󰜉  Reboot\n󰐥  Shutdown\n" | rofi -dmenu -i -p "AVOM Power")
case "${CHOICE:-}" in
  *"Lock Screen"*) exec hyprlock ;;
  *"Control Center"*) exec /usr/local/bin/avom-control-center ;;
  *"Logout Hyprland"*) exec hyprctl dispatch 'hl.dsp.exit()' ;;
  *"Reboot"*) exec systemctl reboot ;;
  *"Shutdown"*) exec systemctl poweroff ;;
esac
