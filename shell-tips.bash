# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# shell-tips – hints for bash beginners
#
# Load it with one line in ~/.bashrc (install.sh does that for you):
#     source "$HOME/.local/share/shell-tips/shell-tips.bash"
#
# Provides:
#     ? extract zip        – look up how to do something, offline
#     shell-tips off / on – disable/enable hints after errors (this window only)
#     shell-tips greeting off / on – the one-line note in new terminals (permanent)
#     shell-tips language de|en|system – the language of all texts
#
# Texts for the user come from shell-tips.py ("say"), so they are translated
# like everything else (po/*.po).
#     Ctrl+Space           – pick commands and switches for the line you are typing
#     automatically        – a hint after a failed command, if shell-tips knows one

# Only in interactive shells.
[[ $- == *i* ]] || return 0

SHELL_TIPS_DIR="${SHELL_TIPS_DIR:-$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")}"
__shell_tips_last_nr=""

# Runs before every prompt. If the last command failed, ask shell-tips.py for a hint.
__shell_tips_hook() {
    local status=$?
    local line nr cmd
    __shell_tips_restore_glob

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
    [[ -n ${SHELL_TIPS_OFF:-} ]] && return $status

    python3 "$SHELL_TIPS_DIR/shell-tips.py" check --status "$status" -- "$cmd"
    return $status
}

# Insert as the first element so we see the real exit status.
if [[ " ${PROMPT_COMMAND[*]} " != *" __shell_tips_hook "* ]]; then
    PROMPT_COMMAND=(__shell_tips_hook "${PROMPT_COMMAND[@]}")
fi

# "?" is a filename wildcard in bash. The alias briefly disables globbing
# (set -f) so that "? wie geht das?" is not expanded.
# The alias remembers whether globbing was already off. The function turns it back on;
# if "?" ran in a subshell (pipe, background), the prompt hook does it in the main shell.
__shell_tips_restore_glob() {
    if [[ -n ${__shell_tips_glob_was:-} ]]; then
        [[ $__shell_tips_glob_was == off ]] || set +f
        unset __shell_tips_glob_was
    fi
}
__shell_tips_ask() {
    python3 "$SHELL_TIPS_DIR/shell-tips.py" search -- "$@"
    local status=$?
    __shell_tips_restore_glob
    return $status
}
alias '?'='__shell_tips_glob_was=on; [[ $- == *f* ]] && __shell_tips_glob_was=off; set -f; __shell_tips_ask'

# Ctrl+Space: pick commands and switches for the line being typed (a curses list).
# The picker gets the line and cursor, and gives the new ones back on fd 3 –
# its screen goes straight to the terminal. Nothing is executed.
__shell_tips_pick() {
    local out status saved
    # Safety net: remember the terminal settings and always put them back, even
    # if the picker crashes or gets killed – otherwise typing could stay invisible.
    saved=$(stty -g < /dev/tty 2> /dev/null)
    out=$(python3 "$SHELL_TIPS_DIR/shell-tips.py" pick --point "$READLINE_POINT" -- "$READLINE_LINE" 3>&1 1>/dev/tty)
    status=$?
    [[ -n $saved ]] && stty "$saved" < /dev/tty 2> /dev/null
    if ((status > 1)); then
        printf '\e[?1049l' > /dev/tty # killed: leave the full-screen view curses had opened
    fi
    printf '\e[?25h' > /dev/tty # cursor visible again
    ((status == 0)) || return 0
    [[ $out == *$'\n'* ]] || return 0
    READLINE_POINT=${out%%$'\n'*}
    READLINE_LINE=${out#*$'\n'}
}
# Ctrl+Space sends the same as Ctrl+@ (bash default there: set-mark, rarely used).
bind -x '"\C-@": __shell_tips_pick' 2> /dev/null

# A file in ~/.config/shell-tips switches the note in new terminals off.
__shell_tips_no_greeting="${XDG_CONFIG_HOME:-$HOME/.config}/shell-tips/no-greeting"

# Print a text in the user's language: __shell_tips_say TEXT VALUE… ({} in TEXT = next VALUE)
__shell_tips_say() {
    python3 "$SHELL_TIPS_DIR/shell-tips.py" say "$@"
}

__shell_tips_greeting() {
    case ${1:-} in
        off)
            mkdir -p "$(dirname "$__shell_tips_no_greeting")" && touch "$__shell_tips_no_greeting" &&
                __shell_tips_say "shell-tips: new terminals start without the note from now on (shell-tips greeting on brings it back)."
            ;;
        on)
            rm -f "$__shell_tips_no_greeting" &&
                __shell_tips_say "shell-tips: new terminals show again that shell-tips is running."
            ;;
        *) __shell_tips_say "Usage: shell-tips greeting off   or   shell-tips greeting on" ;;
    esac
}

shell-tips() {
    case ${1:-} in
        off) SHELL_TIPS_OFF=1; __shell_tips_say "shell-tips: hints after errors are off (shell-tips on switches them on again)." ;;
        on)  unset SHELL_TIPS_OFF; __shell_tips_say "shell-tips: hints after errors are on." ;;
        greeting) __shell_tips_greeting "${2:-}" ;;
        *)   python3 "$SHELL_TIPS_DIR/shell-tips.py" "$@" ;;
    esac
}

# One line when a new terminal opens, so you know shell-tips is there.
# Only once per terminal window (the exported variable is inherited by
# shells started inside it), only on a real terminal, and not if switched off.
if [[ -z ${__SHELL_TIPS_GREETED:-} && -t 1 && ! -e $__shell_tips_no_greeting ]]; then
    export __SHELL_TIPS_GREETED=1
    python3 "$SHELL_TIPS_DIR/shell-tips.py" greeting
fi
