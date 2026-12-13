# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Picker frontend (curses): choose commands and switches with Ctrl+Space.

Only drawing and keys live here. What is shown, how it is filtered and how the
line changes is decided in core.py. shell-tips.bash passes the line being typed
and puts the result back into it – nothing is ever executed.
"""

from __future__ import annotations

import curses
import signal
import textwrap
from dataclasses import dataclass, field
from typing import Callable

from . import core
from .core import _


def help_list() -> str:
    return _("↑↓ choose · Enter take over · Tab whole explanation · Esc done · Ctrl+C cancel")


def help_value() -> str:
    return _("type the value · Enter take over · leave empty = type it yourself later")


@dataclass
class State:
    line: str
    point: int
    title: str
    items: list[core.Item]
    word: str = ""  # commands mode: half typed word in the line, replaced on choose
    query: str = ""
    selected: int = 0
    top: int = 0
    full: bool = False
    status: str = ""
    checked: set[str] = field(default_factory=set)
    value_for: core.Item | None = None
    value: str = ""
    shown: list[core.Item] = field(default_factory=list)

    def refilter(self) -> None:
        self.shown = core.filter_items(self.items, self.query)
        if not self.query and self.checked:  # options already on the line first
            self.shown.sort(key=lambda i: not self.is_checked(i))
        self.selected = min(self.selected, max(len(self.shown) - 1, 0))

    def is_checked(self, item: core.Item) -> bool:
        return bool(item.option and self.checked.intersection(item.option.flags))


class Colors:
    def __init__(self, enabled: bool):
        self.ok = enabled and curses.has_colors()
        if self.ok:
            curses.start_color()
            curses.use_default_colors()
            for n, color in enumerate((curses.COLOR_CYAN, curses.COLOR_GREEN, curses.COLOR_YELLOW,
                                       curses.COLOR_MAGENTA), start=1):
                curses.init_pair(n, color, -1)

    def __call__(self, n: int, extra: int = 0) -> int:
        return (curses.color_pair(n) if self.ok else 0) | extra

    @property
    def flag(self) -> int:
        return self(1)

    @property
    def check(self) -> int:
        return self(2, curses.A_BOLD)

    @property
    def title(self) -> int:
        return self(3, curses.A_BOLD)

    @property
    def line(self) -> int:
        return self(4, curses.A_BOLD)


def _put(win, y: int, x: int, text: str, attr: int = 0) -> None:
    """Write text, cut by characters (curses' own limit counts bytes, which breaks ä and ─)."""
    h, w = win.getmaxyx()
    if 0 <= y < h and 0 <= x < w - 1:
        try:
            win.addstr(y, x, text[: w - x - 1], attr)
        except curses.error:
            pass


def _rule(win, y: int) -> None:
    h, w = win.getmaxyx()
    if 0 <= y < h:
        win.hline(y, 0, curses.ACS_HLINE, w)


def draw(win, st: State, c: Colors) -> None:
    win.erase()
    h, w = win.getmaxyx()
    _put(win, 0, 1, st.title, c.title)
    if st.value_for:
        prompt = _("Value for {flag}:").format(flag=core.option_text(st.value_for)) + " "
        _put(win, 1, 1, prompt, curses.A_BOLD)
        _put(win, 1, 1 + len(prompt), st.value + "█")
    else:
        label = _("Search:") + " "
        _put(win, 1, 1, label, curses.A_BOLD)
        _put(win, 1, 1 + len(label), st.query + "█")
        _put(win, 1, max(w - 18, 30), _("{count} matches").format(count=len(st.shown)), curses.A_DIM)

    detail_rows = 8 if st.full else 4
    list_top, list_bottom = 3, h - detail_rows - 5
    rows = max(list_bottom - list_top, 1)
    if st.selected < st.top:
        st.top = st.selected
    elif st.selected >= st.top + rows:
        st.top = st.selected - rows + 1
    col = min(max((len(i.label) for i in st.shown), default=10), max(w // 3, 12))
    _rule(win, 2)
    for row, item in enumerate(st.shown[st.top : st.top + rows]):
        y = list_top + row
        sel = st.top + row == st.selected
        base = curses.A_REVERSE if sel else 0
        if sel:
            _put(win, y, 0, " " * (w - 1), base)
        mark = "✓" if st.is_checked(item) else ("›" if item.kind == "example" else " ")
        _put(win, y, 1, mark, (c.check if mark == "✓" else curses.A_DIM) | base)
        _put(win, y, 3, core._cut(item.label, col).ljust(col), c.flag | base | curses.A_BOLD)
        _put(win, y, 5 + col, item.text, base)
    if not st.shown:
        _put(win, list_top, 3, _("Nothing found – try other words."), curses.A_DIM)

    y = h - detail_rows - 4
    _rule(win, y)
    if st.shown:
        item = st.shown[st.selected]
        paragraphs = item.detail if st.full else item.detail[:1]
        lines: list[str] = []
        for p in paragraphs:
            lines += textwrap.wrap(p, max(w - 4, 20)) or [""]
        if len(lines) > detail_rows:
            lines = lines[: detail_rows - 1] + [_("… (Tab: all)") if not st.full else "…"]
        for i, text in enumerate(lines[:detail_rows]):
            _put(win, y + 1 + i, 2, text)
    _rule(win, h - 3)
    line_label = _("Line:") + " "
    _put(win, h - 2, 1, line_label, curses.A_BOLD)
    _put(win, h - 2, 1 + len(line_label), st.line, c.line)
    _put(win, h - 1, 1, st.status or (help_value() if st.value_for else help_list()),
         c(3) if st.status else curses.A_DIM)
    win.refresh()


Chooser = Callable[[State, core.Item], bool]


def run(st: State, choose: Chooser, color: bool) -> tuple[str, int] | None:
    """Show the picker. Returns the new (line, cursor) or None when cancelled."""
    def main(win) -> tuple[str, int] | None:
        curses.curs_set(0)
        curses.raw()  # Ctrl+C arrives as a key, no signal that would also clear the bash line
        c = Colors(color)
        st.refilter()
        while True:
            draw(win, st, c)
            try:
                key = win.get_wch()
            except KeyboardInterrupt:
                return None
            st.status = ""
            if key in ("\x03", "\x07"):  # Ctrl+C, Ctrl+G
                return None
            if st.value_for:
                if key in ("\n", "\r", curses.KEY_ENTER):
                    item, st.value_for = st.value_for, None
                    if st.value:
                        st.line, st.point = core.insert_at(st.line, st.point, core.option_text(item, st.value))
                        st.checked.update(item.option.flags)
                        st.value = st.query = ""
                        st.refilter()
                    else:  # type it in the shell yourself
                        st.line, st.point = core.insert_at(st.line, st.point, core.option_text(item))
                        return st.line, st.point
                elif key == "\x1b":
                    st.value_for, st.value = None, ""
                elif key in (curses.KEY_BACKSPACE, "\x7f", "\b"):
                    st.value = st.value[:-1]
                elif isinstance(key, str) and key.isprintable():
                    st.value += key
                continue
            if key == "\x1b" or key == "\x00":  # Esc or Ctrl+Space again: done
                return st.line, st.point
            if key in ("\n", "\r", curses.KEY_ENTER):
                line_before = st.line
                if st.shown and choose(st, st.shown[st.selected]):
                    return st.line, st.point
                if st.line != line_before:  # something was taken over: start the next search fresh
                    st.query, st.selected = "", 0
                    st.refilter()
            elif key == "\t":
                st.full = not st.full
            elif key == curses.KEY_UP:
                st.selected = max(st.selected - 1, 0)
            elif key == curses.KEY_DOWN:
                st.selected = min(st.selected + 1, max(len(st.shown) - 1, 0))
            elif key == curses.KEY_PPAGE:
                st.selected = max(st.selected - 10, 0)
            elif key == curses.KEY_NPAGE:
                st.selected = min(st.selected + 10, max(len(st.shown) - 1, 0))
            elif key == curses.KEY_HOME:
                st.selected = 0
            elif key == curses.KEY_END:
                st.selected = max(len(st.shown) - 1, 0)
            elif key in (curses.KEY_BACKSPACE, "\x7f", "\b"):
                st.query = st.query[:-1]
                st.selected = 0
                st.refilter()
            elif key == curses.KEY_RESIZE:
                pass
            elif isinstance(key, str) and key.isprintable():
                st.query += key
                st.selected = 0
                st.refilter()

    # Ended from outside (window closed, kill): leave through curses.wrapper,
    # which puts the terminal back the way it was.
    def stop(signum, frame):
        raise SystemExit(128 + signum)

    for sig in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(sig, stop)
    curses.set_escdelay(25)
    return curses.wrapper(main)
