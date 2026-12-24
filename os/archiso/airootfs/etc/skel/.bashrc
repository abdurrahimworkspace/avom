# AVOM OS Live User Shell
[[ $- != *i* ]] && return

export AVOM_CONFIG="/etc/avom/avom.toml"
export AVOM_STATE_DIR="/tmp/avom-state"
export AVOM_WORKSPACE="/tmp/avom-ws"
alias avom-status='avom-guard status --state-dir "$AVOM_STATE_DIR" --config "$AVOM_CONFIG"'
alias ls='ls --color=auto'

PS1='\[\033[1;35m\][avom@avom-os \W]\$\[\033[0m\] '
