# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Command-line frontend: reads argv, wires the local adapter into the core, prints.

    shell-tips search extract zip          look something up (short form: ? extract zip)
    shell-tips check --status 1 -- "cmd"   hint for a failed command (called by shell-tips.bash)
    shell-tips pick --point N -- "line"    Ctrl+Space picker (called by shell-tips.bash)
    shell-tips language [de|en|system]     show or set the language
    shell-tips say "text {}" args…         print a translated text (for shell-tips.bash, install.sh)
    shell-tips greeting                    the one-line note for new terminals
    shell-tips help                        show help
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

from . import core
from .core import _
from .system import (LocalSystem, all_commands_apropos, color_wanted, env_languages, load_entries,
                     load_translation, own_data_dir, path_commands, read_language_setting, read_version,
                     show, terminal_width, write_language_setting)

PROGRAM_DIR = Path(__file__).resolve().parent.parent
LANG = "en"  # the language in use, set by setup_language()


def warn(message: str) -> None:
    print(message, file=sys.stderr)


def setup_language() -> str:
    global LANG
    LANG = core.choose_language(read_language_setting(), env_languages())
    core.set_translation(load_translation(PROGRAM_DIR, LANG))
    return LANG


def data_dir(lang: str) -> Path:
    return PROGRAM_DIR / "data" / lang


def load_tasks() -> list[core.Entry]:
    """Tasks in the chosen language, searchable in both; own entries come last."""
    primary = load_entries("tasks.txt", [data_dir(LANG)], warn)
    secondary = load_entries("tasks.txt", [data_dir(core.other_language(LANG))], warn)
    return core.merge_languages(primary, secondary) + load_entries("tasks.txt", [own_data_dir()], warn)


def load_rules() -> list[core.Entry]:
    return load_entries("errors.txt", [data_dir(LANG), own_data_dir()], warn)


def cmd_search(args: list[str], style: core.Style) -> int:
    text, code = core.answer(style, " ".join(args), load_tasks(), LocalSystem(), terminal_width(), LANG)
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
    for hint in core.find_hints(" ".join(args), status, LocalSystem(), load_rules(), warn):
        print(core.format_hint(style, hint))
    return 0


def options_list(part: core.Part, system: LocalSystem):
    """Title, items and already used flags for the switches of a command, or None."""
    if "/" in part.name:    # ./run.sh would be taken for a man page file
        return None
    for name, covered in core.page_candidates(part):
        page = core.find_manual(system, name, LANG)
        if page:
            title = f"{page.title} – {page.summary}"
            if page.lang != LANG:
                title += "   " + (_("(English man page)") if page.lang == "en" else _("(German man page)"))
            return title, core.option_items(page), core.present_flags(page, part, covered)
    return None


def commands_list() -> list[core.Item]:
    installed = path_commands()
    commands = [c for c in core.parse_apropos(all_commands_apropos(LANG), limit=10**6) if c.name in installed]
    return core.command_items(load_tasks(), commands)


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
            st.status = _("{flag} is already on the line.").format(flag=item.option.flags[0])
        elif item.option.takes_arg:
            st.value_for, st.value = item, ""
        else:
            st.line, st.point = core.insert_at(st.line, st.point, core.option_text(item))
            st.checked.update(item.option.flags)
        return False

    ctx = core.line_context(line, point)
    st = picker.State(line, point, _("What do you want to do? Choose a command or an example"), [])
    if ctx.mode == "options" and ctx.part:
        if not switch_to_options(st, ctx.part):
            warn(_("shell-tips: I found no man page for “{command}”.").format(command=ctx.part.name))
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


def cmd_language(args: list[str]) -> int:
    setting = read_language_setting()
    if not args:
        print(_("Language: {setting} (in use: {lang}). Change it with: shell-tips language de|en|system").format(
            setting=setting, lang=LANG))
        return 0
    if args[0] not in core.LANGUAGE_SETTINGS:
        warn(_("shell-tips: unknown language “{value}”. Possible: {choices}").format(
            value=args[0], choices=", ".join(core.LANGUAGE_SETTINGS)))
        return 2
    write_language_setting(args[0])
    setup_language()  # answer in the new language
    print(_("shell-tips now speaks English.") if LANG == "en" else _("shell-tips now speaks German."))
    return 0


def cmd_say(args: list[str]) -> int:
    """say "text with {} placeholders" values…  – translated, for the shell scripts."""
    if args:
        print(_(args[0]).format(*args[1:]))
    return 0


def cmd_greeting(style: core.Style) -> int:
    print(greeting_line(style))
    return 0


def greeting_line(s: core.Style) -> str:
    return " · ".join([
        s("1;33", _("💡 shell-tips is running")) + " – " + s("36", _("? extract zip")),
        s("36", _("Ctrl+Space")) + ": " + _("choose commands & switches"),
        s("36", "shell-tips help"),
    ])


def cmd_help(style: core.Style) -> int:
    print(core.format_help(style, str(PROGRAM_DIR), str(own_data_dir()), read_version(PROGRAM_DIR),
                           LANG, read_language_setting()))
    return 0


def main(argv: list[str]) -> int:
    setup_language()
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
    if command == "language":
        return cmd_language(rest)
    if command == "say":
        return cmd_say(rest)
    if command == "greeting":
        return cmd_greeting(style)
    return cmd_search(argv, style)  # "shell-tips extract zip" works like "? extract zip"


def run() -> None:
    try:
        sys.exit(main(sys.argv[1:]))
    except KeyboardInterrupt:
        sys.exit(130)
