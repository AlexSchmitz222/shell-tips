# SPDX-License-Identifier: GPL-2.0-or-later
"""shell-tips – hints for bash beginners, fully offline.

Layout:
    core.py     pure logic (no os, sys, subprocess, file access) – testable with a fake system
    system.py   thin adapter for the local machine (filesystem, apt, environment, data files)
    cli.py      command-line frontend, wires the adapter into the core
The bash frontend is ../shell-tips.bash.
"""
