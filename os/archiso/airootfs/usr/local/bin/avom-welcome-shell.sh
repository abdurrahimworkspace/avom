#!/usr/bin/env bash
if command -v fastfetch >/dev/null 2>&1; then
  fastfetch --config /etc/skel/.config/fastfetch/config.jsonc 2>/dev/null || fastfetch
  echo ""
fi
mkdir -p /tmp/avom-ws /tmp/avom-state
/usr/local/bin/avom-guard init --workspace /tmp/avom-ws --state-dir /tmp/avom-state >/dev/null 2>&1 || true
/usr/local/bin/avom-guard status --state-dir /tmp/avom-state --config /etc/avom/avom.toml
echo ""
echo "Tools    : avom-guard | avom-mcp | avom-control-center | avom-theme-apply.py"
echo "Shortcuts: SUPER+D Launcher | SUPER+W Wallpapers | SUPER+N Control Center | SUPER+B Browser | SUPER+E Files | SUPER+L Lock"
exec bash
