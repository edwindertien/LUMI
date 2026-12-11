#!/usr/bin/env python3
"""Launcher: python3 lumi_eyes.py [--mode show|debug] ...  (see lumieyes/__main__.py)"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

from lumieyes.__main__ import main  # noqa: E402

if __name__ == "__main__":
    main()
