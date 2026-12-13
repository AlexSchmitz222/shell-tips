#!/usr/bin/env bash
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
#
# Builds, tests, installs and releases shell-tips.
#
#   tools/build.sh           same as "test"
#   tools/build.sh test      compile and check the translations, run the tests
#   tools/build.sh pack      test, then build dist/shell-tips-v<version>.zip
#   tools/build.sh install   test, pack and install from that ZIP (~/.local/share/shell-tips)
#   tools/build.sh release   test, pack and copy to releases/shell-tips-v<version>.zip;
#                            never overwrites an existing release
set -euo pipefail

REPO=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
cd "$REPO"

MODE=${1:-test}
VERSION=$(cat VERSION)
NAME="shell-tips-v$VERSION.zip"
ZIP="dist/$NAME"
RELEASE="releases/$NAME"
# Files that go into the ZIP; everything lies in a folder "shell-tips/" inside it
FILES=(shell-tips.bash shell-tips.py shell_tips data VERSION LICENSE LICENSE-DATA README.md install.sh)

run_tests() {
    echo "→ Translations"
    python3 tools/i18n.py compile
    python3 tools/i18n.py check
    echo "→ Tests"
    python3 -m unittest discover -q tests
}

pack() {
    echo "→ Pack shell-tips $VERSION"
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
    # Every translation must be in the package (they are compiled, not committed).
    inside = set(z.namelist())
    for po in Path("po").glob("*.po"):
        mo = f"shell-tips/shell_tips/locale/{po.stem}/LC_MESSAGES/shell-tips.mo"
        if mo not in inside:
            sys.exit(f"{mo} is missing in the ZIP")
PY
    echo "  $ZIP"
}

case "$MODE" in
test)
    run_tests
    ;;
pack)
    run_tests
    pack
    ;;
install)
    run_tests
    pack
    TMP=$(mktemp -d)
    trap 'rm -rf "$TMP"' EXIT
    python3 -c 'import sys, zipfile; zipfile.ZipFile(sys.argv[1]).extractall(sys.argv[2])' "$ZIP" "$TMP"
    echo "→ Install"
    bash "$TMP/shell-tips/install.sh"
    ;;
release)
    if [[ -e $RELEASE ]]; then
        echo "$RELEASE already exists – raise VERSION first." >&2
        exit 1
    fi
    if ! grep -q "^## \[$VERSION\]" CHANGELOG.md; then
        echo "CHANGELOG.md has no section \"## [$VERSION]\" – add it first." >&2
        exit 1
    fi
    run_tests
    pack
    mkdir -p releases
    cp "$ZIP" "$RELEASE"
    echo "→ $RELEASE"
    echo "Next: git add -A && git commit -m \"Release $VERSION\" && git tag v$VERSION"
    ;;
*)
    echo "usage: tools/build.sh [test|pack|install|release]" >&2
    exit 2
    ;;
esac
