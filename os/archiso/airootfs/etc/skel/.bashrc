# AVOM OS Live User Shell
[[ $- != *i* ]] && return

export AVOM_CONFIG="/etc/avom/avom.toml"
export AVOM_STATE_DIR="$HOME/.local/state/avom-guard"
export AVOM_WORKSPACE="$HOME/workspace"
export EDITOR="nano"
export COLORTERM="truecolor"

HISTCONTROL=ignoreboth
HISTSIZE=5000
HISTFILESIZE=10000
shopt -s histappend checkwinsize

if [[ -r /usr/share/bash-completion/bash_completion ]]; then
    . /usr/share/bash-completion/bash_completion
fi

alias avom-status='avom-guard status --state-dir "$AVOM_STATE_DIR" --config "$AVOM_CONFIG"'
alias avom-audit='avom-guard audit verify --state-dir "$AVOM_STATE_DIR"'
alias ls='ls --color=auto'
alias ll='ls -lah --color=auto'
alias grep='grep --color=auto'
alias cls='clear'
alias shortcuts='/usr/local/bin/avom-shortcuts.sh'

PS1='\[\033[1;35m\][avom@avom-os \W]\$\[\033[0m\] '
