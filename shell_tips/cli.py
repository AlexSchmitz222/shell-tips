"""Command-line frontend: reads argv, wires the local adapter into the core, prints.

    shell-tips search zip entpacken        look something up (short form: ? zip entpacken)
    shell-tips check --status 1 -- "cmd"   hint for a failed command (called by shell-tips.bash)
    shell-tips help                        show help
"""

from __future__ import annotations

import sys
from pathlib import Path

from .system import LocalSystem, color_wanted, load_entries, own_data_dir, read_version
from . import core

PROGRAM_DIR = Path(__file__).resolve().parent.parent


def warn(message: str) -> None:
    print(message, file=sys.stderr)


def data_dirs() -> list[Path]:
    return [PROGRAM_DIR / "data", own_data_dir()]


def cmd_search(args: list[str], style: core.Style) -> int:
    query = core.clean_query(" ".join(args))
    found = core.search(query, load_entries("tasks.txt", data_dirs(), warn)) if query else []
    print(core.format_search(style, query, found))
    return 1 if query and not found else 0


def cmd_check(args: list[str], style: core.Style) -> int:
    status = 1
    if len(args) >= 2 and args[0] == "--status":
        try:
            status = int(args[1])
        except ValueError:
            pass
        args = args[2:]
    if args[:1] == ["--"]:
        args = args[1:]
    rules = load_entries("errors.txt", data_dirs(), warn)
    for hint in core.find_hints(" ".join(args), status, LocalSystem(), rules, warn):
        print(core.format_hint(style, hint))
    return 0


def cmd_help(style: core.Style) -> int:
    print(core.format_help(style, str(PROGRAM_DIR), str(own_data_dir()), read_version(PROGRAM_DIR)))
    return 0


def main(argv: list[str]) -> int:
    style = core.Style(color_wanted(sys.stdout))
    if not argv or argv[0] in ("help", "-h", "--help"):
        return cmd_help(style)
    command, rest = argv[0], argv[1:]
    if rest[:1] == ["--"]:
        rest = rest[1:]
    if command == "search":
        return cmd_search(rest, style)
    if command == "check":
        return cmd_check(rest, style)
    return cmd_search(argv, style)  # "shell-tips zip entpacken" works like "? zip entpacken"


def run() -> None:
    try:
        sys.exit(main(sys.argv[1:]))
    except KeyboardInterrupt:
        sys.exit(130)
