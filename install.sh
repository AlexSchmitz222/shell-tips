#!/usr/bin/env bash
# Adds shell-tips to your ~/.bashrc (remove it again with: ./install.sh --uninstall).
set -euo pipefail

DIR=$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")
LINE="source \"$DIR/shell-tips.bash\"   # shell-tips: hints for bash"
RC="$HOME/.bashrc"
# Matches our line, also older ones (other folder, old name "tipp").
OURS='/(shell-tips|tipp)\.bash"   # (shell-tips|tipp)'

remove_old_entries() {
    cp "$RC" "$RC.$1"
    grep -vE "$OURS" "$RC.$1" > "$RC" || true
}

if [[ ${1:-} == "--uninstall" ]]; then
    if grep -qE "$OURS" "$RC" 2>/dev/null; then
        remove_old_entries before-shell-tips-uninstall
        echo "shell-tips wurde aus $RC entfernt (Sicherung: $RC.before-shell-tips-uninstall)."
        echo "Neue Terminal-Fenster starten ohne shell-tips."
    else
        echo "shell-tips ist nicht in $RC eingetragen."
    fi
    exit 0
fi

if ! command -v python3 > /dev/null; then
    echo "shell-tips braucht python3:  sudo apt install python3" >&2
    exit 1
fi

if grep -qxF "$LINE" "$RC" 2>/dev/null; then
    echo "shell-tips ist schon in $RC eingetragen."
else
    if grep -qE "$OURS" "$RC" 2>/dev/null; then
        remove_old_entries before-shell-tips-install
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
