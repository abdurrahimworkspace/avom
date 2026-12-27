#!/usr/bin/env bash
if command -v fastfetch >/dev/null 2>&1; then
  fastfetch --config /etc/skel/.config/fastfetch/config.jsonc 2>/dev/null || fastfetch
  echo ""
fi
mkdir -p "$HOME/workspace" "$HOME/.local/state/avom-guard"
chmod 700 "$HOME/.local/state/avom-guard" 2>/dev/null || true
/usr/local/bin/avom-guard init --workspace "$HOME/workspace" --state-dir "$HOME/.local/state/avom-guard" >/dev/null 2>&1 || true
/usr/local/bin/avom-guard status --state-dir "$HOME/.local/state/avom-guard" --config /etc/avom/avom.toml
echo ""
echo "Tools    : avom-guard | avom-mcp | avom-perf | avom-pentest | avom-desktop-ctl | avom-control-center"
echo "Shortcuts: SUPER+D Launcher | SUPER+W Wallpapers | SUPER+S Control Center | SUPER+B Browser | SUPER+L Lock | SUPER+ESC Kill-Switch"
exec bash
