# SPDX-License-Identifier: GPL-2.0-or-later
"""Command-line frontend: reads argv, wires the local adapter into the core, prints.

    shell-tips search zip entpacken        look something up (short form: ? zip entpacken)
    shell-tips check --status 1 -- "cmd"   hint for a failed command (called by shell-tips.bash)
    shell-tips help                        show help
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

from .system import LocalSystem, all_commands_apropos, path_commands, show, terminal_width, color_wanted, load_entries, own_data_dir, read_version
from . import core

PROGRAM_DIR = Path(__file__).resolve().parent.parent


def warn(message: str) -> None:
    print(message, file=sys.stderr)


def data_dirs() -> list[Path]:
    return [PROGRAM_DIR / "data", own_data_dir()]


def cmd_search(args: list[str], style: core.Style) -> int:
    tasks = load_entries("tasks.txt", data_dirs(), warn)
    text, code = core.answer(style, " ".join(args), tasks, LocalSystem(), terminal_width())
    show(text)
    return code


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


def options_list(part: core.Part, system: LocalSystem):
    """Title, items and already used flags for the switches of a command, or None."""
    for name, covered in core.page_candidates(part):
        manual = system.manual(name)
        if manual:
            page = core.parse_manpage(manual[0], name, manual[1])
            title = f"{page.title} – {page.summary}" + ("" if page.german else "   (englische Handbuchseite)")
            return title, core.option_items(page), core.present_flags(page, part, covered)
    return None


def commands_list() -> list[core.Item]:
    tasks = load_entries("tasks.txt", data_dirs(), warn)
    installed = path_commands()
    commands = [c for c in core.parse_apropos(all_commands_apropos(), limit=10**6) if c.name in installed]
    return core.command_items(tasks, commands)


def cmd_pick(args: list[str]) -> int:
    """Ctrl+Space in bash: shell-tips pick --point N -- "line". The new line goes to fd 3."""
    from . import picker  # curses is only needed here

    point = None
    if len(args) >= 2 and args[0] == "--point":
        point = int(args[1]) if args[1].isdigit() else None
        args = args[2:]
    if args[:1] == ["--"]:
        args = args[1:]
    line = " ".join(args)
    point = len(line) if point is None else min(point, len(line))
    system = LocalSystem()

    def switch_to_options(st: "picker.State", part: core.Part) -> bool:
        found = options_list(part, system)
        if not found:
            return False
        st.title, st.items, st.checked = found
        st.query = st.word = ""
        st.selected = st.top = 0
        st.refilter()
        return True

    def choose(st: "picker.State", item: core.Item) -> bool:
        if item.kind == "example":
            st.line, st.point = core.replace_word(st.line, st.point, st.word, item.label)
            return True
        if item.kind == "command":
            st.line, st.point = core.replace_word(st.line, st.point, st.word, item.label + " ")
            ctx = core.line_context(st.line, st.point)
            return not (ctx.part and switch_to_options(st, ctx.part))
        if st.is_checked(item):
            st.status = f"{item.option.flags[0]} steht schon in der Zeile."
        elif item.option.takes_arg:
            st.value_for, st.value = item, ""
        else:
            st.line, st.point = core.insert_at(st.line, st.point, core.option_text(item))
            st.checked.update(item.option.flags)
        return False

    ctx = core.line_context(line, point)
    st = picker.State(line, point, "Was möchtest du tun? Befehl oder Beispiel wählen", [])
    if ctx.mode == "options" and ctx.part:
        if not switch_to_options(st, ctx.part):
            print(f"shell-tips: Zu „{ctx.part.name}“ habe ich keine Handbuchseite gefunden.", file=sys.stderr)
            return 1
    else:
        st.items, st.word, st.query = commands_list(), ctx.word, ctx.word
    result = picker.run(st, choose, color_wanted(sys.stdout))
    if result is None:
        return 1
    new_line, new_point = result
    out = f"{new_point}\n{new_line}"
    try:
        os.write(3, out.encode())
    except OSError:  # started by hand, not from shell-tips.bash
        print(out)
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
    if command == "pick":
        return cmd_pick(rest)
    return cmd_search(argv, style)  # "shell-tips zip entpacken" works like "? zip entpacken"


def run() -> None:
    try:
        sys.exit(main(sys.argv[1:]))
    except KeyboardInterrupt:
        sys.exit(130)
