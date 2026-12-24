#!/usr/bin/env bash
printf "\033[1;35m◆ AVOM OS Arch + Hyprland Live [Astral Violet #A78BFA]\033[0m\n\n"
mkdir -p /tmp/avom-ws /tmp/avom-state
/usr/local/bin/avom-guard init --workspace /tmp/avom-ws --state-dir /tmp/avom-state >/dev/null 2>&1 || true
/usr/local/bin/avom-guard status --state-dir /tmp/avom-state --config /etc/avom/avom.toml
echo ""
echo "Tools    : avom-guard | avom-mcp | avom-status"
echo "Shortcuts: SUPER+Return (kitty) | SUPER+D (wofi) | SUPER+Q (close) | SUPER+M (exit)"
exec bash
