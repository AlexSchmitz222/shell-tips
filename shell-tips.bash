# shell-tips – hints for bash beginners
#
# Load it with one line in ~/.bashrc (install.sh does that for you):
#     source "$HOME/.local/share/shell-tips/shell-tips.bash"
#
# Provides:
#     ? zip entpacken      – look up how to do something, offline
#     shell-tips off / on – disable/enable hints after errors (this window only)
#     automatically        – a hint after a failed command, if shell-tips knows one

# Only in interactive shells.
[[ $- == *i* ]] || return 0

SHELL_TIPS_DIR="${SHELL_TIPS_DIR:-$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")}"
__shell_tips_last_nr=""

# Runs before every prompt. If the last command failed, ask shell-tips.py for a hint.
__shell_tips_hook() {
    local status=$?
    local line nr cmd

    line=$(HISTTIMEFORMAT='' builtin history 1)
    if [[ $line =~ ^[[:space:]]*([0-9]+)[*[:space:]]+(.*)$ ]]; then
        nr=${BASH_REMATCH[1]}
        cmd=${BASH_REMATCH[2]}
    else
        return $status
    fi

    # First prompt after start, or just Enter pressed: nothing new.
    if [[ -z $__shell_tips_last_nr || $nr == "$__shell_tips_last_nr" ]]; then
        __shell_tips_last_nr=$nr
        return $status
    fi
    __shell_tips_last_nr=$nr

    # 0 = success, 130 = Ctrl+C, 141 = closed pipe (e.g. "| head")
    case $status in
        0 | 130 | 141) return $status ;;
    esac
    [[ -n $SHELL_TIPS_OFF ]] && return $status

    python3 "$SHELL_TIPS_DIR/shell-tips.py" check --status "$status" -- "$cmd"
    return $status
}

# Insert as the first element so we see the real exit status.
if [[ " ${PROMPT_COMMAND[*]} " != *" __shell_tips_hook "* ]]; then
    PROMPT_COMMAND=(__shell_tips_hook "${PROMPT_COMMAND[@]}")
fi

# "?" is a filename wildcard in bash. The alias briefly disables globbing
# (set -f) so that "? wie geht das?" is not expanded.
__shell_tips_ask() {
    python3 "$SHELL_TIPS_DIR/shell-tips.py" search -- "$@"
    local status=$?
    set +f
    return $status
}
alias '?'='set -f; __shell_tips_ask'

shell-tips() {
    case $1 in
        off) SHELL_TIPS_OFF=1; echo "shell-tips: Hinweise nach Fehlern sind aus (shell-tips on schaltet sie wieder ein)." ;;
        on)  unset SHELL_TIPS_OFF; echo "shell-tips: Hinweise nach Fehlern sind an." ;;
        *)   python3 "$SHELL_TIPS_DIR/shell-tips.py" "$@" ;;
    esac
}
