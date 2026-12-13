#!/usr/bin/env bash
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Installs shell-tips for the current user:
#   copies the program to ~/.local/share/shell-tips and adds one line to ~/.bashrc.
# Run it from an unpacked release ZIP (or the repo). Remove again with: ./install.sh --uninstall
#
# Texts for the user come from shell-tips.py ("say"), so they are translated (po/*.po).
set -euo pipefail

SRC=$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")
TARGET="${XDG_DATA_HOME:-$HOME/.local/share}/shell-tips"
FILES=(shell-tips.bash shell-tips.py shell_tips data VERSION LICENSE LICENSE-DATA README.md install.sh)
LINE="[ -f \"$TARGET/shell-tips.bash\" ] && source \"$TARGET/shell-tips.bash\"   # shell-tips: hints for bash"
RC="$HOME/.bashrc"
# Matches our line, also older ones (repo folder, old name "tipp").
OURS='/(shell-tips|tipp)\.bash"   # (shell-tips|tipp)'

# Print a text in the user's language: say TEXT VALUE… ({} in TEXT = next VALUE)
say() {
    python3 "$SRC/shell-tips.py" say "$@"
}

remove_rc_entries() {
    cp -n "$RC" "$RC.$1" 2> /dev/null || true   # keep the first backup
    local rest
    rest=$(mktemp)
    grep -vE "$OURS" "$RC" > "$rest" || true
    cat "$rest" > "$RC"
    rm -f "$rest"
}

if ! command -v python3 > /dev/null; then
    echo "shell-tips needs python3:  sudo apt install python3" >&2
    exit 1
fi

if [[ ${1:-} == "--uninstall" ]]; then
    if grep -qE "$OURS" "$RC" 2>/dev/null; then
        remove_rc_entries before-shell-tips-uninstall
        say "shell-tips was removed from {} (backup: {})." "$RC" "$RC.before-shell-tips-uninstall"
    else
        say "shell-tips is not in {}." "$RC"
    fi
    # Get the last texts now: this script may run from the copy that is deleted next.
    done_text=$(say "New terminal windows start without shell-tips.")
    if [[ -f $TARGET/shell-tips.bash ]]; then
        deleted_text=$(say "{} was deleted." "$TARGET")
        rm -rf -- "$TARGET"
        echo "$deleted_text"
    fi
    echo "$done_text"
    exit 0
fi

for f in "${FILES[@]}"; do
    if [[ ! -e $SRC/$f ]]; then
        echo "install.sh: $SRC/$f is missing – please run it from the unpacked release ZIP." >&2
        exit 1
    fi
done

# Copy the program (unless we already run from the installed copy).
if [[ $SRC != "$(readlink -f "$TARGET" 2>/dev/null || true)" ]]; then
    if [[ -e $TARGET && ! -f $TARGET/shell-tips.bash ]]; then
        say "install.sh: {} exists but does not belong to shell-tips. Stopping." "$TARGET" >&2
        exit 1
    fi
    mkdir -p "$(dirname "$TARGET")"
    NEW="$TARGET.new.$$"
    mkdir "$NEW"
    cp -r -- "${FILES[@]/#/$SRC/}" "$NEW/"
    find "$NEW" -name __pycache__ -type d -prune -exec rm -rf {} +
    rm -rf -- "$TARGET"
    mv -- "$NEW" "$TARGET"
    chmod +x -- "$TARGET/install.sh" "$TARGET/shell-tips.py"
    say "shell-tips {} was installed to {}." "$(cat "$TARGET/VERSION")" "$TARGET"
fi

if grep -qxF "$LINE" "$RC" 2>/dev/null; then
    say "shell-tips is already in {}." "$RC"
else
    if grep -qE "$OURS" "$RC" 2>/dev/null; then
        remove_rc_entries before-shell-tips-install
        say "Removed the old entry (backup: {})." "$RC.before-shell-tips-install"
    fi
    # a blank line before our line, unless the file ends with one (or is empty)
    if [[ -s $RC && -n $(tail -n 1 "$RC") ]]; then echo >> "$RC"; fi
    printf '%s\n' "$LINE" >> "$RC"
    say "shell-tips was added to {}:" "$RC"
    echo "    $LINE"
fi
echo
say "Open a new terminal window (or type: source ~/.bashrc) and try:"
say "    ? extract zip"
say "    cd doesnotexist"
echo "    shell-tips help"
say "Language: shell-tips language de|en|system"
