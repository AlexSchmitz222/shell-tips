#!/usr/bin/env bash
# Builds shell-tips.
#   ./build.sh            test + pack:  dist/shell-tips-v<version>.zip
#   ./build.sh install    test + pack + install from that ZIP (~/.local/share/shell-tips)
#   ./build.sh release    test + pack + copy to releases/ (to commit; never overwrites)
set -euo pipefail
cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")"

MODE=${1:-pack}
VERSION=$(cat VERSION)
NAME="shell-tips-v$VERSION.zip"
ZIP="dist/$NAME"
FILES=(shell-tips.bash shell-tips.py shell_tips data VERSION LICENSE README.md install.sh)

case $MODE in pack | install | release) ;; *) echo "Benutzung: ./build.sh [pack|install|release]" >&2; exit 2 ;; esac
if [[ $MODE == release && -e releases/$NAME ]]; then
    echo "releases/$NAME gibt es schon. Für ein neues Release erst VERSION hochzählen." >&2
    exit 1
fi

python3 -m unittest discover -q tests

# Pack: everything lies in a folder "shell-tips/" inside the ZIP.
mkdir -p dist
rm -f "$ZIP"
python3 - "$ZIP" "${FILES[@]}" <<'PY'
import sys, zipfile
from pathlib import Path
out, *names = sys.argv[1:]
with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
    for name in names:
        p = Path(name)
        for f in sorted([p] if p.is_file() else p.rglob("*")):
            if f.is_file() and "__pycache__" not in f.parts:
                z.write(f, "shell-tips/" + f.as_posix())
PY
echo "Gepackt: $ZIP"

case $MODE in
    install)
        TMP=$(mktemp -d)
        trap 'rm -rf "$TMP"' EXIT
        python3 -c 'import sys, zipfile; zipfile.ZipFile(sys.argv[1]).extractall(sys.argv[2])' "$ZIP" "$TMP"
        bash "$TMP/shell-tips/install.sh"
        ;;
    release)
        mkdir -p releases
        cp "$ZIP" "releases/$NAME"
        echo "Release: releases/$NAME (bitte committen)"
        ;;
esac
