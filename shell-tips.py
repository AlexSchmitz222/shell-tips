#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Entry point, called by shell-tips.bash. The program lives in shell_tips/."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from shell_tips.cli import run  # noqa: E402

run()
