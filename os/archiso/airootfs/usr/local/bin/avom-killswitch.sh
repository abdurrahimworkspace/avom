#!/usr/bin/env bash
set -u

STATE_DIR="${HOME}/.local/state/avom-guard"
LOCK_FILE="${STATE_DIR}/ai-paused.lock"
ACTION="${1:-status}"

mkdir -p "$STATE_DIR"
chmod 700 "$STATE_DIR" 2>/dev/null || true

notify_user() {
  local urgency="$1"
  local msg="$2"
  if command -v notify-send >/dev/null 2>&1; then
    notify-send -u "$urgency" "AVOM AI Kill-Switch" "$msg" >/dev/null 2>&1 || true
  fi
}

pause_ai() {
  printf 'paused_epoch=%s\n' "$(date +%s)" >"${LOCK_FILE}.tmp"
  chmod 600 "${LOCK_FILE}.tmp" 2>/dev/null || true
  mv -f "${LOCK_FILE}.tmp" "$LOCK_FILE"
  pkill -f "avom_mcp.py" 2>/dev/null || true
  pkill -f "avom-desktop-ctl" 2>/dev/null || true
  pkill -x wtype 2>/dev/null || true
  pkill -SIGUSR2 waybar 2>/dev/null || true
  notify_user critical "AI automation PAUSED immediately (press SUPER+ESC to resume)."
  echo "AI_KILLSWITCH=PAUSED"
}

resume_ai() {
  rm -f "$LOCK_FILE"
  pkill -SIGUSR2 waybar 2>/dev/null || true
  notify_user normal "AI automation ARMED (governed by AVOM Guard & FocusGuard)."
  echo "AI_KILLSWITCH=ARMED"
}

case "$ACTION" in
  pause)
    pause_ai
    ;;
  resume)
    resume_ai
    ;;
  toggle)
    if [[ -f "$LOCK_FILE" ]]; then
      resume_ai
    else
      pause_ai
    fi
    ;;
  status)
    if [[ -f "$LOCK_FILE" ]]; then
      echo "AI_KILLSWITCH=PAUSED"
    else
      echo "AI_KILLSWITCH=ARMED"
    fi
    ;;
  *)
    echo "Usage: avom-killswitch.sh [toggle|pause|resume|status]" >&2
    exit 2
    ;;
esac
