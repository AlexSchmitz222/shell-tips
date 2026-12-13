#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Entry point, called by shell-tips.bash. The program lives in shell_tips/."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from shell_tips.cli import run  # noqa: E402

run()
