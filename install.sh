#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-or-later
# Installs shell-tips for the current user:
#   copies the program to ~/.local/share/shell-tips and adds one line to ~/.bashrc.
# Run it from an unpacked release ZIP (or the repo). Remove again with: ./install.sh --uninstall
set -euo pipefail

SRC=$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")
TARGET="${XDG_DATA_HOME:-$HOME/.local/share}/shell-tips"
FILES=(shell-tips.bash shell-tips.py shell_tips data VERSION LICENSE README.md install.sh)
LINE="source \"$TARGET/shell-tips.bash\"   # shell-tips: hints for bash"
RC="$HOME/.bashrc"
# Matches our line, also older ones (repo folder, old name "tipp").
OURS='/(shell-tips|tipp)\.bash"   # (shell-tips|tipp)'

remove_rc_entries() {
    cp "$RC" "$RC.$1"
    grep -vE "$OURS" "$RC.$1" > "$RC" || true
}

if [[ ${1:-} == "--uninstall" ]]; then
    if grep -qE "$OURS" "$RC" 2>/dev/null; then
        remove_rc_entries before-shell-tips-uninstall
        echo "shell-tips wurde aus $RC entfernt (Sicherung: $RC.before-shell-tips-uninstall)."
    else
        echo "shell-tips ist nicht in $RC eingetragen."
    fi
    if [[ -f $TARGET/shell-tips.bash ]]; then
        rm -rf -- "$TARGET"
        echo "$TARGET wurde gelöscht."
    fi
    echo "Neue Terminal-Fenster starten ohne shell-tips."
    exit 0
fi

if ! command -v python3 > /dev/null; then
    echo "shell-tips braucht python3:  sudo apt install python3" >&2
    exit 1
fi
for f in "${FILES[@]}"; do
    [[ -e $SRC/$f ]] || { echo "install.sh: $SRC/$f fehlt – bitte aus der entpackten Release-ZIP starten." >&2; exit 1; }
done

# Copy the program (unless we already run from the installed copy).
if [[ $SRC != "$(readlink -f "$TARGET" 2>/dev/null || true)" ]]; then
    if [[ -e $TARGET && ! -f $TARGET/shell-tips.bash ]]; then
        echo "install.sh: $TARGET existiert, gehört aber nicht zu shell-tips. Abbruch." >&2
        exit 1
    fi
    mkdir -p "$(dirname "$TARGET")"
    NEW="$TARGET.new.$$"
    mkdir "$NEW"
    cp -r -- "${FILES[@]/#/$SRC/}" "$NEW/"
    find "$NEW" -name __pycache__ -type d -prune -exec rm -rf {} +
    rm -rf -- "$TARGET"
    mv -- "$NEW" "$TARGET"
    echo "shell-tips $(cat "$TARGET/VERSION") wurde nach $TARGET installiert."
fi

if grep -qxF "$LINE" "$RC" 2>/dev/null; then
    echo "shell-tips ist schon in $RC eingetragen."
else
    if grep -qE "$OURS" "$RC" 2>/dev/null; then
        remove_rc_entries before-shell-tips-install
        echo "Alten Eintrag entfernt (Sicherung: $RC.before-shell-tips-install)."
    fi
    printf '\n%s\n' "$LINE" >> "$RC"
    echo "shell-tips wurde in $RC eingetragen:"
    echo "    $LINE"
fi
echo
echo "Öffne ein neues Terminal-Fenster (oder tippe: source ~/.bashrc) und probier:"
echo "    ? zip entpacken"
echo "    cd gibtsnicht"
echo "    shell-tips help"
